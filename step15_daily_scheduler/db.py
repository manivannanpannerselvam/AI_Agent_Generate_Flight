"""
STEP 15 - the three tables we own (LangGraph's checkpoint tables are separate)

watches        one row per trip you want to watch: route, trip date, price range, status
price_history  every daily search saves every option it found
runs           which graph run (thread_id) belongs to which watch, and whether it is still current
"""
import os
from datetime import date

import psycopg
from psycopg.types.json import Jsonb


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"])


def ensure_tables() -> None:
    with connect() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS watches (
            id          SERIAL PRIMARY KEY,
            source      TEXT NOT NULL,
            destination TEXT NOT NULL,
            travel_date DATE NOT NULL,
            min_price   INT  NOT NULL,
            max_price   INT  NOT NULL,
            status      TEXT NOT NULL DEFAULT 'active',      -- pending | active | done | expired | stopped
            rejected    JSONB NOT NULL DEFAULT '{}',         -- option id -> price when rejected
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now());
        ALTER TABLE watches ADD COLUMN IF NOT EXISTS email TEXT;   -- who gets the alerts (NULL = you)
        CREATE TABLE IF NOT EXISTS price_history (
            id          SERIAL PRIMARY KEY,
            watch_id    INT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            searched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            airline     TEXT, depart TEXT, price INT);
        CREATE TABLE IF NOT EXISTS runs (
            thread_id   TEXT PRIMARY KEY,
            watch_id    INT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            status      TEXT NOT NULL DEFAULT 'current',     -- current | superseded | done | failed
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now());""")


def add_watch(source, destination, travel_date, min_price, max_price, email=None, status="active") -> int:
    with connect() as c:
        return c.execute(
            "INSERT INTO watches (source,destination,travel_date,min_price,max_price,email,status) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (source, destination, travel_date, min_price, max_price, email, status)).fetchone()[0]


def get_watch(watch_id: int) -> dict | None:
    with connect() as c, c.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute("SELECT * FROM watches WHERE id=%s", (watch_id,))
        return cur.fetchone()


def count_open(email: str) -> int:
    """Watches of this email that are pending or active."""
    with connect() as c:
        return c.execute("SELECT count(*) FROM watches WHERE email=%s AND status IN ('pending','active')",
                         (email,)).fetchone()[0]


def count_created_last_day(email: str) -> int:
    with connect() as c:
        return c.execute("SELECT count(*) FROM watches WHERE email=%s AND created_at > now() - interval '1 day'",
                         (email,)).fetchone()[0]


def find_open_duplicate(email, source, destination, travel_date):
    with connect() as c:
        row = c.execute("SELECT id, status FROM watches WHERE email=%s AND source=%s AND destination=%s "
                        "AND travel_date=%s AND status IN ('pending','active')",
                        (email, source, destination, travel_date)).fetchone()
    return row


def set_watch_status(watch_id: int, new: str, only_from: tuple) -> bool:
    """Change status only if it is currently one of only_from. Returns True if a row changed."""
    with connect() as c:
        return c.execute("UPDATE watches SET status=%s WHERE id=%s AND status = ANY(%s)",
                         (new, watch_id, list(only_from))).rowcount == 1


def delete_watch(watch_id: int) -> None:
    with connect() as c:
        c.execute("DELETE FROM watches WHERE id=%s", (watch_id,))


def delete_stale_pending() -> None:
    """Nobody confirmed within 2 days: forget the request."""
    with connect() as c:
        c.execute("DELETE FROM watches WHERE status='pending' AND created_at < now() - interval '2 days'")


def expire_past_watches() -> None:
    with connect() as c:
        c.execute("UPDATE watches SET status='expired' WHERE status='active' AND travel_date < %s", (date.today(),))


def active_watches(watch_ids=None) -> list[dict]:
    with connect() as c, c.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute("SELECT * FROM watches WHERE status='active' ORDER BY id")
        rows = cur.fetchall()
    return [r for r in rows if watch_ids is None or r["id"] in watch_ids]


def ran_today(watch_id: int) -> bool:
    with connect() as c:
        return c.execute("SELECT 1 FROM runs WHERE watch_id=%s AND status<>'failed' AND created_at::date = CURRENT_DATE",
                         (watch_id,)).fetchone() is not None


def supersede_runs(watch_id: int, keep: str) -> None:
    """Older unanswered runs of this watch stop being current (their links say 'out of date')."""
    with connect() as c:
        c.execute("UPDATE runs SET status='superseded' "
                  "WHERE watch_id=%s AND status='current' AND thread_id<>%s", (watch_id, keep))


def set_run_status(thread_id: str, status: str) -> None:
    with connect() as c:
        c.execute("UPDATE runs SET status=%s WHERE thread_id=%s", (status, thread_id))


def record_run(thread_id: str, watch_id: int) -> None:
    with connect() as c:
        c.execute("INSERT INTO runs (thread_id, watch_id) VALUES (%s,%s)", (thread_id, watch_id))


def run_status(thread_id: str) -> str | None:
    with connect() as c:
        row = c.execute("SELECT status FROM runs WHERE thread_id=%s", (thread_id,)).fetchone()
    return row[0] if row else None


def save_prices(watch_id: int, options: list[dict]) -> None:
    with connect() as c:
        c.cursor().executemany(
            "INSERT INTO price_history (watch_id, airline, depart, price) VALUES (%s,%s,%s,%s)",
            [(watch_id, o["airline"], o["depart"], o["price"]) for o in options])


def daily_cheapest(watch_id: int) -> list[int]:
    """The cheapest fare of each EARLIER day (today excluded), oldest first. Used by Step 17."""
    with connect() as c:
        rows = c.execute(
            "SELECT min(price) FROM price_history "
            "WHERE watch_id=%s AND price IS NOT NULL AND searched_at::date < CURRENT_DATE "
            "GROUP BY searched_at::date ORDER BY searched_at::date", (watch_id,)).fetchall()
    return [r[0] for r in rows]


def save_rejected(watch_id: int, rejected: dict) -> None:
    with connect() as c:
        c.execute("UPDATE watches SET rejected=%s WHERE id=%s", (Jsonb(rejected), watch_id))


def finish(watch_id: int, thread_id: str) -> None:
    """The user approved: stop watching this trip."""
    with connect() as c:
        c.execute("UPDATE watches SET status='done' WHERE id=%s", (watch_id,))
        c.execute("UPDATE runs SET status='done' WHERE thread_id=%s", (thread_id,))
