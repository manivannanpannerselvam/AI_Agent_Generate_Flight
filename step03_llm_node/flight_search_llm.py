"""
STEP 03 — The LLM node (Gemini + structured output)

Run from the project root (needs GEMINI_API_KEY in ./.env):
    uv run python step03_llm_node/flight_search_llm.py

NEW IDEA vs STEP 02
-------------------
Until now the user gave us clean fields (source="maa"). Real users type:
    "cheapest direct flight from Chennai to Delhi next Friday"
A new first node, `understand_request`, asks Gemini to turn that sentence into
STRUCTURED data (airport codes + a real date) and writes it into the state.

KEY CONCEPTS
------------
1. An LLM call is just a node: state in -> LLM -> state update out.
2. llm.with_structured_output(Schema) forces the reply to match a Pydantic
   class, so we get a typed object back instead of free text we'd have to parse.
3. LLMs don't know today's date -> we pass it in the prompt, otherwise
   "next Friday" is meaningless.
4. LLMs can't invent missing facts -> if the user didn't say the destination,
   we branch (Step 02 idea) to a node that asks a follow-up question.

GRAPH
-----
 START -> understand_request --(router)--+--> search_flights -> pick... -> END
                                         +--> ask_for_missing_info ------> END
"""
from datetime import date
from typing import Optional, TypedDict

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END
from pydantic import BaseModel, Field

load_dotenv()  # reads GEMINI_API_KEY from ./.env


# ---------------- the SCHEMA we want the LLM to fill ----------------
class TripRequest(BaseModel):
    """What we need to know to search flights."""
    source: Optional[str] = Field(None, description="Origin airport IATA code, e.g. MAA. null if not stated.")
    destination: Optional[str] = Field(None, description="Destination airport IATA code, e.g. DEL. null if not stated.")
    travel_date: Optional[str] = Field(None, description="Departure date as YYYY-MM-DD. null if not stated.")
    direct_only: bool = Field(True, description="True if the user wants only non-stop flights.")


# max_retries: auto-retry temporary errors (e.g. 503 "high demand") with backoff
llm = ChatGoogleGenerativeAI(model="gemini-flash-lite-latest", temperature=0, max_retries=2, timeout=60)
structured_llm = llm.with_structured_output(TripRequest)


# ---------------- STATE ----------------
class FlightState(TypedDict, total=False):
    user_text: str          # NEW: the raw sentence the user typed
    source: str
    destination: str
    date: str
    direct_only: bool
    missing: list[str]      # NEW: which required fields the LLM couldn't find
    flights: list[dict]
    best: dict
    message: str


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


# ---------------- NODES ----------------
def understand_request(state: FlightState) -> dict:
    """THE LLM NODE: free text -> structured trip."""
    prompt = (
        f"Today's date is {date.today().isoformat()} ({date.today():%A}).\n"
        "Extract the flight search details from the user's message. "
        "Convert city names to IATA airport codes and relative dates "
        "(like 'next Friday') to YYYY-MM-DD. "
        "If something is not stated, return null for it - never guess.\n\n"
        f"User message: {state['user_text']}"
    )
    trip: TripRequest = structured_llm.invoke(prompt)
    print(f"[understand_request] LLM returned: {trip}")

    missing = [name for name, val in
               [("source", trip.source), ("destination", trip.destination), ("date", trip.travel_date)]
               if not val]
    update = {"missing": missing, "direct_only": trip.direct_only}
    if not missing:
        update.update(source=trip.source.upper(), destination=trip.destination.upper(), date=trip.travel_date)
    return update


def ask_for_missing_info(state: FlightState) -> dict:
    return {"message": f"I need more info. Please tell me your: {', '.join(state['missing'])}."}


def search_flights(state: FlightState) -> dict:
    flights = MOCK_DB.get((state["source"], state["destination"]), [])
    print(f"[search_flights] {state['source']} -> {state['destination']} on {state['date']}: {len(flights)} flight(s)")
    return {"flights": flights}


def pick_best(state: FlightState) -> dict:
    flights = state["flights"]
    if not flights:
        return {"message": "No flights found for that route."}
    pool = [f for f in flights if f["stops"] == 0] if state["direct_only"] else flights
    if not pool:
        return {"message": "No direct flights exist on that route."}
    return {"best": min(pool, key=lambda f: f["price"]), "message": "Best option found."}


# ---------------- ROUTER ----------------
def route_after_understanding(state: FlightState) -> str:
    return "need_more_info" if state["missing"] else "ok"


# ---------------- BUILD ----------------
builder = StateGraph(FlightState)
builder.add_node("understand_request", understand_request)
builder.add_node("ask_for_missing_info", ask_for_missing_info)
builder.add_node("search_flights", search_flights)
builder.add_node("pick_best", pick_best)

builder.add_edge(START, "understand_request")
builder.add_conditional_edges(
    "understand_request",
    route_after_understanding,
    {"ok": "search_flights", "need_more_info": "ask_for_missing_info"},
)
builder.add_edge("search_flights", "pick_best")
builder.add_edge("pick_best", END)
builder.add_edge("ask_for_missing_info", END)

graph = builder.compile()


if __name__ == "__main__":
    tests = [
        "cheapest direct flight from Chennai to Delhi next Friday",
        "I want to fly from Chennai to Bangalore on 25 December",
        "book me a flight to Delhi",               # source + date missing
    ]
    for text in tests:
        print(f"\n===== USER: {text!r} =====")
        out = graph.invoke({"user_text": text})
        print("message:", out["message"])
        if "best" in out:
            b = out["best"]
            print(f"best   : {b['airline']} Rs.{b['price']} stops={b['stops']}  {b['link']}")
