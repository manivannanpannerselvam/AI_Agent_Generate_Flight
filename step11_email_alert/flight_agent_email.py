"""
STEP 11, PART 3 - email, then pause for approval

Start Mailpit first (other terminal):  mailpit
Run from the project root:
    uv run python step11_email_alert/flight_agent_email.py          # fake flights, free
    uv run python step11_email_alert/flight_agent_email.py --real   # uses 1 SerpApi search
    uv run python step11_email_alert/flight_agent_email.py --gmail  # real email to yourself

    START -> search -> check_price --(in range?)--yes--> send_alert_email -> ask_approval (PAUSE) --yes--> give_link -> END
                                                  |                                           --else-> cancel    -> END
                                                  no --> END (no email)
"""
import os
import smtplib
import sys
from datetime import date, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import TypedDict

from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, interrupt

# reuse the real search from Step 09
sys.path.append(str(Path(__file__).resolve().parent.parent / "step09_real_data"))
from flight_search_real import search_flights   # noqa: E402


load_dotenv()
USE_GMAIL = "--gmail" in sys.argv


def deliver(email: EmailMessage) -> None:
    """Mailpit by default (fake inbox). With --gmail, a real email."""
    if USE_GMAIL:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
            server.login(os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"])
            server.send_message(email)
    else:
        with smtplib.SMTP("localhost", 1025, timeout=10) as server:
            server.send_message(email)


class FlightState(TypedDict, total=False):
    source: str
    destination: str
    date: str
    min_price: int
    max_price: int
    flights: list[dict]
    link: str
    best: dict
    answer: str
    message: str


def fake_search(state: FlightState) -> dict:
    return {"flights": [{"airline": "Air India Express", "price": 334},
                        {"airline": "Scoot", "price": 336}],
            "link": "https://example.com/book"}


def check_price(state: FlightState) -> dict:
    priced = [f for f in state["flights"] if f["price"] is not None]
    return {"best": min(priced, key=lambda f: f["price"]) if priced else {},
            "message": "No email: no price in your range."}


def route_on_price(state: FlightState) -> str:
    best = state["best"]
    if best and state["min_price"] <= best["price"] <= state["max_price"]:
        return "send_alert_email"
    return END


def send_alert_email(state: FlightState) -> dict:          # THE NEW NODE
    best = state["best"]
    route = f"{state['source']} -> {state['destination']}"

    email = EmailMessage()
    address = os.environ["GMAIL_ADDRESS"] if USE_GMAIL else "me@flight.local"
    email["From"] = address
    email["To"] = address                      # only ever to yourself for now
    email["Subject"] = f"Flight alert: {route} S${best['price']}"
    email.set_content(
        f"{best['airline']}, direct, S${best['price']}\n"
        f"Route: {route}\n"
        f"Date : {state['date']}\n"
        f"Check and book: {state['link']}\n"
    )
    try:
        deliver(email)
    except ConnectionRefusedError:
        print("Email NOT sent: Mailpit is not running. Start it with: mailpit")
    except smtplib.SMTPAuthenticationError:
        print("Email NOT sent: Gmail login failed. Check the App Password.")
    else:
        print("Email sent. Check Gmail." if USE_GMAIL else "Email sent. Open http://localhost:8025")
    return {}


def ask_approval(state: FlightState) -> dict:
    # the email is in the node BEFORE this one, so resuming does not send it again
    answer = interrupt("Approve this flight? (yes/no): ")   # PAUSE
    return {"answer": answer.strip().lower()}


def route_on_answer(state: FlightState) -> str:
    return "give_link" if state["answer"] == "yes" else "cancel"


def give_link(state: FlightState) -> dict:
    return {"message": f"Approved. Book here: {state['link']}"}


def cancel(state: FlightState) -> dict:
    return {"message": "Not approved. Nothing was booked."}


search = search_flights if "--real" in sys.argv else fake_search

builder = StateGraph(FlightState)
builder.add_node("search", search)
builder.add_node("check_price", check_price)
builder.add_node("send_alert_email", send_alert_email)
builder.add_edge(START, "search")
builder.add_edge("search", "check_price")
builder.add_conditional_edges("check_price", route_on_price, ["send_alert_email", END])
builder.add_node("ask_approval", ask_approval)
builder.add_node("give_link", give_link)
builder.add_node("cancel", cancel)
builder.add_edge("send_alert_email", "ask_approval")
builder.add_conditional_edges("ask_approval", route_on_answer, ["give_link", "cancel"])
builder.add_edge("give_link", END)
builder.add_edge("cancel", END)
graph = builder.compile(checkpointer=InMemorySaver())


if __name__ == "__main__":
    config = {"configurable": {"thread_id": "friend-1"}}
    out = graph.invoke({
        "source": "SIN", "destination": "TRZ",
        "date": str(date.today() + timedelta(days=30)),
        "min_price": 200, "max_price": 350,
    }, config)

    if "__interrupt__" in out:                              # paused after the email
        reply = input(out["__interrupt__"][0].value)
        out = graph.invoke(Command(resume=reply), config)   # continue

    print(out["message"])
