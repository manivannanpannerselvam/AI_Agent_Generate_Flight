"""
STEP 09 — Real flight data (SerpApi Google Flights). Search only, no booking.

Needs SERPAPI_API_KEY in ./.env

Run from the project root:
    uv run python step09_real_data/flight_search_real.py              # 30 days from today
    uv run python step09_real_data/flight_search_real.py 2027-06-15   # your date

    START -> search_flights -> pick_cheapest -> END

Same graph idea as Step 01. Only the search node changed: mock list -> real API.
Each run uses 1 search from your SerpApi quota.
"""
import json
import os
import sys
from datetime import date, timedelta
from typing import TypedDict
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END

load_dotenv()


class FlightState(TypedDict, total=False):
    source: str
    destination: str
    date: str
    flights: list[dict]
    link: str
    best: dict


def call_serpapi(params: dict) -> dict:
    """The only place that talks to the internet. Never print the URL: it holds the key."""
    key = os.getenv("SERPAPI_API_KEY")
    if not key:
        sys.exit("SERPAPI_API_KEY is missing. Add it to the .env file in the project root.")
    url = "https://serpapi.com/search.json?" + urlencode({**params, "api_key": key})
    try:
        with urlopen(url, timeout=60) as response:
            return json.load(response)
    except HTTPError as e:
        sys.exit(f"SerpApi error {e.code}: {e.read().decode()[:200]}")


def search_flights(state: FlightState) -> dict:
    data = call_serpapi({
        "engine": "google_flights",
        "departure_id": state["source"],
        "arrival_id": state["destination"],
        "outbound_date": state["date"],
        "type": 2,          # 2 = one way
        "stops": 1,         # 1 = nonstop only
        "currency": "SGD",
        "hl": "en",
    })
    if data.get("error"):
        print("SerpApi says:", data["error"])

    flights = []
    for item in data.get("best_flights", []) + data.get("other_flights", []):
        leg = item["flights"][0]      # nonstop -> exactly one leg
        flights.append({
            "airline": leg["airline"],
            "number": leg.get("flight_number", ""),
            "departs": leg["departure_airport"]["time"],
            "arrives": leg["arrival_airport"]["time"],
            "price": item.get("price"),     # sometimes Google shows no price
        })
    return {"flights": flights, "link": data.get("search_metadata", {}).get("google_flights_url", "")}


def pick_cheapest(state: FlightState) -> dict:
    priced = [f for f in state["flights"] if f["price"] is not None]
    return {"best": min(priced, key=lambda f: f["price"]) if priced else {}}


builder = StateGraph(FlightState)
builder.add_node("search_flights", search_flights)
builder.add_node("pick_cheapest", pick_cheapest)
builder.add_edge(START, "search_flights")
builder.add_edge("search_flights", "pick_cheapest")
builder.add_edge("pick_cheapest", END)
graph = builder.compile()


if __name__ == "__main__":
    travel_date = sys.argv[1] if len(sys.argv) > 1 else str(date.today() + timedelta(days=30))
    out = graph.invoke({"source": "SIN", "destination": "TRZ", "date": travel_date})

    print(f"\nSIN -> TRZ on {travel_date}: {len(out['flights'])} direct flight(s)\n")
    for f in sorted(out["flights"], key=lambda f: f["price"] or 10**9):
        price = f"S${f['price']}" if f["price"] is not None else "no price"
        print(f"  {f['airline']:<20} {f['number']:<8} {f['departs']} -> {f['arrives']}  {price}")

    if out["best"]:
        print(f"\nCheapest: {out['best']['airline']} S${out['best']['price']}")
        print(f"Check and book: {out['link']}")
