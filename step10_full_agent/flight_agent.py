"""
STEP 10, PART 4 - real flight data (SerpApi, needs SERPAPI_API_KEY in ./.env)

Run from the project root:
    uv run python step10_full_agent/flight_agent.py              # 30 days from today
    uv run python step10_full_agent/flight_agent.py 2027-06-15   # your date

    START -> search -> check_price --(in range?)--yes--> ask_approval (PAUSE) --yes--> give_link -> END
                                                  |                     --else-> cancel    -> END
                                                  no --> out_of_range -> END
"""
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, interrupt

# reuse the real search you already have from Step 09
sys.path.append(str(Path(__file__).resolve().parent.parent / "step09_real_data"))
from flight_search_real import search_flights   # noqa: E402


class FlightState(TypedDict, total=False):
    source: str          # you give these three
    destination: str
    date: str
    link: str            # search fills this (Google Flights page)
    min_price: int       # you give these two
    max_price: int
    flights: list[dict]  # search fills this
    best: dict           # check_price fills this
    answer: str          # ask_approval fills this
    message: str         # the last node fills this


def check_price(state: FlightState) -> dict:
    priced = [f for f in state["flights"] if f["price"] is not None]
    return {"best": min(priced, key=lambda f: f["price"]) if priced else {}}


def route_on_price(state: FlightState) -> str:      # the IF / ELSE
    if not state["best"]:                           # no flights found
        return "out_of_range"
    price = state["best"]["price"]
    if state["min_price"] <= price <= state["max_price"]:
        return "ask_approval"
    return "out_of_range"


def ask_approval(state: FlightState) -> dict:
    best = state["best"]
    answer = interrupt(f"{best['airline']} S${best['price']}. Approve? (yes/no): ")   # PAUSE
    return {"answer": answer.strip().lower()}


def route_on_answer(state: FlightState) -> str:     # the 2nd IF / ELSE
    return "give_link" if state["answer"] == "yes" else "cancel"   # only "yes" approves


def give_link(state: FlightState) -> dict:
    return {"message": f"Approved. Book here: {state['link']}"}


def cancel(state: FlightState) -> dict:
    return {"message": "Not approved. Nothing was booked."}


def out_of_range(state: FlightState) -> dict:
    if not state["best"]:
        return {"message": "No priced direct flights found. Try another date."}
    return {"message": f"Cheapest is S${state['best']['price']}, not in your range. Try again later."}


builder = StateGraph(FlightState)
builder.add_node("search", search_flights)
builder.add_node("check_price", check_price)
builder.add_node("ask_approval", ask_approval)
builder.add_node("give_link", give_link)
builder.add_node("cancel", cancel)
builder.add_node("out_of_range", out_of_range)

builder.add_edge(START, "search")
builder.add_edge("search", "check_price")
builder.add_conditional_edges("check_price", route_on_price, ["ask_approval", "out_of_range"])
builder.add_conditional_edges("ask_approval", route_on_answer, ["give_link", "cancel"])
builder.add_edge("give_link", END)
builder.add_edge("cancel", END)
builder.add_edge("out_of_range", END)

graph = builder.compile(checkpointer=InMemorySaver())   # saves the paused state


if __name__ == "__main__":
    config = {"configurable": {"thread_id": "friend-1"}}

    travel_date = sys.argv[1] if len(sys.argv) > 1 else str(date.today() + timedelta(days=30))

    # 1st call: runs until interrupt(), or to the end if the price is not in range
    out = graph.invoke({"source": "SIN", "destination": "TRZ", "date": travel_date,
                        "min_price": 200, "max_price": 350}, config)

    if "__interrupt__" in out:                          # the graph is paused
        reply = input(out["__interrupt__"][0].value)    # you type the answer
        out = graph.invoke(Command(resume=reply), config)   # 2nd call: continue

    print(out["message"])
