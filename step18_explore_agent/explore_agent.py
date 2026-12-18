"""
STEP 18b - the agent: "where can I go?" (the model chooses between two tools)

Run from the project root:
    uv run python step18_explore_agent/explore_agent.py
    uv run python step18_explore_agent/explore_agent.py "Where can I go from SIN on 2027-03-10 under S$120?"

    START -> agent --(wants a tool?)--yes--> tools --+
               ^                                      |
               +--------------------------------------+
               +--no (final answer)--> END

Tools:  explore_destinations  one SerpApi Explore search: many cheap ideas (leads, not offers)
        check_fare            one SerpApi Google Flights search: the real nonstop fare for ONE route

NEW COMPARED WITH STEP 04
-------------------------
1. The model DECIDES the order: explore first, then maybe confirm a few ideas. Python does not script it.
2. BUDGET IN CODE: every SerpApi search is counted, and after MAX_SEARCHES the tool refuses.
   A prompt can be ignored by a model. A counter cannot. Never rely on a prompt to protect money.
3. TOOLS NEVER CRASH THE AGENT: errors come back as {"error": ...}, so the model can explain them.
4. GROUNDING CHECK (idea from Step 17a): every number in the final answer must appear in a tool result.
5. recursion_limit: a hard stop on the number of loop turns, in case the model keeps calling tools.

Cost per question: at most MAX_SEARCHES SerpApi searches (Explore repeated within an hour is free: cached),
plus 2 to 5 model calls. Nothing is booked, and nothing is emailed.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.append(str(HERE))
sys.path.append(str(ROOT / "step09_real_data"))
load_dotenv()

from explore_destinations import explore_destinations as explore_api   # noqa: E402  Step 18a
from flight_search_real import search_flights as flight_search_api      # noqa: E402  Step 09

MAX_SEARCHES = 3
budget = {"used": 0}                    # reset for every question


def spend_search() -> bool:
    """True if we still have budget (and count this search). Enforced in code, not in the prompt."""
    if budget["used"] >= MAX_SEARCHES:
        return False
    budget["used"] += 1
    return True


# ---------------- 1. THE TOOLS ----------------
@tool
def explore_destinations(origin: str, travel_date: str, max_price: int) -> list[dict] | dict:
    """Find cheap nonstop one-way destinations from an airport on a date.

    Args:
        origin: Origin airport IATA code, e.g. SIN.
        travel_date: Departure date, YYYY-MM-DD, within the next 6 months.
        max_price: Highest price in SGD to include.

    Returns up to 10 ideas (city, country, airport code, price in SGD, airline, flight minutes).
    These are LEADS from Google Explore, not confirmed fares.
    """
    print(f"   >>> TOOL: explore_destinations({origin}, {travel_date}, {max_price})")
    if not spend_search():
        return {"error": f"Search budget used up ({MAX_SEARCHES}). Answer with what you already have."}
    try:
        return explore_api(origin, travel_date, max_price, limit=10)
    except Exception as e:
        return {"error": str(e)[:200]}


@tool
def check_fare(source: str, destination: str, travel_date: str) -> dict:
    """Check the real cheapest nonstop one-way fare for ONE route and date (Google Flights).

    Args:
        source: Origin airport IATA code, e.g. SIN.
        destination: Destination airport IATA code, e.g. BKK.
        travel_date: Departure date, YYYY-MM-DD.

    Returns the cheapest fare in SGD with airline and departure time, or an error.
    """
    print(f"   >>> TOOL: check_fare({source}, {destination}, {travel_date})")
    if not spend_search():
        return {"error": f"Search budget used up ({MAX_SEARCHES}). Answer with what you already have."}
    try:
        found = flight_search_api({"source": source.upper(), "destination": destination.upper(), "date": travel_date})
    except SystemExit as e:             # Step 09 exits on an API error: turn it into a normal error
        return {"error": str(e)[:200]}
    priced = [f for f in found["flights"] if f["price"] is not None]
    if not priced:
        return {"route": f"{source.upper()}->{destination.upper()}", "error": "no priced nonstop flights found"}
    best = min(priced, key=lambda f: f["price"])
    return {"route": f"{source.upper()}->{destination.upper()}", "date": travel_date, "price": best["price"],
            "airline": best["airline"], "departs": best["departs"], "nonstop_options": len(priced)}


tools = [explore_destinations, check_fare]
_llm = None


def get_llm():
    global _llm
    if _llm is None:
        _llm = ChatGoogleGenerativeAI(model="gemini-flash-lite-latest", temperature=0, max_retries=4, timeout=60) \
            .bind_tools(tools)
    return _llm


# ---------------- 2. STATE + AGENT NODE ----------------
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]


def agent(state: AgentState) -> dict:
    system = SystemMessage(content=(
        f"You help someone choose where to fly. Today is {date.today().isoformat()}. Prices are in SGD, nonstop, one way.\n"
        f"Rules: first call explore_destinations. Then you MAY confirm the 1 or 2 most interesting ideas with check_fare. "
        f"You have at most {MAX_SEARCHES} searches in total, so do not waste them.\n"
        "If the user did not give an origin, a date or a budget, ask for it instead of guessing.\n"
        "Final answer: a short list of up to 3 places. For each: city, price, airline, and one short reason. "
        "Say which prices are confirmed (check_fare) and which are only ideas from Explore.\n"
        "Use ONLY numbers from the tool results. Never invent a price. You cannot book anything."))
    return {"messages": [get_llm().invoke([system] + state["messages"])]}


builder = StateGraph(AgentState)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(tools))
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")
graph = builder.compile()


# ---------------- 3. GROUNDING CHECK ----------------
def numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d+", text))


def check_grounding(messages) -> None:
    allowed = set()
    for m in messages:
        if type(m).__name__ in ("ToolMessage", "HumanMessage"):
            allowed |= numbers_in(str(m.content))
    allowed |= numbers_in(date.today().isoformat())
    invented = numbers_in(messages[-1].text) - allowed
    print("grounding check:", "OK, every number comes from a tool result or your question" if not invented
          else f"WARNING, numbers not found in any tool result: {sorted(invented)}")


def show_trace(messages) -> None:
    for m in messages:
        kind = type(m).__name__
        if kind == "AIMessage" and m.tool_calls:
            print(f"[AI]    wants -> {[(c['name'], c['args']) for c in m.tool_calls]}")
        elif kind == "ToolMessage":
            print(f"[Tool]  {str(m.content)[:110]}...")


def ask(question: str) -> None:
    budget["used"] = 0
    print(f"\n================ {question!r} ================")
    try:
        out = graph.invoke({"messages": [HumanMessage(content=question)]}, {"recursion_limit": 12})
    except Exception as e:
        print(f"Agent stopped: {type(e).__name__}: {str(e)[:150]}")
        return
    show_trace(out["messages"])
    print(f"\n[Answer]\n{out['messages'][-1].text}\n")
    check_grounding(out["messages"])
    print(f"SerpApi searches used: {budget['used']} of {MAX_SEARCHES}")


if __name__ == "__main__":
    ask(sys.argv[1] if len(sys.argv) > 1 else
        "Where can I go from Singapore on 2027-02-16 for under S$150? I like beaches.")
