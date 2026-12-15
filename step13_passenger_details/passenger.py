"""
STEP 13 - validate the passenger form

validate() returns (clean_data, errors). If errors is not empty, the page is shown
again with the messages. Names are upper-cased because tickets must match the passport.
"""
import re
from datetime import date

FIELDS = ["first_name", "last_name", "dob", "gender", "passport_number",
          "passport_expiry", "nationality", "email", "phone"]


def _date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def validate(form: dict, travel_date: str) -> tuple[dict, dict]:
    f = {k: (form.get(k) or "").strip() for k in FIELDS}
    errors: dict[str, str] = {}

    for key in ("first_name", "last_name"):
        if not re.fullmatch(r"[A-Za-z][A-Za-z '\-]{0,39}", f[key]):
            errors[key] = "Letters only, exactly as in the passport."
        f[key] = f[key].upper()

    dob = _date(f["dob"])
    if not dob or not (date(1900, 1, 1) < dob < date.today()):
        errors["dob"] = "Use YYYY-MM-DD, a date in the past."

    if f["gender"] not in ("M", "F", "X"):
        errors["gender"] = "Choose M, F or X."

    f["passport_number"] = f["passport_number"].upper()
    if not re.fullmatch(r"[A-Z0-9]{6,9}", f["passport_number"]):
        errors["passport_number"] = "6 to 9 letters or digits."

    expiry = _date(f["passport_expiry"])
    travel = _date(travel_date)
    if not expiry or not travel or expiry <= travel:
        # many countries want 6 months left; we only check it is valid on the travel date
        errors["passport_expiry"] = "Use YYYY-MM-DD, after the travel date."

    f["nationality"] = f["nationality"].upper()
    if not re.fullmatch(r"[A-Z]{2}", f["nationality"]):
        errors["nationality"] = "2-letter country code, for example IN or SG."

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", f["email"]):
        errors["email"] = "Enter a valid email."

    if not re.fullmatch(r"\+?[0-9 ]{8,15}", f["phone"]):
        errors["phone"] = "8 to 15 digits, may start with +."

    return f, errors


def mask(passport_number: str) -> str:
    return "*" * (len(passport_number) - 3) + passport_number[-3:]
