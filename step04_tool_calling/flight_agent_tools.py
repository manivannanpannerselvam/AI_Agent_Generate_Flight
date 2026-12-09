"""
STEP 04 — Tool Calling (the agent loop)

Run from the project root:
    uv run python step04_tool_calling/flight_agent_tools.py

NEW IDEA vs STEP 03
-------------------
Step 03: the LLM only EXTRACTED data. Python decided what to run next.
Step 04: the LLM DECIDES to call a function (a "tool"), sees the result,
         and then writes the final answer. The loop is:

            START -> agent --(wants a tool?)--yes--> tools --+
                       ^                                      |
                       +--------------------------------------+
                       |
                       +--no (final answer)--> END

KEY CONCEPTS
------------
1. @tool            : turns a normal Python function into a tool. The function
                      NAME, ARGUMENT TYPES and DOCSTRING are sent to the LLM
                      so it knows what the tool does and how to call it.
2. llm.bind_tools() : tells the model "these tools exist".
3. The LLM never RUNS a tool. It only REPLIES with a request:
        AIMessage(tool_calls=[{"name": "search_flights", "args": {...}}])
   Our graph runs the function.
4. ToolNode         : prebuilt node. Reads that request, runs the function,
                      appends a ToolMessage with the result.
5. tools_condition  : prebuilt router. tool_calls present -> "tools", else END.
6. messages state   : a list that APPENDS (add_messages reducer). The whole
                      conversation (human, AI, tool results) lives here.
"""
from datetime import date
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

load_dotenv()


# ---------------- 1. THE TOOL ----------------
MOCK_DB = {
    ("MAA", "DEL"): [
        {"airline": "IndiGo",   "price": 4800, "stops": 0, "link": "https://example.com/indigo/6E-201"},
        {"airline": "SpiceJet", "price": 4200, "stops": 1, "link": "https://example.com/spicejet/SG-118"},
        {"airline": "Vistara",  "price": 6100, "stops": 0, "link": "https://example.com/vistara/UK-832"},
    ],
    ("MAA", "BLR"): [
        {"airline": "IndiGo",   "price": 2900, "stops": 0, "link": "https://example.com/indigo/6E-512"},
        {"airline": "Air India","price": 3400, "stops": 0, "link": "https://example.com/airindia/AI-503"},
    ],
}


@tool
def search_flights(source: str, destination: str, travel_date: str) -> list[dict]:
    """Search available flights between two airports on a date.

    Args:
        source: Origin airport IATA code, e.g. MAA.
        destination: Destination airport IATA code, e.g. DEL.
        travel_date: Departure date in YYYY-MM-DD format.

    Returns a list of flights with airline, price (INR), stops and booking link.
    """
    print(f"   >>> TOOL RUNNING: search_flights({source}, {destination}, {travel_date})")
    return MOCK_DB.get((source.upper(), destination.upper()), [])


tools = [search_flights]

llm = ChatGoogleGenerativeAI(model="gemini-flash-lite-latest", temperature=0, max_retries=4, timeout=60)
llm_with_tools = llm.bind_tools(tools)          # 2. tell the model the tools exist


# ---------------- STATE ----------------
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]     # 6. append, don't overwrite


# ---------------- NODES ----------------
def agent(state: AgentState) -> dict:
    """The LLM node. Either asks for a tool, or gives the final answer."""
    system = SystemMessage(content=(
        f"You are a flight search assistant. Today is {date.today().isoformat()} ({date.today():%A}). "
        "Use the search_flights tool to find flights (convert city names to IATA codes and "
        "relative dates to YYYY-MM-DD). The user wants the CHEAPEST option that respects "
        "their request (direct only if they say direct). Answer with the airline, price, "
        "stops and the booking link. If information is missing, ask the user instead of guessing."
    ))
    response = llm_with_tools.invoke([system] + state["messages"])
    return {"messages": [response]}              # appended by add_messages


# ---------------- BUILD ----------------
builder = StateGraph(AgentState)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(tools))       # 4. runs the requested tool(s)

builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)   # 5. tool_calls? -> "tools" else END
builder.add_edge("tools", "agent")               # THE LOOP: tool result goes back to the LLM

graph = builder.compile()


def show_trace(messages):
    for m in messages:
        kind = type(m).__name__
        if kind == "HumanMessage":
            print(f"[Human]    {m.text}")
        elif kind == "AIMessage":
            if m.tool_calls:
                print(f"[AI]       wants tool -> {[(c['name'], c['args']) for c in m.tool_calls]}")
            else:
                print(f"[AI]       {m.text}")
        elif kind == "ToolMessage":
            print(f"[Tool]     result: {str(m.content)[:90]}...")


if __name__ == "__main__":
    tests = [
        "cheapest direct flight from Chennai to Delhi next Friday",
        "hi, what can you do?",                 # no tool needed
        "find me a flight to Delhi",            # missing info
    ]
    for text in tests:
        print(f"\n================ {text!r} ================")
        out = graph.invoke({"messages": [HumanMessage(content=text)]})
        show_trace(out["messages"])
