"""
STEP 02 — Conditional Edges (branching)

Run from the project root:
    uv run python step02_conditional_edges/flight_search_branching.py

NEW IDEA vs STEP 01
-------------------
Step 01 had only FIXED edges:  A -> B -> C   (always the same path).
Step 02 adds a CONDITIONAL edge: after a node finishes, a ROUTER FUNCTION
looks at the state and returns the NAME of the next node.

        START -> parse_input -> search_flights --(router)--+--> pick_cheapest_direct --> END
                                                           |
                                                           +--> pick_cheapest_with_stop --> END
                                                           |
                                                           +--> no_flights_found --> END

ROUTER vs NODE (important!)
---------------------------
- A NODE    : does work, RETURNS a state update (dict).
- A ROUTER  : only DECIDES, RETURNS a string (a node name). It never changes state.
"""
import sys
from pathlib import Path
from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class FlightState(TypedDict, total=False):
    source: str
    destination: str
    date: str
    flights: list[dict]
    best: dict
    message: str          # NEW: human-readable explanation of what happened


# Mock data now depends on the route, so we can test every branch.
MOCK_DB = {
    ("MAA", "DEL"): [   # has direct flights
        {"airline": "IndiGo",    "price": 4800, "stops": 0, "link": "https://example.com/indigo/6E-201"},
        {"airline": "SpiceJet",  "price": 4200, "stops": 1, "link": "https://example.com/spicejet/SG-118"},
        {"airline": "Vistara",   "price": 6100, "stops": 0, "link": "https://example.com/vistara/UK-832"},
    ],
    ("MAA", "IXZ"): [   # ONLY connecting flights
        {"airline": "IndiGo",    "price": 6900, "stops": 1, "link": "https://example.com/indigo/6E-905"},
        {"airline": "Air India", "price": 6900, "stops": 1, "link": "https://example.com/airindia/AI-771"},
    ],
    # any other route -> no flights at all
}


# ---------------- NODES (do work, return state updates) ----------------
def parse_input(state: FlightState) -> dict:
    return {
        "source": state["source"].strip().upper(),
        "destination": state["destination"].strip().upper(),
    }


def search_flights(state: FlightState) -> dict:
    flights = MOCK_DB.get((state["source"], state["destination"]), [])
    print(f"[search_flights] found {len(flights)} flight(s)")
    return {"flights": flights}


def pick_cheapest_direct(state: FlightState) -> dict:
    direct = [f for f in state["flights"] if f["stops"] == 0]
    return {"best": min(direct, key=lambda f: f["price"]),
            "message": "Cheapest DIRECT flight found."}


def pick_cheapest_with_stop(state: FlightState) -> dict:
    return {"best": min(state["flights"], key=lambda f: f["price"]),
            "message": "No direct flights exist. Showing cheapest flight WITH a stop."}


def no_flights_found(state: FlightState) -> dict:
    return {"message": f"No flights found for {state['source']} -> {state['destination']}."}


# ---------------- ROUTER (decides only, returns a node name) ----------------
def route_after_search(state: FlightState) -> str:
    flights = state["flights"]
    if not flights:
        return "none"
    if any(f["stops"] == 0 for f in flights):
        return "has_direct"
    return "only_connecting"


# ---------------- BUILD ----------------
builder = StateGraph(FlightState)
builder.add_node("parse_input", parse_input)
builder.add_node("search_flights", search_flights)
builder.add_node("pick_cheapest_direct", pick_cheapest_direct)
builder.add_node("pick_cheapest_with_stop", pick_cheapest_with_stop)
builder.add_node("no_flights_found", no_flights_found)

builder.add_edge(START, "parse_input")
builder.add_edge("parse_input", "search_flights")

# THE NEW LINE:  add_conditional_edges(from_node, router_fn, path_map)
#   path_map = { router's return value : name of the node to go to }
builder.add_conditional_edges(
    "search_flights",
    route_after_search,
    {
        "has_direct":      "pick_cheapest_direct",
        "only_connecting": "pick_cheapest_with_stop",
        "none":            "no_flights_found",
    },
)

# every branch must end somewhere
builder.add_edge("pick_cheapest_direct", END)
builder.add_edge("pick_cheapest_with_stop", END)
builder.add_edge("no_flights_found", END)

graph = builder.compile()


GRAPH_TEXT = """
GRAPH  (solid = fixed edge, [router] = conditional edge)

START -> parse_input -> search_flights -- [route_after_search] --+
   +-- "has_direct"      --> pick_cheapest_direct ----+
   +-- "only_connecting" --> pick_cheapest_with_stop -+--> END
   +-- "none"            --> no_flights_found --------+
"""


def show_graph() -> None:
    """Print the graph as Mermaid text and save it to graph_auto.md.

    View it: open graph_auto.md in VS Code (Markdown preview with a Mermaid
    extension), or paste the text into https://mermaid.live
    Dotted lines = conditional edges (labels are the router's return values).
    """
    mermaid = graph.get_graph().draw_mermaid()
    print(mermaid)
    out_file = Path(__file__).with_name("graph_auto.md")
    out_file.write_text(f"```mermaid\n{mermaid}\n```\n")
    print(f"Saved diagram to {out_file}")


if __name__ == "__main__":
    if "--graph" in sys.argv:
        show_graph()
        sys.exit(0)

    # Always show the graph first, then run the scenarios.
    print(GRAPH_TEXT)

    scenarios = [
        ("Scenario 1: direct flights exist", "maa", "del"),
        ("Scenario 2: only connecting flights", "maa", "ixz"),
        ("Scenario 3: no flights at all", "maa", "xyz"),
    ]
    for title, src, dst in scenarios:
        print(f"\n===== {title} ({src} -> {dst}) =====")
        out = graph.invoke({"source": src, "destination": dst, "date": "2026-12-20"})
        print("message:", out["message"])
        if "best" in out:
            b = out["best"]
            print(f"best   : {b['airline']} Rs.{b['price']} stops={b['stops']}  {b['link']}")
