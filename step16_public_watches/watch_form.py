"""
STEP 16 - validate the "create watch" form and the limits that protect your Gmail and SerpApi quota
"""
import re
from datetime import date, timedelta

MAX_OPEN_PER_EMAIL = 3        # pending + active watches per email address
MAX_NEW_PER_DAY = 5           # new watches per email address in 24 hours
MAX_DAYS_AHEAD = 330          # Google Flights only knows about 11 months ahead


def validate(form: dict) -> tuple[dict, dict]:
    f = {k: (form.get(k) or "").strip() for k in ("source", "destination", "date", "min_price", "max_price", "email")}
    errors: dict[str, str] = {}

    for key in ("source", "destination"):
        f[key] = f[key].upper()
        if not re.fullmatch(r"[A-Z]{3}", f[key]):
            errors[key] = "3-letter airport code, for example SIN."
    if "source" not in errors and f["source"] == f["destination"]:
        errors["destination"] = "Must differ from the origin."

    try:
        when = date.fromisoformat(f["date"])
        if not (date.today() < when <= date.today() + timedelta(days=MAX_DAYS_AHEAD)):
            errors["date"] = f"Pick a date between tomorrow and {MAX_DAYS_AHEAD} days ahead."
    except ValueError:
        errors["date"] = "Pick a date."

    prices = {}
    for key in ("min_price", "max_price"):
        if re.fullmatch(r"\d{1,6}", f[key]):
            prices[key] = int(f[key])
        else:
            errors[key] = "Whole number, in SGD."
    if len(prices) == 2 and prices["min_price"] > prices["max_price"]:
        errors["max_price"] = "Must not be below the minimum."

    f["email"] = f["email"].lower()
    if len(f["email"]) > 254 or not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", f["email"]):
        errors["email"] = "Enter a valid email address."

    return {**f, **prices}, errors
