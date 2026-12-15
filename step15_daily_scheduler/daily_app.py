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
import ui                                       # noqa: E402  the shared look (Step 16 design)
from flight_agent_daily import build_graph      # noqa: E402
from links import read_token                    # noqa: E402

app = FastAPI()


def page(body: str, status: int = 200) -> HTMLResponse:
    """Any content, shown in a white card on the sky background."""
    return HTMLResponse(ui.layout(ui.card(body)), status)


def message_page(kind: str, title: str, text_html: str = "", button=None, status: int = 200) -> HTMLResponse:
    """A centered message card. kind: good (green) | info (blue) | warn (orange) | off (grey)."""
    return HTMLResponse(ui.layout(ui.message(kind, title, text_html, button)), status)


def is_waiting(graph, config) -> bool:
    return "ask_approval" in graph.get_state(config).next


def check_link(token: str):
    """Return (thread_id, error_page). error_page is None when the link is fine."""
    thread_id = read_token(token)
    if not thread_id:
        return None, message_page("warn", "Invalid or expired link", "Use the link in your newest email.", status=400)
    if db.run_status(thread_id) == "superseded":
        return None, message_page("warn", "This alert is out of date",
                                  "A newer daily search replaced it.<br>Use the link in your newest email.", status=410)
    return thread_id, None


def result_page(v: dict, token: str, rejected_now: bool = False) -> HTMLResponse:
    if v.get("booking_link"):
        return message_page("good", "Approved",
                            f"{escape(v['message'])}<br>Open Google Flights and choose this flight to book it."
                            "<br><small>We also emailed you this link. This trip is no longer being watched.</small>",
                            button=("Open Google Flights &#8599;", escape(v["booking_link"])))
    if rejected_now:
        c = v["candidate"]
        return message_page("info", "Rejected",
                            "The next option was emailed to you:<br>"
                            f"<b>{escape(c['airline'])}</b> at {escape(c['depart'])}, S${c['price']}",
                            button=("See it now", f"/review/{token}"))
    return message_page("info", escape(v.get("message", "Nothing is waiting.")))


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
        "<h3>Approve this flight?</h3><p class='sub'><span class='badge'>In your price range</span></p>"
        "<div class='ticket'><div class='main'>"
        f"<div class='small'>{escape(c['airline'])} &middot; nonstop</div>"
        f"<div class='big'>{escape(v['source'])} &rarr; {escape(v['destination'])}</div>"
        f"<div class='small'>Departs {escape(c['depart'])} &middot; {escape(v['date'])}</div></div>"
        f"<div class='stub'><div class='small'>Price</div><div class='price'>S${c['price']}</div></div></div>"
        f"<form method='post' action='/review/{token}/answer'><div class='btnrow'>"
        "<button class='btn ok' name='answer' value='yes'>Approve</button>"
        "<button class='btn no' name='answer' value='no'>Reject</button></div></form>"
        "<p class='fine'>Reject shows you the next cheapest option by email."
        + (f" You have rejected {len(v['rejected'])} option(s) so far." if v.get("rejected") else "")
        + "</p>")


@app.post("/review/{token}/answer")
def answer(token: str, answer: str = Form(...)):
    thread_id, error = check_link(token)
    if error:
        return error
    if answer not in ("yes", "no"):
        return message_page("warn", "Invalid answer", "Please use the Approve or Reject button.", status=400)
    config = {"configurable": {"thread_id": thread_id}}
    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        graph = build_graph(saver)
        if not is_waiting(graph, config):
            return message_page("off", "Already answered", "This alert was already answered, or nothing is waiting.", status=410)
        graph.invoke(Command(resume=answer), config)
        v, still_waiting = graph.get_state(config).values, is_waiting(graph, config)
    if answer == "yes":
        return result_page(v, token)
    return result_page(v, token, rejected_now=still_waiting)
