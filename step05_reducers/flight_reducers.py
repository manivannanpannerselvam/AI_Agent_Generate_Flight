"""
STEP 05 — Reducers

Run from the project root:
    uv run python step05_reducers/flight_reducers.py

THE PROBLEM
-----------
We want to search several airlines AT THE SAME TIME (parallel nodes), and every
node writes its flights into the SAME state key, "flights".

        ┌─> search_indigo ────┐
 START ─┼─> search_airindia ──┼─> pick_cheapest -> END
        └─> search_spicejet ──┘

Default rule (Step 01): a returned value OVERWRITES the old value.
Three nodes overwriting one key at once = a conflict. Which one wins?

THE FIX: A REDUCER
------------------
A reducer is a function  reducer(old_value, new_value) -> merged_value
attached to a state key with Annotated:

        flights: Annotated[list, operator.add]

Now a node's return value is not stored directly; it is MERGED into the old value
using the reducer. Same mechanism as add_messages in Step 04 (a ready-made
reducer that appends messages).

This file runs the SAME graph three times with three different state definitions:
    PART A: no reducer          -> error
    PART B: operator.add        -> lists are concatenated
    PART C: custom reducer      -> our own merge rule (sorted by price)
"""
import operator
from typing import Annotated, TypedDict

from langgraph.graph import StateGraph, START, END


# ---------------- mock per-airline data ----------------
def indigo_flights():
    return [{"airline": "IndiGo", "price": 4800, "stops": 0, "link": "https://example.com/indigo/6E-201"},
            {"airline": "IndiGo", "price": 5200, "stops": 0, "link": "https://example.com/indigo/6E-305"}]

def airindia_flights():
    return [{"airline": "Air India", "price": 5600, "stops": 0, "link": "https://example.com/airindia/AI-440"}]

def spicejet_flights():
    return [{"airline": "SpiceJet", "price": 4200, "stops": 1, "link": "https://example.com/spicejet/SG-118"},
            {"airline": "SpiceJet", "price": 4500, "stops": 0, "link": "https://example.com/spicejet/SG-122"}]


# ---------------- custom reducer for PART C ----------------
def merge_sorted_by_price(old: list, new: list) -> list:
    """Concatenate AND keep the list sorted by price, cheapest first."""
    return sorted(old + new, key=lambda f: f["price"])


# ---------------- three state definitions: ONLY the flights line differs ----------------
class StateA(TypedDict, total=False):
    flights: list                                           # no reducer -> overwrite

class StateB(TypedDict, total=False):
    flights: Annotated[list, operator.add]                  # built-in reducer: list + list

class StateC(TypedDict, total=False):
    flights: Annotated[list, merge_sorted_by_price]         # our own reducer


def build_graph(state_schema):
    """Same graph every time; only the state schema changes."""
    def search_indigo(state):    return {"flights": indigo_flights()}
    def search_airindia(state):  return {"flights": airindia_flights()}
    def search_spicejet(state):  return {"flights": spicejet_flights()}

    def pick_cheapest(state):
        print(f"   pick_cheapest sees {len(state['flights'])} flights: "
              f"{[(f['airline'], f['price']) for f in state['flights']]}")
        return {}

    b = StateGraph(state_schema)
    b.add_node("search_indigo", search_indigo)
    b.add_node("search_airindia", search_airindia)
    b.add_node("search_spicejet", search_spicejet)
    b.add_node("pick_cheapest", pick_cheapest)

    # FAN-OUT: three edges leave START -> the three nodes run in the SAME step (parallel)
    b.add_edge(START, "search_indigo")
    b.add_edge(START, "search_airindia")
    b.add_edge(START, "search_spicejet")

    # FAN-IN: a LIST of sources -> pick_cheapest waits until ALL three have finished
    b.add_edge(["search_indigo", "search_airindia", "search_spicejet"], "pick_cheapest")
    b.add_edge("pick_cheapest", END)
    return b.compile()


if __name__ == "__main__":
    print("PART A: no reducer (default = overwrite)")
    try:
        build_graph(StateA).invoke({})
    except Exception as e:
        print(f"   FAILED -> {type(e).__name__}: {str(e).splitlines()[0]}")

    print("\nPART B: Annotated[list, operator.add]")
    build_graph(StateB).invoke({})

    print("\nPART C: custom reducer (concatenate + sort by price)")
    build_graph(StateC).invoke({})
