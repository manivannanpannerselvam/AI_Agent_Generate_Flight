"""
STEP 14 - price watch: offer the best flight, and on Reject offer the next one

    START -> search -> pick_candidate --(none left)--> END  ("try again at the next scheduled run")
                           |   ^
                           v   |
                    send_alert_email -> ask_approval (PAUSE)
                           --yes--> send_booking_link -> END    (you book on the airline's site)
                           --no---> reject  --------------------^ (remember it, pick the next one)

* One search per run. Rejecting does NOT search again; it picks from the same results.
* Rejected options are kept in state["rejected"], saved with the checkpoint in PostgreSQL.
* Search and email are parameters of build_graph, so tests (and real SerpApi later) plug in.

Start a run (sends a Gmail):
    uv run python step14_price_watch/flight_agent_watch.py
"""
import os
import smtplib
import sys
import uuid
from datetime import date, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import TypedDict

from dotenv import load_dotenv
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "step12_approve_from_email"))
load_dotenv()
from links import make_link   # noqa: E402  signed link (Step 12)


class WatchState(TypedDict, total=False):
    source: str
    destination: str
    date: str
    min_price: int
    max_price: int
    options: list[dict]
    rejected: list[str]       # ids of options the user said no to
    candidate: dict           # the option currently offered
    answer: str
    message: str
    booking_link: str


def fake_search(state: WatchState) -> dict:
    """Several airlines and times. Replace with real SerpApi search later."""
    rows = [("Air India Express", "06:30", 334), ("Scoot", "09:15", 336),
            ("Singapore Airlines", "13:00", 410), ("IndiGo", "18:40", 298),
            ("Scoot", "22:10", 345), ("Air India", "07:50", 352)]
    return {"options": [
        {"id": f"{a}-{t}", "airline": a, "depart": t, "price": p,
         "link": f"https://example.com/book?airline={a.replace(' ', '+')}&time={t}"}
        for a, t, p in rows]}


def send_gmail(subject: str, body: str, to: str | None = None) -> None:
    """Sent from your Gmail. `to` defaults to yourself (Steps 11-15 only ever emailed you)."""
    address = os.environ["GMAIL_ADDRESS"]
    msg = EmailMessage()
    msg["From"] = address
    msg["To"] = to or address
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
            server.login(address, os.environ["GMAIL_APP_PASSWORD"])
            server.send_message(msg)
        print("Email sent. Check Gmail.")
    except smtplib.SMTPAuthenticationError:
        print("Email NOT sent: Gmail login failed. Check the App Password.")


def build_graph(saver, search=fake_search, send_mail=send_gmail):
    def pick_candidate(state: WatchState) -> dict:
        rejected = state.get("rejected", [])
        ok = [o for o in state["options"]
              if state["min_price"] <= o["price"] <= state["max_price"] and o["id"] not in rejected]
        if not ok:
            why = ("You rejected every option in your price range." if rejected
                   else "No option in your price range. Will try again at the next run.")
            return {"candidate": {}, "message": why}
        return {"candidate": min(ok, key=lambda o: o["price"])}

    def route_on_candidate(state: WatchState) -> str:
        return "send_alert_email" if state["candidate"] else END

    def send_alert_email(state: WatchState, config: RunnableConfig) -> dict:
        c = state["candidate"]
        route = f"{state['source']} -> {state['destination']}"
        n = len(state.get("rejected", []))
        send_mail(
            f"Flight alert: {route} S${c['price']} ({c['airline']} {c['depart']})",
            f"{c['airline']}, departs {c['depart']}, S${c['price']}\n"
            f"Route: {route}\nDate : {state['date']}\n"
            + (f"(Option {n + 1}: you rejected {n} earlier.)\n" if n else "")
            + f"\nApprove or reject (valid 24 hours):\n{make_link(config['configurable']['thread_id'])}\n")
        return {}

    def ask_approval(state: WatchState) -> dict:
        answer = interrupt("approve?")                # PAUSE: the web page answers
        return {"answer": answer.strip().lower()}

    def route_on_answer(state: WatchState) -> str:
        return "send_booking_link" if state["answer"] == "yes" else "reject"

    def reject(state: WatchState) -> dict:
        return {"rejected": state.get("rejected", []) + [state["candidate"]["id"]]}

    def send_booking_link(state: WatchState) -> dict:
        c = state["candidate"]
        send_mail(f"Book now: {c['airline']} S${c['price']}",
                  f"You approved {c['airline']} {c['depart']}, S${c['price']}.\nBook it here:\n{c['link']}\n")
        return {"booking_link": c["link"], "message": f"Approved: {c['airline']} {c['depart']}, S${c['price']}."}

    b = StateGraph(WatchState)
    b.add_node("search", search)
    b.add_node("pick_candidate", pick_candidate)
    b.add_node("send_alert_email", send_alert_email)
    b.add_node("ask_approval", ask_approval)
    b.add_node("reject", reject)
    b.add_node("send_booking_link", send_booking_link)
    b.add_edge(START, "search")
    b.add_edge("search", "pick_candidate")
    b.add_conditional_edges("pick_candidate", route_on_candidate, ["send_alert_email", END])
    b.add_edge("send_alert_email", "ask_approval")
    b.add_conditional_edges("ask_approval", route_on_answer, ["send_booking_link", "reject"])
    b.add_edge("reject", "pick_candidate")            # the loop
    b.add_edge("send_booking_link", END)
    return b.compile(checkpointer=saver)


def new_watch() -> dict:
    return {"source": "SIN", "destination": "TRZ", "date": str(date.today() + timedelta(days=30)),
            "min_price": 200, "max_price": 350, "rejected": []}


if __name__ == "__main__":
    thread_id = f"watch-{uuid.uuid4().hex[:8]}"
    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        saver.setup()
        out = build_graph(saver).invoke(new_watch(), {"configurable": {"thread_id": thread_id}})
    print(f"thread_id = {thread_id}")
    print("Paused. Open the link in the Gmail message." if "__interrupt__" in out else out["message"])
