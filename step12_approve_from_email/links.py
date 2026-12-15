"""
STEP 12, PART 2 - signed links

The link carries the thread_id, signed with SECRET_KEY.
  - nobody can edit the thread_id (the signature would break)
  - the link expires after MAX_AGE seconds
  - it is "one time" because after the first answer nothing is paused any more
"""
import os

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

MAX_AGE = 60 * 60 * 24          # 24 hours
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")


def _signer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(os.environ["SECRET_KEY"], salt="flight-approval")


def make_link(thread_id: str) -> str:
    return f"{BASE_URL}/review/{_signer().dumps(thread_id)}"


def read_token(token: str) -> str | None:
    """Return the thread_id, or None if the token is fake or expired."""
    try:
        return _signer().loads(token, max_age=MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
