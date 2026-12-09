"""
STEP 01 (trace version) — same graph, but every node PRINTS what it receives
and what it returns, so you can SEE state flowing through the graph.

Run from the project root:
    uv run python step01_state_nodes_edges/flight_search_trace.py

Nothing new conceptually: only print() added to each node.
"""
from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class FlightState(TypedDict, total=False):
    source: str
    destination: str
    date: str
    flights: list[dict]
    best: dict


MOCK_FLIGHTS = [
    {"airline": "IndiGo",    "price": 4800, "stops": 0, "dep": "06:10", "link": "https://example.com/indigo/6E-201"},
    {"airline": "Air India", "price": 5600, "stops": 0, "dep": "09:30", "link": "https://example.com/airindia/AI-440"},
    {"airline": "SpiceJet",  "price": 4200, "stops": 1, "dep": "07:45", "link": "https://example.com/spicejet/SG-118"},
    {"airline": "Vistara",   "price": 6100, "stops": 0, "dep": "18:20", "link": "https://example.com/vistara/UK-832"},
]


def show(title, data):
    """Print a dict, summarizing long lists so output stays readable."""
    short = {k: (f"<list of {len(v)} items>" if isinstance(v, list) else v) for k, v in data.items()}
    print(f"   {title}: {short}")


def parse_input(state: FlightState) -> dict:
    print("\n[NODE] parse_input")
    show("STATE IN ", state)
    update = {
        "source": state["source"].strip().upper(),
        "destination": state["destination"].strip().upper(),
    }
    show("RETURNS  ", update)
    return update


def search_flights(state: FlightState) -> dict:
    print("\n[NODE] search_flights")
    show("STATE IN ", state)
    update = {"flights": MOCK_FLIGHTS}
    show("RETURNS  ", update)
    return update


def pick_cheapest(state: FlightState) -> dict:
    print("\n[NODE] pick_cheapest")
    show("STATE IN ", state)
    direct = [f for f in state["flights"] if f["stops"] == 0]
    print(f"   direct flights kept: {[f['airline'] for f in direct]}")
    update = {"best": min(direct, key=lambda f: f["price"])}
    show("RETURNS  ", update)
    return update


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
    initial = {"source": "maa", "destination": "del", "date": "2026-12-20"}
    print("INITIAL INPUT:", initial)
    final = graph.invoke(initial)
    print("\n=== FINAL STATE ===")
    show("final", final)
    print("   best =", final["best"])
