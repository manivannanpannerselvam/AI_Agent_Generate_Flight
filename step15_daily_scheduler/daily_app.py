"""
STEP 15 - the approve / reject page (Step 14's page + "is this link still current?")

Run from the project root:
    uv run uvicorn daily_app:app --app-dir step15_daily_scheduler --port 8000

A link belongs to one daily run. When tomorrow's run starts, today's run is marked
"superseded" and its link shows "out of date" instead of the buttons.
"""
import os
import sys
from html import escape
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE))
sys.path.append(str(HERE.parent / "step12_approve_from_email"))
load_dotenv()

import db                                       # noqa: E402
from flight_agent_daily import build_graph      # noqa: E402
from links import read_token                    # noqa: E402

app = FastAPI()


def page(body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse("<body style='font-family:sans-serif;max-width:520px;margin:40px auto'>"
                        f"{body}</body>", status)


def is_waiting(graph, config) -> bool:
    return "ask_approval" in graph.get_state(config).next


def check_link(token: str):
    """Return (thread_id, error_page). error_page is None when the link is fine."""
    thread_id = read_token(token)
    if not thread_id:
        return None, page("<h3>Invalid or expired link.</h3>", 400)
    if db.run_status(thread_id) == "superseded":
        return None, page("<h3>This alert is out of date.</h3>"
                          "<p>A newer daily search replaced it. Use the link in the newest email.</p>", 410)
    return thread_id, None


def result_page(v: dict, token: str, rejected_now: bool = False) -> HTMLResponse:
    if v.get("booking_link"):
        return page(f"<h3>{escape(v['message'])}</h3><p>Open Google Flights, then choose the flight shown above:<br>"
                    f"<a href='{escape(v['booking_link'])}'>Open Google Flights</a></p>"
                    "<p><small>The same link was emailed to you. This trip is no longer being watched.</small></p>")
    if rejected_now:
        c = v["candidate"]
        return page("<h3>Rejected.</h3><p>The next option was emailed to you: "
                    f"{escape(c['airline'])} {escape(c['depart'])}, S${c['price']}.</p>"
                    f"<p><a href='/review/{token}'>See it now</a></p>")
    return page(f"<h3>{escape(v.get('message', 'Nothing is waiting.'))}</h3>")


@app.get("/review/{token}")
def review(token: str):
    thread_id, error = check_link(token)
    if error:
        return error
    config = {"configurable": {"thread_id": thread_id}}
    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        graph = build_graph(saver)
        v, waiting = graph.get_state(config).values, is_waiting(graph, config)
    if not waiting:
        return result_page(v, token)
    c = v["candidate"]
    return page(
        f"<h3>Approve this flight?</h3><p>{escape(c['airline'])}, departs {escape(c['depart'])}, S${c['price']}<br>"
        f"{escape(v['source'])} &rarr; {escape(v['destination'])}, travel date {escape(v['date'])}</p>"
        + (f"<p><small>You rejected {len(v['rejected'])} option(s) so far.</small></p>" if v.get("rejected") else "")
        + f"<form method='post' action='/review/{token}/answer'>"
        "<button name='answer' value='yes'>Approve</button> "
        "<button name='answer' value='no'>Reject</button></form>")


@app.post("/review/{token}/answer")
def answer(token: str, answer: str = Form(...)):
    thread_id, error = check_link(token)
    if error:
        return error
    if answer not in ("yes", "no"):
        return page("<h3>Invalid answer.</h3>", 400)
    config = {"configurable": {"thread_id": thread_id}}
    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        graph = build_graph(saver)
        if not is_waiting(graph, config):
            return page("<h3>Already answered, or nothing is waiting.</h3>", 410)
        graph.invoke(Command(resume=answer), config)
        v, still_waiting = graph.get_state(config).values, is_waiting(graph, config)
    if answer == "yes":
        return result_page(v, token)
    return result_page(v, token, rejected_now=still_waiting)
