"""
STEP 12, PART 1 - save the pause in PostgreSQL

Needs DATABASE_URL, GMAIL_ADDRESS, GMAIL_APP_PASSWORD in ./.env. Emails go through Gmail only.
Run from the project root, as TWO separate runs:
    uv run python step12_approve_from_email/flight_agent_db.py        # search, email, pause, EXIT
    uv run python step12_approve_from_email/flight_agent_db.py yes    # later: approve (or: no)

The graph is the SAME as Step 11. Only the checkpointer changed:
    InMemorySaver (lost on exit)  ->  PostgresSaver (kept in the database)
"""
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

# Gmail only: Step 11 picks Gmail when "--gmail" is in sys.argv, so we always add it
if "--gmail" not in sys.argv:
    sys.argv.append("--gmail")

# reuse the Step 11 graph
sys.path.append(str(Path(__file__).resolve().parent.parent / "step11_email_alert"))
from flight_agent_email import builder   # noqa: E402

load_dotenv()
config = {"configurable": {"thread_id": "friend-1"}}


def main() -> None:
    answer = next((a for a in sys.argv[1:] if a in ("yes", "no")), None)

    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        saver.setup()                                 # creates the tables the first time
        graph = builder.compile(checkpointer=saver)   # <-- THE ONLY REAL CHANGE
        paused = "ask_approval" in graph.get_state(config).next

        if answer:                                    # second run: resume
            if not paused:
                print("Nothing is waiting for approval. Run without yes/no first.")
                return
            out = graph.invoke(Command(resume=answer), config)
            print(out["message"])
        elif paused:
            print("Already waiting for your approval. Run again with: yes  or  no")
        else:                                         # first run: start
            out = graph.invoke({
                "source": "SIN", "destination": "TRZ",
                "date": str(date.today() + timedelta(days=30)),
                "min_price": 200, "max_price": 350,
            }, config)
            if "__interrupt__" in out:
                print("Paused and saved in PostgreSQL. The program now ends.")
            else:
                print(out["message"])


if __name__ == "__main__":
    main()
