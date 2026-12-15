"""
STEP 07 — Checkpointing & memory

Run from the project root:
    uv run python step07_checkpointing/flight_memory.py

THE PROBLEM
-----------
Until now every graph.invoke() started with a BLANK state. The graph forgot
everything the moment it finished. A real assistant must remember:
    turn 1: "MAA -> DEL on 20 Dec"
    turn 2: "what about 21 Dec?"      <- must remember the route!

THE FIX: A CHECKPOINTER
-----------------------
    graph = builder.compile(checkpointer=InMemorySaver())

After EVERY node, LangGraph saves a snapshot (a "checkpoint") of the state.
Snapshots are filed under a THREAD ID that you pass on every call:

    config = {"configurable": {"thread_id": "friend-1"}}
    graph.invoke({...}, config)

- same thread_id      -> state is loaded first, so new input is MERGED into old state
- different thread_id -> a separate, empty conversation

KEY CONCEPTS
------------
1. Checkpointer : saver object.  InMemorySaver = lost when the program ends.
                  SqliteSaver   = stored in a .db file, survives restarts.
2. thread_id    : the "conversation id". (In the real app: one per price watch.)
3. get_state(config)          : read the latest snapshot.
4. get_state_history(config)  : every snapshot, newest first (time travel).
5. Reducer + memory           : `searches` uses operator.add (Step 05), so each
                                turn APPENDS to a history instead of replacing it.

PARTS
-----
    PART A: InMemorySaver - turn 2 sends ONLY a new date, route is remembered
    PART B: a different thread_id starts empty (no leaking between users)
    PART C: get_state / get_state_history - look inside the checkpoints
    PART D: SqliteSaver - memory survives a program restart (run the file twice!)

GRAPH (same shape as Step 01/02, no LLM so it runs offline)
-----
    START -> validate --(router)--+--> search -> pick_best -> END
                                  +--> ask_for_missing_info ---> END
"""
import operator
import sqlite3
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import StateGraph, START, END


# ---------------- STATE ----------------
class FlightState(TypedDict, total=False):
    source: str
    destination: str
    date: str
    missing: list[str]
    flights: list[dict]
    best: dict
    message: str
    searches: Annotated[list, operator.add]   # memory: one entry appended per turn


MOCK_DB = {
    ("MAA", "DEL"): [
        {"airline": "IndiGo",  "price": 4800, "stops": 0, "link": "https://example.com/indigo/6E-201"},
        {"airline": "Vistara", "price": 6100, "stops": 0, "link": "https://example.com/vistara/UK-832"},
    ],
    ("MAA", "BLR"): [
        {"airline": "IndiGo",    "price": 2900, "stops": 0, "link": "https://example.com/indigo/6E-512"},
        {"airline": "Air India", "price": 3400, "stops": 0, "link": "https://example.com/airindia/AI-503"},
    ],
}


# ---------------- NODES ----------------
def validate(state: FlightState) -> dict:
    """Check the fields. With memory, fields from earlier turns are ALREADY in state."""
    missing = [k for k in ("source", "destination", "date") if not state.get(k)]
    return {"missing": missing}


def ask_for_missing_info(state: FlightState) -> dict:
    return {"message": f"I need more info. Please tell me your: {', '.join(state['missing'])}.",
            "best": None}


def search(state: FlightState) -> dict:
    flights = MOCK_DB.get((state["source"].upper(), state["destination"].upper()), [])
    print(f"   [search] {state['source']} -> {state['destination']} on {state['date']}: {len(flights)} flight(s)")
    return {"flights": flights}


def pick_best(state: FlightState) -> dict:
    if not state["flights"]:
        return {"best": None, "message": "No flights found for that route.",
                "searches": [f"{state['source']}->{state['destination']} {state['date']}: none"]}
    best = min(state["flights"], key=lambda f: f["price"])
    return {"best": best, "message": "Best option found.",
            "searches": [f"{state['source']}->{state['destination']} {state['date']}: "
                         f"{best['airline']} Rs.{best['price']}"]}


def route_after_validate(state: FlightState) -> str:
    return "need_more_info" if state["missing"] else "ok"


# ---------------- BUILD (checkpointer is passed to compile) ----------------
def build_graph(checkpointer):
    b = StateGraph(FlightState)
    b.add_node("validate", validate)
    b.add_node("ask_for_missing_info", ask_for_missing_info)
    b.add_node("search", search)
    b.add_node("pick_best", pick_best)

    b.add_edge(START, "validate")
    b.add_conditional_edges("validate", route_after_validate,
                            {"ok": "search", "need_more_info": "ask_for_missing_info"})
    b.add_edge("search", "pick_best")
    b.add_edge("pick_best", END)
    b.add_edge("ask_for_missing_info", END)
    return b.compile(checkpointer=checkpointer)      # <-- THE NEW LINE


def ask(graph, thread_id: str, label: str, new_input: dict) -> dict:
    """Send one turn on a given thread and print the result."""
    config = {"configurable": {"thread_id": thread_id}}
    print(f"\n[{thread_id}] {label}  input={new_input}")
    out = graph.invoke(new_input, config)
    print(f"   message: {out['message']}")
    if out.get("best"):
        b = out["best"]
        print(f"   best   : {b['airline']} Rs.{b['price']}  {b['link']}")
    return out


if __name__ == "__main__":
    # ======== PART A: memory inside one thread ========
    print("=" * 20, "PART A: InMemorySaver, same thread_id", "=" * 20)
    mem_graph = build_graph(InMemorySaver())
    ask(mem_graph, "friend-1", "turn 1: full request",
        {"source": "maa", "destination": "del", "date": "2026-12-20"})
    
    ask(mem_graph, "friend-1", "turn 2: ONLY a new date (route remembered!)",
        {"date": "2026-12-21"})
    
    ask(mem_graph, "friend-1", "turn 3: ONLY a new destination",
        {"destination": "blr"})

    # ======== PART B: threads are isolated ========
    print("\n" + "=" * 20, "PART B: a different thread_id starts empty", "=" * 20)
    ask(mem_graph, "friend-2", "first message, only a date", {"date": "2026-12-22"})

    # ======== PART C: look inside the checkpoints ========
    print("\n" + "=" * 20, "PART C: get_state / get_state_history", "=" * 20)
    config = {"configurable": {"thread_id": "friend-1"}}
    snap = mem_graph.get_state(config)
    print("latest state of friend-1:")
    print("   source/destination/date:", snap.values["source"], snap.values["destination"], snap.values["date"])
    print("   searches memory        :", snap.values["searches"])
    print("   next node to run       :", snap.next or "(finished)")
    history = list(mem_graph.get_state_history(config))
    print(f"   total checkpoints saved: {len(history)}  (one after every node, newest first)")
    for s in history[:4]:
        print(f"      step {s.metadata['step']:>2}  next={s.next or '()'}")

    # ======== PART D: survive a restart ========
    print("\n" + "=" * 20, "PART D: SqliteSaver (survives restarts)", "=" * 20)
    db_path = Path(__file__).with_name("memory.db")
    conn = sqlite3.connect(db_path, check_same_thread=False)
    sql_graph = build_graph(SqliteSaver(conn))
    existing = sql_graph.get_state({"configurable": {"thread_id": "friend-sql"}})
    if existing.values:
        print(f"   Found saved memory from a PREVIOUS run: {existing.values['searches']}")
        ask(sql_graph, "friend-sql", "new run: ONLY a new date (route remembered from last run!)",
            {"date": "2026-12-25"})
    else:
        print("   No saved memory yet -> first run.")
        ask(sql_graph, "friend-sql", "first run: full request",
            {"source": "maa", "destination": "del", "date": "2026-12-20"})
        print("\n   >>> Now RUN THIS FILE AGAIN. PART D will remember the route.")
    print(f"   (memory stored in {db_path.name}; delete that file to reset)")
