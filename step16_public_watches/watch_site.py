"""
STEP 16 - the public site: create a watch, confirm the email, stop a watch
(plus the approve / reject pages from Step 15, which are imported as they are)

Run from the project root:
    uv run uvicorn watch_site:app --app-dir step16_public_watches --port 8000

GET  /                 the "create watch" form
POST /watch            validates, saves a PENDING watch, emails a confirm link
GET  /confirm/{token}  shows a Confirm button        (GET changes nothing: mail scanners pre-open links)
POST /confirm/{token}  pending -> active + FIRST SEARCH NOW (then the daily job takes over)
GET  /stop/{token}     shows a Stop button
POST /stop/{token}     active/pending -> stopped
GET  /review/{token}   approve / reject (Step 15)
"""
import sys
from datetime import date, timedelta
from html import escape
from pathlib import Path

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Request
from fastapi.responses import HTMLResponse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (HERE, ROOT / "step15_daily_scheduler", ROOT / "step14_price_watch", ROOT / "step12_approve_from_email"):
    sys.path.append(str(folder))
load_dotenv()

import db                                                       # noqa: E402
import ui                                                       # noqa: E402  the shared look
from daily_app import app, page, message_page                   # noqa: E402  reuse the Step 15 app
from flight_agent_watch import send_gmail                       # noqa: E402
from run_daily import run_one                                   # noqa: E402  first search right after confirming
from watch_form import (validate, MAX_OPEN_PER_EMAIL,           # noqa: E402
                        MAX_NEW_PER_DAY, MAX_DAYS_AHEAD)
from watch_links import (make_confirm_link, read_confirm,       # noqa: E402
                         read_stop)

db.ensure_tables()

# (name, label, input type, placeholder, hint, width: "" = half a row, "full" = whole row)
FIELDS = [("source", "From", "text", "SIN", "3-letter airport code", ""),
          ("destination", "To", "text", "TRZ", "3-letter airport code", ""),
          ("date", "Travel date", "date", "", "", "full"),
          ("min_price", "Lowest price (SGD)", "number", "100", "", ""),
          ("max_price", "Highest price (SGD)", "number", "400", "", ""),
          ("email", "Your email", "email", "you@example.com", "We send a link to confirm it first.", "full")]


def form_page(values: dict, errors: dict, status: int = 200) -> HTMLResponse:
    fields = ""
    for key, label, kind, placeholder, hint, width in FIELDS:
        extra = ""
        if kind == "date":
            extra = (f" min='{date.today() + timedelta(days=1)}' "
                     f"max='{date.today() + timedelta(days=MAX_DAYS_AHEAD)}'")
        if key in errors:
            note = f"<span class='err'>{escape(errors[key])}</span>"
        else:
            note = f"<span class='hint'>{hint}</span>" if hint else ""
        fields += (f"<label class='{width}'>{label}<input name='{key}' type='{kind}' placeholder='{placeholder}'"
                   f" value='{escape(str(values.get(key, '')))}'{extra} required>{note}</label>")
    general = f"<div class='alert'>{escape(errors['general'])}</div>" if "general" in errors else ""
    return page(
        "<h2>Start watching a trip</h2>"
        "<p class='sub'>Nonstop, one-way fares. You approve a fare, then book on Google Flights yourself. "
        "We never book or take payment.</p>"
        f"{general}<form method='post' action='/watch'><div class='grid'>{fields}</div>"
        "<input name='website' style='display:none' tabindex='-1' autocomplete='off'>"      # bot trap
        "<button class='btn'>Start watching &#9992;</button></form>"
        f"<p class='fine'>Limits: {MAX_OPEN_PER_EMAIL} open watches and {MAX_NEW_PER_DAY} new watches a day per email.</p>",
        status)


def notice(title: str, text: str, status: int = 200, kind: str | None = None, button=None) -> HTMLResponse:
    """A message card. Default colour: orange for errors (status 400+), blue otherwise."""
    return message_page(kind or ("warn" if status >= 400 else "info"), escape(title), text, button, status)


def action_card(kind: str, title: str, text: str, action: str, label: str) -> HTMLResponse:
    """A message card with ONE button that POSTs (confirm / stop). GET pages never change anything."""
    return HTMLResponse(ui.layout(ui.card(
        f"<div class='icon {kind}'>{ui.ICONS[kind]}</div><h3>{escape(title)}</h3><p class='sub'>{text}</p>"
        f"<form method='post' action='{action}'><button class='btn'>{label}</button></form>", "msg")))


def active_card(w: dict) -> HTMLResponse:
    """Shown after Confirm: what is happening now, and what happens next."""
    return HTMLResponse(ui.layout(ui.card(
        f"<div class='icon good'>{ui.ICONS['good']}</div><h3>Your watch is active</h3><p class='sub'>{describe(w)}</p>"
        "<ol class='steps'><li class='done'><b>Email confirmed</b></li>"
        "<li class='now'><b>Searching fares now</b><span>Your first email arrives in about a minute</span></li>"
        "<li><b>Then once a day</b><span>8:00 AM Singapore time, only when a fare fits</span></li></ol>", "msg")))


@app.get("/")
def home():
    return form_page({}, {})


@app.post("/watch")
async def create_watch(request: Request):
    form = dict(await request.form())
    if form.get("website"):                                   # a bot filled the hidden field: pretend it worked
        return notice("Check your email", "We sent a confirmation link.")
    clean, errors = validate(form)
    if errors:
        return form_page(clean, errors, 422)

    email = clean["email"]
    if db.count_open(email) >= MAX_OPEN_PER_EMAIL:
        return form_page(clean, {"general": f"You already have {MAX_OPEN_PER_EMAIL} open watches. Stop one first."}, 429)
    if db.count_created_last_day(email) >= MAX_NEW_PER_DAY:
        return form_page(clean, {"general": "Too many new watches today. Try again tomorrow."}, 429)

    trip = date.fromisoformat(clean["date"])
    existing = db.find_open_duplicate(email, clean["source"], clean["destination"], trip)
    if existing:
        watch_id = existing[0]                                # same trip again: just resend the confirmation
        if existing[1] == "active":
            return notice("Already watching", "You already have this trip active. Nothing to do.")
        created_now = False
    else:
        watch_id = db.add_watch(clean["source"], clean["destination"], trip,
                                clean["min_price"], clean["max_price"], email=email, status="pending")
        created_now = True

    try:
        send_gmail(
            f"Confirm your flight watch: {clean['source']} to {clean['destination']} on {trip}",
            f"Someone (hopefully you) asked us to watch flights {clean['source']} -> {clean['destination']} "
            f"on {trip}, S${clean['min_price']} to S${clean['max_price']}.\n\n"
            f"Confirm within 24 hours to start watching:\n{make_confirm_link(watch_id)}\n\n"
            "If this was not you, ignore this email. Nothing will happen.\n", to=email)
    except Exception:
        if created_now:
            db.delete_watch(watch_id)                         # do not keep a watch nobody was told about
        return form_page(clean, {"general": "We could not send the confirmation email. Check the address and try again."}, 502)
    return notice("Check your email", f"We sent a confirmation link to <b>{escape(email)}</b>.<br>"
                  "Click it within 24 hours to start the watch.<br><small>Can't find it? Look in your spam folder.</small>")


def describe(w: dict) -> str:
    return (f"{escape(w['source'])} &rarr; {escape(w['destination'])} &middot; {w['travel_date']} &middot; "
            f"S${w['min_price']} to S${w['max_price']}")


@app.get("/confirm/{token}")
def confirm_page(token: str):
    watch_id = read_confirm(token)
    w = db.get_watch(watch_id) if watch_id else None
    if not w:
        return notice("Invalid or expired link", "Create the watch again on the home page.", 400)
    if w["status"] == "active":
        return notice("Already confirmed", f"This watch is active:<br>{describe(w)}", kind="good")
    if w["status"] != "pending":
        return notice("This watch is no longer waiting for confirmation", describe(w), 410)
    return action_card("info", "Start this watch?", describe(w), f"/confirm/{token}", "Confirm")


@app.post("/confirm/{token}")
def confirm(token: str, background: BackgroundTasks):
    watch_id = read_confirm(token)
    w = db.get_watch(watch_id) if watch_id else None
    if not w:
        return notice("Invalid or expired link", "Create the watch again on the home page.", 400)
    if db.set_watch_status(watch_id, "active", only_from=("pending",)):
        background.add_task(run_one, watch_id)          # first search NOW, after the page is sent
        return active_card(w)
    if w["status"] == "active":                         # second click: already active, no new search
        return notice("Already active", f"{describe(w)}<br>Nothing more to do.", kind="good")
    return notice("This watch is no longer waiting for confirmation", describe(w), 410)


@app.get("/stop/{token}")
def stop_page(token: str):
    watch_id = read_stop(token)
    w = db.get_watch(watch_id) if watch_id else None
    if not w:
        return notice("Invalid link", "This stop link is not valid.", 400)
    if w["status"] not in ("active", "pending"):
        return notice("Already stopped", describe(w), kind="off", button=("Watch another trip", "/"))
    return action_card("warn", "Stop watching?", describe(w), f"/stop/{token}", "Stop watching")


@app.post("/stop/{token}")
def stop(token: str):
    watch_id = read_stop(token)
    w = db.get_watch(watch_id) if watch_id else None
    if not w:
        return notice("Invalid link", "This stop link is not valid.", 400)
    db.set_watch_status(watch_id, "stopped", only_from=("active", "pending"))
    return notice("Watch stopped", f"No more emails for<br>{describe(w)}", kind="off", button=("Watch another trip", "/"))
