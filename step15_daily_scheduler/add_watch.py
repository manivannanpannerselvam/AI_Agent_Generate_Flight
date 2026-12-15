"""
STEP 15 - save a trip to watch

    uv run python step15_daily_scheduler/add_watch.py SIN TRZ 2027-02-08 200 350
                                                      from to  trip date  min  max (S$)
"""
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

sys.path.append(str(Path(__file__).resolve().parent))
load_dotenv()
import db  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    src, dst, when, lo, hi = sys.argv[1:]
    when = date.fromisoformat(when)
    if when <= date.today() or int(lo) > int(hi):
        sys.exit("The trip date must be in the future and min must not exceed max.")
    db.ensure_tables()
    print(f"Watch #{db.add_watch(src.upper(), dst.upper(), when, int(lo), int(hi))} saved: "
          f"{src.upper()} -> {dst.upper()} on {when}, S${lo}-{hi}. Checked once a day until you approve.")
