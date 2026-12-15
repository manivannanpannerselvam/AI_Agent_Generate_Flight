"""
STEP 08 — Human-in-the-loop

Run from the project root:
    uv run python step08_human_in_the_loop/flight_approval.py

IDEA
----
The graph PAUSES, asks you a question, and continues with your answer.

    START -> search -> ask_approval --(yes)--> give_link -> END
                          (pause)    --(anything else)--> cancel -> END

THREE THINGS TO LEARN
---------------------
1. interrupt(question)    : pauses the graph inside a node.
2. Command(resume=answer) : continues it; interrupt() now RETURNS your answer.
3. Checkpointer + thread_id (Step 07) : needed, because the paused state is saved.

Note: on resume, the paused node runs again from its FIRST line.
"""
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, interrupt


class FlightState(TypedDict, total=False):
    best: dict
    answer: str
    message: str


def search(state: FlightState) -> dict:
    return {"best": {"airline": "IndiGo", "price": 4800, "link": "https://example.com/indigo/6E-201"}}


def ask_approval(state: FlightState) -> dict:
    best = state["best"]
    answer = interrupt(f"{best['airline']} Rs.{best['price']}. Book it? (yes/no): ")   # PAUSE
    return {"answer": answer.strip().lower()}


def give_link(state: FlightState) -> dict:
    return {"message": f"Approved. Complete payment here: {state['best']['link']}"}


def cancel(state: FlightState) -> dict:
    return {"message": "Not approved. Nothing was booked."}


def route_after_approval(state: FlightState) -> str:
    return "give_link" if state["answer"] == "yes" else "cancel"   # only "yes" approves


builder = StateGraph(FlightState)
builder.add_node("search", search)
builder.add_node("ask_approval", ask_approval)
builder.add_node("give_link", give_link)
builder.add_node("cancel", cancel)

builder.add_edge(START, "search")
builder.add_edge("search", "ask_approval")
builder.add_conditional_edges("ask_approval", route_after_approval, ["give_link", "cancel"])
builder.add_edge("give_link", END)
builder.add_edge("cancel", END)

graph = builder.compile(checkpointer=InMemorySaver())


if __name__ == "__main__":
    config = {"configurable": {"thread_id": "friend-1"}}

    # 1st call: runs until interrupt(), then stops
    out = graph.invoke({}, config)
    question = out["__interrupt__"][0].value
    print("Graph is paused. Next node:", graph.get_state(config).next)

    # you answer
    reply = input(question)

    # 2nd call: same thread_id, resumes with your answer
    out = graph.invoke(Command(resume=reply), config)
    print(out["message"])
