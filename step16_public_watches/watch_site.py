"""
STEP 16 - the public site: create a watch, confirm the email, stop a watch
(plus the approve / reject pages from Step 15, which are imported as they are)

Run from the project root:
    uv run uvicorn watch_site:app --app-dir step16_public_watches --port 8000

GET  /                 the "create watch" form
POST /watch            validates, saves a PENDING watch, emails a confirm link
GET  /confirm/{token}  shows a Confirm button        (GET changes nothing: mail scanners pre-open links)
POST /confirm/{token}  pending -> active              (the daily job only searches ACTIVE watches)
GET  /stop/{token}     shows a Stop button
POST /stop/{token}     active/pending -> stopped
GET  /review/{token}   approve / reject (Step 15)
"""
import sys
from datetime import date, timedelta
from html import escape
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Request
from fastapi.responses import HTMLResponse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (HERE, ROOT / "step15_daily_scheduler", ROOT / "step14_price_watch", ROOT / "step12_approve_from_email"):
    sys.path.append(str(folder))
load_dotenv()

import db                                                       # noqa: E402
from daily_app import app, page                                 # noqa: E402  reuse the Step 15 app
from flight_agent_watch import send_gmail                       # noqa: E402
from watch_form import (validate, MAX_OPEN_PER_EMAIL,           # noqa: E402
                        MAX_NEW_PER_DAY, MAX_DAYS_AHEAD)
from watch_links import (make_confirm_link, read_confirm,       # noqa: E402
                         read_stop)

db.ensure_tables()

FIELDS = [("source", "From (airport code)", "text", "SIN"), ("destination", "To (airport code)", "text", "TRZ"),
          ("date", "Travel date", "date", ""), ("min_price", "Lowest price you care about (SGD)", "number", "100"),
          ("max_price", "Highest price you will pay (SGD)", "number", "400"), ("email", "Your email", "email", "")]


def form_page(values: dict, errors: dict, status: int = 200) -> HTMLResponse:
    rows = ""
    for key, label, kind, hint in FIELDS:
        extra = ""
        if kind == "date":
            extra = (f" min='{date.today() + timedelta(days=1)}' "
                     f"max='{date.today() + timedelta(days=MAX_DAYS_AHEAD)}'")
        err = f"<br><small style='color:#b00'>{escape(errors[key])}</small>" if key in errors else ""
        rows += (f"<p><label>{label}<br><input name='{key}' type='{kind}' size='32' placeholder='{hint}'"
                 f" value='{escape(str(values.get(key, '')))}'{extra} required></label>{err}</p>")
    general = f"<p style='color:#b00'>{escape(errors['general'])}</p>" if "general" in errors else ""
    return page(
        "<h2>Flight price watch</h2>"
        "<p>Tell us the trip and your price range. Once a day we check the nonstop one-way fares and email you "
        "when one fits. You approve it, then book on Google Flights yourself. We never book or take payment.</p>"
        f"{general}<form method='post' action='/watch'>{rows}"
        "<input name='website' style='display:none' tabindex='-1' autocomplete='off'>"      # bot trap
        "<button>Start watching</button></form>"
        f"<p><small>Limits: {MAX_OPEN_PER_EMAIL} open watches and {MAX_NEW_PER_DAY} new watches a day per email. "
        "We email you a link to confirm your address first.</small></p>", status)


def notice(title: str, text: str, status: int = 200) -> HTMLResponse:
    return page(f"<h3>{escape(title)}</h3><p>{text}</p>", status)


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
    return notice("Check your email", f"We sent a confirmation link to <b>{escape(email)}</b>. "
                  "Click it within 24 hours to start the watch.")


def describe(w: dict) -> str:
    return (f"{escape(w['source'])} &rarr; {escape(w['destination'])} on {w['travel_date']}, "
            f"S${w['min_price']} to S${w['max_price']}")


@app.get("/confirm/{token}")
def confirm_page(token: str):
    watch_id = read_confirm(token)
    w = db.get_watch(watch_id) if watch_id else None
    if not w:
        return notice("Invalid or expired link", "Create the watch again on the home page.", 400)
    if w["status"] == "active":
        return notice("Already confirmed", f"This watch is active: {describe(w)}.")
    if w["status"] != "pending":
        return notice("This watch is no longer waiting for confirmation", describe(w), 410)
    return page(f"<h3>Start this watch?</h3><p>{describe(w)}</p>"
                f"<form method='post' action='/confirm/{token}'><button>Confirm</button></form>")


@app.post("/confirm/{token}")
def confirm(token: str):
    watch_id = read_confirm(token)
    w = db.get_watch(watch_id) if watch_id else None
    if not w:
        return notice("Invalid or expired link", "Create the watch again on the home page.", 400)
    if db.set_watch_status(watch_id, "active", only_from=("pending",)) or w["status"] == "active":
        return notice("Watch is active", f"{describe(w)}.<br>The first check runs at the next 8:00 AM "
                      "(Singapore time). You only get an email when a fare fits your range.")
    return notice("This watch is no longer waiting for confirmation", describe(w), 410)


@app.get("/stop/{token}")
def stop_page(token: str):
    watch_id = read_stop(token)
    w = db.get_watch(watch_id) if watch_id else None
    if not w:
        return notice("Invalid link", "This stop link is not valid.", 400)
    if w["status"] not in ("active", "pending"):
        return notice("Already stopped", describe(w))
    return page(f"<h3>Stop watching?</h3><p>{describe(w)}</p>"
                f"<form method='post' action='/stop/{token}'><button>Stop watching</button></form>")


@app.post("/stop/{token}")
def stop(token: str):
    watch_id = read_stop(token)
    w = db.get_watch(watch_id) if watch_id else None
    if not w:
        return notice("Invalid link", "This stop link is not valid.", 400)
    db.set_watch_status(watch_id, "stopped", only_from=("active", "pending"))
    return notice("Stopped", f"No more emails for {describe(w)}.")
