"""
STEP 01 — State, Nodes, Edges (no LLM yet)

Run from the project root:
    uv run python step01_state_nodes_edges/flight_search_basic.py

CORE IDEAS
----------
1. STATE   : one shared TypedDict that flows through the whole graph.
2. NODE    : a plain function  (state in) -> (dict of fields to update).
             Nodes return ONLY what changed; LangGraph merges it into state.
3. EDGE    : START -> parse -> search -> pick_cheapest -> END
4. COMPILE : builder.compile() turns the blueprint into a runnable graph.

Flight data here is MOCK on purpose: we learn the graph mechanics first,
then swap in real APIs in Step 09 without touching the graph shape.
"""
from typing import TypedDict
from langgraph.graph import StateGraph, START, END


# ---------- 1. STATE ----------
class FlightState(TypedDict, total=False):
    source: str
    destination: str
    date: str
    flights: list[dict]      # every flight found
    best: dict               # the cheapest direct flight


# ---------- mock "airline" data ----------
MOCK_FLIGHTS = [
    {"airline": "IndiGo",    "price": 3800, "stops": 0, "dep": "06:10", "link": "https://example.com/indigo/6E-201"},
    {"airline": "Air India", "price": 5600, "stops": 0, "dep": "09:30", "link": "https://example.com/airindia/AI-440"},
    {"airline": "SpiceJet",  "price": 4200, "stops": 1, "dep": "07:45", "link": "https://example.com/spicejet/SG-118"},
    {"airline": "Vistara",   "price": 4100, "stops": 0, "dep": "18:20", "link": "https://example.com/vistara/UK-832"},
]


# ---------- 2. NODES ----------
def parse_input(state: FlightState) -> dict:
    """Normalize user input. (In Step 03 an LLM will do this from free text.)"""
    return {
        "source": state["source"].strip().upper(),
        "destination": state["destination"].strip().upper(),
    }


def search_flights(state: FlightState) -> dict:
    """Pretend to call every airline. Real API arrives in Step 09."""
    print(f"Searching {state['source']} -> {state['destination']} on {state['date']} ...")
    return {"flights": MOCK_FLIGHTS}


def pick_cheapest(state: FlightState) -> dict:
    """Business rule: direct flights only, lowest price wins."""
    direct = [f for f in state["flights"] if f["stops"] == 0]
    return {"best": min(direct, key=lambda f: f["price"])}


# ---------- 3. EDGES + 4. COMPILE ----------
builder = StateGraph(FlightState)
builder.add_node("parse_input", parse_input)
builder.add_node("search_flights", search_flights)
builder.add_node("pick_cheapest", pick_cheapest)

builder.add_edge(START, "parse_input")
builder.add_edge("parse_input", "search_flights")
builder.add_edge("search_flights", "pick_cheapest")
builder.add_edge("pick_cheapest", END)

graph = builder.compile()


if __name__ == "__main__":
    result = graph.invoke({"source": "test", "destination": "del test", "date": "2026-12-20"})
    best = result["best"]
    print("\nBest direct flight:")
    print(f"  {best['airline']}  Rs.{best['price']}  departs {best['dep']}")
    print(f"  Book: {best['link']}")
