"""
STEP 15 - the Step 14 graph, plus memory between days

    START -> search -> save_history -> pick_candidate -> (none) END
                                           |   ^
                           send_alert_email   |
                                 -> ask_approval (PAUSE) --yes--> send_booking_link -> finish_watch -> END
                                                         --no---> reject (saved in the DB) -+

New compared with Step 14:
  save_history  every option found is written to price_history (one row per option per day)
  rejected      a dict {option id: price when rejected}, loaded from the watch, saved back on every reject.
                Rule: a rejected option is hidden tomorrow unless its price is LOWER than when you rejected it.
  finish_watch  after Approve the watch is marked done, so the daily job skips it.
"""
import os
import sys
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlencode

from dotenv import load_dotenv
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt

ROOT = Path(__file__).resolve().parent.parent
for folder in ("step15_daily_scheduler", "step14_price_watch", "step12_approve_from_email", "step17_explain_deal"):
    sys.path.append(str(ROOT / folder))
load_dotenv()

import db                                          # noqa: E402
from flight_agent_watch import send_gmail          # noqa: E402  Step 14 email sender
from links import make_link                        # noqa: E402  Step 12 signed link
from watch_links import make_stop_link             # noqa: E402
from explain_deal import explain_deal, explain_today   # noqa: E402  Step 17: plain-language note


class DailyState(TypedDict, total=False):
    watch_id: int
    email: str | None         # who gets the alerts (None = you)
    first_search: bool        # True only for the very first search of a new watch
    source: str
    destination: str
    date: str
    min_price: int
    max_price: int
    options: list[dict]
    rejected: dict            # option id -> price when you rejected it
    candidate: dict
    explanation: str          # Step 17: plain-language note about the candidate ("" = none)
    answer: str
    message: str
    booking_link: str


def google_flights_link(source: str, destination: str, day: str) -> str:
    """A real Google Flights page for this route and date (one way). You pick the flight there."""
    query = f"Flights from {source} to {destination} on {day} one way"
    return "https://www.google.com/travel/flights?" + urlencode({"q": query, "curr": "SGD"})


def fake_search(state: DailyState) -> dict:
    """Fake prices. FAKE_SHIFT=-20 makes everything S$20 cheaper (to test 'price dropped')."""
    shift = int(os.environ.get("FAKE_SHIFT", "0"))
    rows = [("Air India Express", "06:30", 334), ("Scoot", "09:15", 336),
            ("Singapore Airlines", "13:00", 410), ("IndiGo", "18:40", 298),
            ("Scoot", "22:10", 345), ("Air India", "07:50", 352)]
    return {"options": [
        {"id": f"{a}-{t}", "airline": a, "depart": t, "price": p + shift,
         "link": google_flights_link(state["source"], state["destination"], state["date"])}
        for a, t, p in rows]}


def serpapi_search(state: DailyState) -> dict:
    """REAL search: 1 SerpApi search (nonstop, one way, SGD). Reuses the Step 09 code."""
    sys.path.append(str(ROOT / "step09_real_data"))
    from flight_search_real import search_flights        # imported here so fake runs never need the key
    try:
        found = search_flights(state)
    except SystemExit as e:                               # Step 09 exits on a missing key or an API error
        raise RuntimeError(str(e)) from None
    options = [{"id": f"{f['airline']}-{f['departs'].split()[-1]}", "airline": f["airline"],
                "depart": f["departs"].split()[-1], "price": f["price"],
                "link": found["link"] or google_flights_link(state["source"], state["destination"], state["date"])}
               for f in found["flights"] if f["price"] is not None]
    return {"options": options}


def build_graph(saver, search=fake_search, send_mail=send_gmail):
    def save_history(state: DailyState) -> dict:
        db.save_prices(state["watch_id"], state["options"])
        return {}

    def pick_candidate(state: DailyState) -> dict:
        rejected = state.get("rejected", {})
        ok = [o for o in state["options"]
              if state["min_price"] <= o["price"] <= state["max_price"]
              and not (o["id"] in rejected and o["price"] >= rejected[o["id"]])]
        if not ok:
            return {"candidate": {}, "message": "No new option in your price range today."}
        return {"candidate": min(ok, key=lambda o: o["price"])}

    def explain(state: DailyState) -> dict:
        """Step 17: Python facts -> LLM words -> number check. Never blocks the alert."""
        try:
            past = db.daily_cheapest(state["watch_id"])
            c = state["candidate"]
            if len(past) < 3:                   # too little history: compare with today's other options
                return {"explanation": explain_today(c["price"], [o["price"] for o in state["options"]],
                                                     state["min_price"], state["max_price"], c["airline"],
                                                     f"{state['source']} -> {state['destination']}")}
            return {"explanation": explain_deal(c["price"], past, state["min_price"], state["max_price"],
                                                c["airline"], f"{state['source']} -> {state['destination']}")}
        except Exception:
            return {"explanation": ""}

    def route_on_candidate(state: DailyState) -> str:
        if state["candidate"]:
            return "explain"
        # nothing fits: stay silent on daily runs, but on a NEW watch's first search tell the user
        # (not when they just rejected everything: then `rejected` is not empty)
        if state.get("first_search") and not state.get("rejected"):
            return "send_first_status"
        return END

    def send_first_status(state: DailyState) -> dict:
        """First search found nothing in range: say so, with today's cheapest price, so the user is not left guessing."""
        route = f"{state['source']} -> {state['destination']}"
        if state["options"]:
            c = min(state["options"], key=lambda o: o["price"])
            today = f"Cheapest right now: {c['airline']} at {c['depart']}, S${c['price']}."
        else:
            today = "We could not find any fares for this date today."
        send_mail(
            f"Watching {route} on {state['date']}: no fare in your range yet",
            f"We checked {route} on {state['date']} just now.\n"
            f"No fare fits your range of S${state['min_price']} to S${state['max_price']} yet.\n{today}\n\n"
            "We will check again every day at 8:00 AM (Singapore time) and email you when one fits.\n"
            f"\nStop watching this trip:\n{make_stop_link(state['watch_id'])}\n",
            to=state.get("email"))
        return {}

    def send_alert_email(state: DailyState, config: RunnableConfig) -> dict:
        c = state["candidate"]
        route = f"{state['source']} -> {state['destination']}"
        note = f"\n{state['explanation']}\n" if state.get("explanation") else ""
        send_mail(
            f"Flight alert: {route} on {state['date']} S${c['price']} ({c['airline']} {c['depart']})",
            f"{c['airline']}, departs {c['depart']}, S${c['price']}\nRoute: {route}\nTravel date: {state['date']}\n"
            f"{note}"
            f"\nApprove or reject (valid 24 hours):\n{make_link(config['configurable']['thread_id'])}\n"
            f"\nStop watching this trip:\n{make_stop_link(state['watch_id'])}\n",
            to=state.get("email"))
        return {}

    def ask_approval(state: DailyState) -> dict:
        return {"answer": interrupt("approve?").strip().lower()}      # PAUSE

    def route_on_answer(state: DailyState) -> str:
        return "send_booking_link" if state["answer"] == "yes" else "reject"

    def reject(state: DailyState) -> dict:
        c = state["candidate"]
        rejected = {**state.get("rejected", {}), c["id"]: c["price"]}
        db.save_rejected(state["watch_id"], rejected)                  # remembered for tomorrow
        return {"rejected": rejected}

    def send_booking_link(state: DailyState) -> dict:
        c = state["candidate"]
        send_mail(f"Book now: {c['airline']} S${c['price']}",
                  f"You approved {c['airline']} {c['depart']}, S${c['price']}.\n\n"
                  f"Open Google Flights for {state['date']}, then choose the {c['airline']} flight "
                  f"departing {c['depart']}:\n{c['link']}\n", to=state.get("email"))
        return {"booking_link": c["link"], "message": f"Approved: {c['airline']} {c['depart']}, S${c['price']}."}

    def finish_watch(state: DailyState, config: RunnableConfig) -> dict:
        db.finish(state["watch_id"], config["configurable"]["thread_id"])
        return {}

    b = StateGraph(DailyState)
    for name, fn in [("search", search), ("save_history", save_history), ("pick_candidate", pick_candidate),
                     ("explain", explain), ("send_alert_email", send_alert_email), ("ask_approval", ask_approval),
                     ("send_first_status", send_first_status),
                     ("reject", reject), ("send_booking_link", send_booking_link), ("finish_watch", finish_watch)]:
        b.add_node(name, fn)
    b.add_edge(START, "search")
    b.add_edge("search", "save_history")
    b.add_edge("save_history", "pick_candidate")
    b.add_conditional_edges("pick_candidate", route_on_candidate, ["explain", "send_first_status", END])
    b.add_edge("explain", "send_alert_email")
    b.add_edge("send_first_status", END)
    b.add_edge("send_alert_email", "ask_approval")
    b.add_conditional_edges("ask_approval", route_on_answer, ["send_booking_link", "reject"])
    b.add_edge("reject", "pick_candidate")
    b.add_edge("send_booking_link", "finish_watch")
    b.add_edge("finish_watch", END)
    return b.compile(checkpointer=saver)
