"""
STEP 18a - one tool: "where can I fly from here, cheaply?" (SerpApi Google Travel Explore)

Run from the project root:
    uv run python step18_explore_agent/explore_destinations.py                       # SIN, 2027-02-16, up to S$400
    uv run python step18_explore_agent/explore_destinations.py SIN 2027-03-10 200    # origin, date, max price

Each run uses 1 SerpApi search (the same search again within an hour is free: SerpApi caches it).
No model yet: this step is only about the DATA the agent will use.

KEY CONCEPTS
------------
1. A TOOL is an ordinary function with clear inputs and a clean output. In Step 18b the LLM will decide
   when to call it, so it must be safe, predictable, and return small tidy data (not the raw API reply).
2. What we learned by trying: Explore returns NOTHING for a one-way search without a travel date
   ("Empty results"), and it also gave nothing when we added the stops / max_price filters.
   So we send only the parameters that are known to work and filter nonstop + price in Python.
   (Defaults to watch: round trip and USD unless told otherwise, so we set type=2 and currency=SGD.)
3. Explore prices are LEADS, not offers. Step 18b confirms a lead with the normal flight search.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "step09_real_data"))
from flight_search_real import call_serpapi   # noqa: E402  the one place that talks to SerpApi (never prints the key)


def explore_destinations(origin: str, travel_date: str, max_price: int, limit: int = 10) -> list[dict]:
    """Cheapest NONSTOP one-way destinations from `origin` on `travel_date` (YYYY-MM-DD, within about 6 months)."""
    try:
        data = call_serpapi({
            "engine": "google_travel_explore",
            "departure_id": origin.upper(),
            "outbound_date": travel_date,   # required: without a date, one-way Explore returns nothing
            "type": 2,                      # 2 = one way (the default would be round trip)
            "currency": "SGD",
            "hl": "en",
        })
    except SystemExit as e:         # call_serpapi exits on a missing key or an API error: turn it into an error a caller can catch
        raise RuntimeError(str(e)) from None
    if data.get("error"):
        raise RuntimeError(f"SerpApi says: {data['error']}")

    ideas = []
    for d in data.get("destinations", []):
        price = d.get("flight_price")
        if price is None or price > max_price or d.get("number_of_stops") != 0:    # price and nonstop filters, in Python
            continue
        ideas.append({                              # keep only what we need: small and tidy
            "city": d.get("name"),
            "country": d.get("country"),
            "airport": (d.get("destination_airport") or {}).get("code"),
            "price": price,
            "date": d.get("start_date"),
            "airline": d.get("airline"),
            "minutes": d.get("flight_duration"),
        })
    return sorted(ideas, key=lambda i: i["price"])[:limit]


if __name__ == "__main__":
    origin = sys.argv[1] if len(sys.argv) > 1 else "SIN"
    travel_date = sys.argv[2] if len(sys.argv) > 2 else "2027-02-16"
    max_price = int(sys.argv[3]) if len(sys.argv) > 3 else 400

    results = explore_destinations(origin, travel_date, max_price)
    print(f"\nNonstop one-way from {origin.upper()} on {travel_date}, up to S${max_price}: {len(results)} idea(s)\n")
    for i in results:
        hours = f"{i['minutes'] / 60:.1f}h" if i["minutes"] else "?"
        print(f"  S${i['price']:<5} {str(i['city']):<34} {str(i['country']):<14} {str(i['airport']):<4} "
              f"{str(i['airline']):<20} {hours}")
