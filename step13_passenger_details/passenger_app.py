"""
STEP 13 - the web pages (one link, three stages)

Run from the project root (FAKE_RECHECK_PRICE is optional):
    uv run uvicorn passenger_app:app --app-dir step13_passenger_details --port 8000

GET /review/{token} looks at which node is waiting and shows the matching page:
    ask_approval      -> Approve / Reject
    collect_passenger -> passenger form
    final_confirm     -> summary + Confirm / Cancel
    anything else     -> "finished"
Every POST first checks that the right node is waiting, so each page works only once.
"""
import os
import sys
from html import escape
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE))
sys.path.append(str(HERE.parent / "step12_approve_from_email"))
load_dotenv()

from flight_agent_passenger import build_graph   # noqa: E402
from links import read_token                     # noqa: E402
from passenger import FIELDS, validate, mask     # noqa: E402

app = FastAPI()

LABELS = {"first_name": "First name (as in passport)", "last_name": "Last name (as in passport)",
          "dob": "Date of birth (YYYY-MM-DD)", "gender": "Gender (M / F / X)",
          "passport_number": "Passport number", "passport_expiry": "Passport expiry (YYYY-MM-DD)",
          "nationality": "Nationality (2-letter code, e.g. IN)", "email": "Email", "phone": "Phone"}


def page(body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse("<body style='font-family:sans-serif;max-width:520px;margin:40px auto'>"
                        f"{body}</body>", status)


def bad_link() -> HTMLResponse:
    return page("<h3>Invalid or expired link.</h3>", 400)


def open_graph(thread_id: str):
    """Context manager pair: (saver_context, config). Keeps the code below short."""
    return PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]), \
        {"configurable": {"thread_id": thread_id}}


def waiting_at(graph, config) -> str | None:
    state = graph.get_state(config)
    return state.next[0] if state.next else None


@app.get("/review/{token}")
def review(token: str):
    thread_id = read_token(token)
    if not thread_id:
        return bad_link()
    ctx, config = open_graph(thread_id)
    with ctx as saver:
        graph = build_graph(saver)
        state, node = graph.get_state(config), waiting_at(graph, config)
    v = state.values
    if node == "ask_approval":
        return page(
            f"<h3>Approve this flight?</h3><p>{escape(v['best']['airline'])}, S${v['best']['price']}<br>"
            f"{escape(v['source'])} &rarr; {escape(v['destination'])} on {escape(v['date'])}</p>"
            f"<form method='post' action='/review/{token}/approve'>"
            "<button name='answer' value='yes'>Approve</button> "
            "<button name='answer' value='no'>Reject</button></form>")
    if node == "collect_passenger":
        return form_page(token, {}, {})
    if node == "final_confirm":
        return summary_page(token, v)
    return page(f"<h3>{escape(v.get('message', 'Nothing is waiting.'))}</h3>", 410 if not v.get("message") else 200)


def form_page(token: str, values: dict, errors: dict, status: int = 200) -> HTMLResponse:
    rows = ""
    for key in FIELDS:
        err = f"<br><small style='color:#b00'>{escape(errors[key])}</small>" if key in errors else ""
        rows += (f"<p><label>{LABELS[key]}<br><input name='{key}' size='36' "
                 f"value='{escape(values.get(key, ''))}'></label>{err}</p>")
    return page(f"<h3>Passenger details</h3><form method='post' action='/review/{token}/passenger'>{rows}"
                "<button>Continue</button></form>", status)


def summary_page(token: str, v: dict) -> HTMLResponse:
    p, old, new = v["passenger"], v["best"]["price"], v["new_price"]
    if new == old:
        price = f"S${new}"
    else:
        word = "went UP" if new > old else "went down"
        price = f"S${new} <b>(price {word} from S${old})</b>"
    return page(
        "<h3>Final summary</h3>"
        f"<p>{escape(v['best']['airline'])}, direct<br>{escape(v['source'])} &rarr; {escape(v['destination'])}"
        f" on {escape(v['date'])}</p>"
        f"<p>Passenger: {escape(p['first_name'])} {escape(p['last_name'])}<br>"
        f"Passport: {escape(mask(p['passport_number']))}<br>Email: {escape(p['email'])}</p>"
        f"<p><b>Total: {price}</b></p>"
        "<p><small>Refund rules: placeholder text for now (real rules come with Duffel).</small></p>"
        f"<form method='post' action='/review/{token}/confirm'>"
        "<button name='answer' value='yes'>Confirm</button> "
        "<button name='answer' value='no'>Cancel</button></form>")


def resume(token: str, expected_node: str, value) -> HTMLResponse:
    """Resume the graph only if it is waiting at expected_node, then show the next page."""
    thread_id = read_token(token)
    if not thread_id:
        return bad_link()
    ctx, config = open_graph(thread_id)
    with ctx as saver:
        graph = build_graph(saver)
        if waiting_at(graph, config) != expected_node:
            return page("<h3>Already answered, or not ready for this step.</h3>", 410)
        graph.invoke(Command(resume=value), config)
    return RedirectResponse(f"/review/{token}", status_code=303)   # GET shows the next stage


@app.post("/review/{token}/approve")
def approve(token: str, answer: str = Form(...)):
    if answer not in ("yes", "no"):
        return bad_link()
    return resume(token, "ask_approval", answer)


@app.post("/review/{token}/passenger")
async def passenger(token: str, request: Request):
    thread_id = read_token(token)
    if not thread_id:
        return bad_link()
    form = dict(await request.form())
    ctx, config = open_graph(thread_id)
    with ctx as saver:
        graph = build_graph(saver)
        if waiting_at(graph, config) != "collect_passenger":
            return page("<h3>Already answered, or not ready for this step.</h3>", 410)
        travel_date = graph.get_state(config).values["date"]
    clean, errors = validate(form, travel_date)
    if errors:
        return form_page(token, clean, errors, 422)      # show the form again with messages
    return resume(token, "collect_passenger", clean)


@app.post("/review/{token}/confirm")
def confirm(token: str, answer: str = Form(...)):
    if answer not in ("yes", "no"):
        return bad_link()
    return resume(token, "final_confirm", answer)
