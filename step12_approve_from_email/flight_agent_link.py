"""
STEP 12, PART 2 - the graph, now with a link in the email

Same as Step 11, but:
  1. send_alert_email puts a signed REVIEW link in the email (it needs the thread_id,
     so the node asks for `config`)
  2. thread_id is no longer typed in the code: each run gets a new random one

Start a run (PostgreSQL must be running; emails go through Gmail only):
    uv run python step12_approve_from_email/flight_agent_link.py
Then open the link in the Gmail message, served by approval_app.py.
"""
import os
import smtplib
import sys
import uuid
from datetime import date, timedelta
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import StateGraph, START, END
from langchain_core.runnables import RunnableConfig

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE))
sys.path.append(str(HERE.parent / "step11_email_alert"))
load_dotenv()

from flight_agent_email import (   # noqa: E402  reuse the Step 11 pieces
    FlightState, fake_search, check_price, route_on_price,
    ask_approval, route_on_answer, give_link, cancel,
)
from links import make_link        # noqa: E402


def send_alert_email(state: FlightState, config: RunnableConfig) -> dict:
    thread_id = config["configurable"]["thread_id"]       # <-- where the id comes from
    best = state["best"]
    route = f"{state['source']} -> {state['destination']}"

    email = EmailMessage()
    address = os.environ["GMAIL_ADDRESS"]
    email["From"] = email["To"] = address      # only ever to yourself
    email["Subject"] = f"Flight alert: {route} S${best['price']}"
    email.set_content(
        f"{best['airline']}, direct, S${best['price']}\n"
        f"Route: {route}\n"
        f"Date : {state['date']}\n\n"
        f"Review and approve or reject (valid 24 hours):\n{make_link(thread_id)}\n"
    )
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
            server.login(address, os.environ["GMAIL_APP_PASSWORD"])
            server.send_message(email)
    except smtplib.SMTPAuthenticationError:
        print("Email NOT sent: Gmail login failed. Check the App Password.")
    else:
        print("Email sent. Check Gmail.")
    return {}


def build_graph(saver):
    b = StateGraph(FlightState)
    b.add_node("search", fake_search)
    b.add_node("check_price", check_price)
    b.add_node("send_alert_email", send_alert_email)
    b.add_node("ask_approval", ask_approval)
    b.add_node("give_link", give_link)
    b.add_node("cancel", cancel)
    b.add_edge(START, "search")
    b.add_edge("search", "check_price")
    b.add_conditional_edges("check_price", route_on_price, ["send_alert_email", END])
    b.add_edge("send_alert_email", "ask_approval")
    b.add_conditional_edges("ask_approval", route_on_answer, ["give_link", "cancel"])
    b.add_edge("give_link", END)
    b.add_edge("cancel", END)
    return b.compile(checkpointer=saver)


if __name__ == "__main__":
    thread_id = f"watch-{uuid.uuid4().hex[:8]}"           # new id every run
    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        saver.setup()
        out = build_graph(saver).invoke({
            "source": "SIN", "destination": "TRZ",
            "date": str(date.today() + timedelta(days=30)),
            "min_price": 200, "max_price": 350,
        }, {"configurable": {"thread_id": thread_id}})
    print(f"thread_id = {thread_id}")
    print("Paused. Open the link in the email." if "__interrupt__" in out else out["message"])
