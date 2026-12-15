"""
STEP 13 - passenger details, price recheck, final confirmation (fake data)

    START -> search -> check_price --(in range)--> send_alert_email -> ask_approval  (PAUSE 1)
        ask_approval --yes--> collect_passenger (PAUSE 2: the form) -> recheck_price
        recheck_price --gone--> unavailable -> END
        recheck_price --ok----> final_confirm (PAUSE 3) --yes--> book_fake -> END
                                                        --no---> cancel    -> END

Three pauses, all saved in PostgreSQL, all answered from the web page (passenger_app.py).
Search and recheck are PARAMETERS of build_graph, so real search can replace the fake later.

Start a run (emails you through Gmail):
    uv run python step13_passenger_details/flight_agent_passenger.py
FAKE_RECHECK_PRICE controls the recheck when the web app runs:
    unset = same price, 360 = price went up, none = offer is gone
"""
import os
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt

ROOT = Path(__file__).resolve().parent.parent
for folder in ("step13_passenger_details", "step12_approve_from_email", "step11_email_alert"):
    sys.path.append(str(ROOT / folder))
load_dotenv()

from flight_agent_email import (   # noqa: E402  Step 11 pieces
    FlightState, fake_search, check_price, route_on_price,
    ask_approval, cancel,
)
from flight_agent_link import send_alert_email   # noqa: E402  Step 12: Gmail + signed link


class State(FlightState, total=False):
    passenger: dict
    new_price: int | None     # None = the offer is gone
    confirm: str
    reference: str


def fake_recheck(state: State) -> int | None:
    """Pretend to ask the airline again. Controlled by FAKE_RECHECK_PRICE."""
    value = os.environ.get("FAKE_RECHECK_PRICE", "").strip().lower()
    if value == "none":
        return None
    return int(value) if value else state["best"]["price"]


def build_graph(saver, recheck=fake_recheck, search=fake_search, send_email=send_alert_email):
    def route_on_approval(state: State) -> str:
        return "collect_passenger" if state["answer"] == "yes" else "cancel"

    def collect_passenger(state: State) -> dict:
        data = interrupt("passenger")                 # PAUSE 2: the web form answers this
        return {"passenger": data}

    def recheck_price(state: State) -> dict:
        return {"new_price": recheck(state)}

    def route_on_recheck(state: State) -> str:
        return "final_confirm" if state["new_price"] is not None else "unavailable"

    def unavailable(state: State) -> dict:
        return {"message": "This offer is no longer available. Nothing was booked."}

    def final_confirm(state: State) -> dict:
        answer = interrupt("confirm")                 # PAUSE 3: the summary page answers this
        return {"confirm": answer.strip().lower()}

    def route_on_confirm(state: State) -> str:
        return "book_fake" if state["confirm"] == "yes" else "cancel"

    def book_fake(state: State) -> dict:
        ref = "FAKE-" + uuid.uuid4().hex[:6].upper()
        return {"reference": ref, "message":
                f"Confirmed (SIMULATED). Reference {ref}. No ticket was booked and no payment was taken."}

    b = StateGraph(State)
    b.add_node("search", search)
    b.add_node("check_price", check_price)
    b.add_node("send_alert_email", send_email)
    b.add_node("ask_approval", ask_approval)
    b.add_node("collect_passenger", collect_passenger)
    b.add_node("recheck_price", recheck_price)
    b.add_node("unavailable", unavailable)
    b.add_node("final_confirm", final_confirm)
    b.add_node("book_fake", book_fake)
    b.add_node("cancel", cancel)
    b.add_edge(START, "search")
    b.add_edge("search", "check_price")
    b.add_conditional_edges("check_price", route_on_price, ["send_alert_email", END])
    b.add_edge("send_alert_email", "ask_approval")
    b.add_conditional_edges("ask_approval", route_on_approval, ["collect_passenger", "cancel"])
    b.add_edge("collect_passenger", "recheck_price")
    b.add_conditional_edges("recheck_price", route_on_recheck, ["final_confirm", "unavailable"])
    b.add_edge("unavailable", END)
    b.add_conditional_edges("final_confirm", route_on_confirm, ["book_fake", "cancel"])
    b.add_edge("book_fake", END)
    b.add_edge("cancel", END)
    return b.compile(checkpointer=saver)


if __name__ == "__main__":
    thread_id = f"watch-{uuid.uuid4().hex[:8]}"
    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        saver.setup()
        out = build_graph(saver).invoke({
            "source": "SIN", "destination": "TRZ",
            "date": str(date.today() + timedelta(days=30)),
            "min_price": 200, "max_price": 350,
        }, {"configurable": {"thread_id": thread_id}})
    print(f"thread_id = {thread_id}")
    print("Paused. Open the link in the Gmail message." if "__interrupt__" in out else out["message"])
