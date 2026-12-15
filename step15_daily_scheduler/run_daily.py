"""
STEP 15 - the daily job: ONE search per active watch

    uv run python step15_daily_scheduler/run_daily.py            # normal (skips watches already run today)
    uv run python step15_daily_scheduler/run_daily.py --force    # run again today (uses 1 more search)
    uv run python step15_daily_scheduler/run_daily.py --fake     # fake prices, no SerpApi search used
    uv run python step15_daily_scheduler/run_daily.py --fake --every 10
        # DEMO MODE (for a video): check every 10 seconds, Ctrl+C to stop.
        # Every watch is still searched only ONCE per day, so a new watch gets its
        # alert within seconds and nothing is repeated. Normal daily cron is unchanged.

For each active watch:
  1. an unanswered run from an earlier day is marked superseded (its old link stops working)
  2. a new graph run starts: search, save prices, email the best new option, pause
Watches whose trip date has passed are marked expired. Approved watches (done) are skipped.
"""
import os
import sys
import time
import uuid
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver

sys.path.append(str(Path(__file__).resolve().parent))
load_dotenv()
import db                                                  # noqa: E402
from flight_agent_daily import build_graph, fake_search, serpapi_search   # noqa: E402


def default_graph_kwargs() -> dict:
    """Which search to use when nobody says: SEARCH_MODE=fake -> fake prices, otherwise the REAL SerpApi search."""
    return {"search": fake_search} if os.environ.get("SEARCH_MODE", "real").lower() == "fake" else {"search": serpapi_search}


def run_all(force: bool = False, watch_ids=None, graph_kwargs=None, first_search: bool = False) -> list[str]:
    """graph_kwargs lets tests pass search= and send_mail=. Default: see default_graph_kwargs().
    first_search=True marks the very first search of a new watch (used right after the user confirms)."""
    graph_kwargs = default_graph_kwargs() if graph_kwargs is None else graph_kwargs
    db.ensure_tables()
    db.expire_past_watches()
    db.delete_stale_pending()
    log = []
    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        saver.setup()
        graph = build_graph(saver, **graph_kwargs)
        for w in db.active_watches(watch_ids):
            label = f"watch #{w['id']} {w['source']}->{w['destination']} {w['travel_date']}"
            if not force and db.ran_today(w["id"]):
                log.append(f"{label}: already searched today, skipped"); continue
            thread_id = f"w{w['id']}-{date.today():%Y%m%d}-{uuid.uuid4().hex[:5]}"
            db.record_run(thread_id, w["id"])
            try:
                out = graph.invoke({
                    "watch_id": w["id"], "email": w["email"], "source": w["source"], "destination": w["destination"],
                    "date": str(w["travel_date"]), "min_price": w["min_price"], "max_price": w["max_price"],
                    "rejected": w["rejected"], "first_search": first_search}, {"configurable": {"thread_id": thread_id}})
            except Exception as e:               # one broken search must not stop the other watches
                db.set_run_status(thread_id, "failed")      # yesterday's link keeps working
                log.append(f"{label}: FAILED, will retry at the next run ({e})"); continue
            db.supersede_runs(w["id"], keep=thread_id)      # only after today's search worked
            log.append(f"{label}: " + ("emailed the best option, waiting for you"
                                      if "__interrupt__" in out else out["message"]))
    return log


def run_one(watch_id: int, graph_kwargs=None) -> list[str]:
    """Search ONE watch right now (the first search, right after the user confirms).
    A watch already searched today is skipped, so this can never search twice in a day."""
    return run_all(watch_ids=[watch_id], graph_kwargs=graph_kwargs, first_search=True)


def demo_loop(every: int, graph_kwargs) -> None:
    print(f"Demo mode: checking every {every}s. Each watch is searched once per day. Ctrl+C to stop.", flush=True)
    try:
        while True:
            try:
                for line in run_all(graph_kwargs=graph_kwargs):
                    if "already searched today" not in line:
                        print(time.strftime("%H:%M:%S"), line, flush=True)
            except Exception as e:                      # a database hiccup must not end the demo
                print(time.strftime("%H:%M:%S"), f"error: {e}", flush=True)
            time.sleep(every)
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    if "--every" in sys.argv:
        seconds = int(sys.argv[sys.argv.index("--every") + 1])
        demo_loop(seconds, {"search": fake_search} if "--fake" in sys.argv else None)
        sys.exit()
    kwargs = {"search": fake_search} if "--fake" in sys.argv else None      # None = real search
    for line in run_all(force="--force" in sys.argv, graph_kwargs=kwargs) or ["No active watches. Add one with add_watch.py"]:
        print(line)
