"""
STEP 16 - signed links for confirming and stopping a watch (the watch id is signed, like the review link)

confirm link : valid 24 hours  (proves the person owns the email address)
stop link    : valid 400 days  (printed in every alert email)
"""
import os

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer


def _signer(salt: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(os.environ["SECRET_KEY"], salt=salt)


def _base() -> str:
    return os.environ.get("BASE_URL", "http://localhost:8000")


def make_confirm_link(watch_id: int) -> str:
    return f"{_base()}/confirm/{_signer('confirm-watch').dumps(watch_id)}"


def make_stop_link(watch_id: int) -> str:
    return f"{_base()}/stop/{_signer('stop-watch').dumps(watch_id)}"


def _read(salt: str, token: str, max_age: int) -> int | None:
    try:
        return _signer(salt).loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def read_confirm(token: str) -> int | None:
    return _read("confirm-watch", token, 60 * 60 * 24)


def read_stop(token: str) -> int | None:
    return _read("stop-watch", token, 60 * 60 * 24 * 400)
