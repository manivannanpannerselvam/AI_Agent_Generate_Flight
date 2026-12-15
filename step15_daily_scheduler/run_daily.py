"""
STEP 15 - the daily job: ONE search per active watch

    uv run python step15_daily_scheduler/run_daily.py            # normal (skips watches already run today)
    uv run python step15_daily_scheduler/run_daily.py --force    # run again today (uses 1 more search)
    uv run python step15_daily_scheduler/run_daily.py --fake     # fake prices, no SerpApi search used

For each active watch:
  1. an unanswered run from an earlier day is marked superseded (its old link stops working)
  2. a new graph run starts: search, save prices, email the best new option, pause
Watches whose trip date has passed are marked expired. Approved watches (done) are skipped.
"""
import os
import sys
import uuid
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver

sys.path.append(str(Path(__file__).resolve().parent))
load_dotenv()
import db                                                  # noqa: E402
from flight_agent_daily import build_graph, fake_search, serpapi_search   # noqa: E402


def run_all(force: bool = False, watch_ids=None, graph_kwargs=None) -> list[str]:
    """graph_kwargs lets tests pass search= and send_mail=. Default: the REAL SerpApi search."""
    graph_kwargs = {"search": serpapi_search} if graph_kwargs is None else graph_kwargs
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
                    "rejected": w["rejected"]}, {"configurable": {"thread_id": thread_id}})
            except Exception as e:               # one broken search must not stop the other watches
                db.set_run_status(thread_id, "failed")      # yesterday's link keeps working
                log.append(f"{label}: FAILED, will retry at the next run ({e})"); continue
            db.supersede_runs(w["id"], keep=thread_id)      # only after today's search worked
            log.append(f"{label}: " + ("emailed the best option, waiting for you"
                                      if "__interrupt__" in out else out["message"]))
    return log


if __name__ == "__main__":
    kwargs = {"search": fake_search} if "--fake" in sys.argv else None      # None = real search
    for line in run_all(force="--force" in sys.argv, graph_kwargs=kwargs) or ["No active watches. Add one with add_watch.py"]:
        print(line)
