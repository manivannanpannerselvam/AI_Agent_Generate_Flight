"""
STEP 17b - run the daily graph for ONE watch only, with fake prices (no SerpApi search)

    uv run python step17_explain_deal/run_test.py 7

Sends a real alert email through Gmail (to the address in .env), with the plain-language note when history allows.
Using run_daily.py --force directly would also search every other active watch, so we pass one watch id.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "step15_daily_scheduler"))
from run_daily import run_all           # noqa: E402
from flight_agent_daily import fake_search   # noqa: E402

for line in run_all(force=True, watch_ids=[int(sys.argv[1])], graph_kwargs={"search": fake_search}):
    print(line)
