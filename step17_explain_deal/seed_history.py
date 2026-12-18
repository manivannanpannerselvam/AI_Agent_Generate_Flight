"""
STEP 17b - make a TEST watch with 10 days of fake price history, so the alert email has something to explain

    uv run python step17_explain_deal/seed_history.py            # create the test watch
    uv run python step17_explain_deal/seed_history.py --no-history   # a brand-new watch with no earlier days
    uv run python step17_explain_deal/seed_history.py --delete 7 # remove test watch 7 (its history goes too)

Only touches your local database. Sends no email, uses no model and no SerpApi search.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "step15_daily_scheduler"))
load_dotenv()
import db  # noqa: E402

PAST_PRICES = [352, 340, 345, 330, 360, 348, 335, 341, 350, 338]     # cheapest fare on each of 10 earlier days


def create() -> None:
    db.ensure_tables()
    watch_id = db.add_watch("SIN", "TRZ", date.today() + timedelta(days=60), 100, 400)   # email None = you
    prices = [] if "--no-history" in sys.argv else PAST_PRICES       # --no-history = a brand-new watch
    with db.connect() as c:
        for days_ago, price in zip(range(len(prices), 0, -1), prices):
            c.execute("INSERT INTO price_history (watch_id, searched_at, airline, depart, price) "
                      "VALUES (%s, now() - make_interval(days => %s), 'Scoot', '09:15', %s)",
                      (watch_id, days_ago, price))
    others = len([w for w in db.active_watches() if w["id"] != watch_id])
    print(f"Created TEST watch #{watch_id} (SIN -> TRZ) with {len(prices)} earlier days of prices.")
    print(f"Other active watches in this database: {others} (run_daily would search those too)")
    print(f"Run only the test watch:  uv run python step17_explain_deal/run_test.py {watch_id}")
    print(f"Remove it afterwards:     uv run python step17_explain_deal/seed_history.py --delete {watch_id}")


if __name__ == "__main__":
    if "--delete" in sys.argv:
        wid = int(sys.argv[sys.argv.index("--delete") + 1])
        db.delete_watch(wid)
        print(f"Deleted watch #{wid} and its history.")
    else:
        create()
