"""Single-use recovery codes that an administrator hands to the user.

The plain code is never stored: only an HMAC-SHA256 digest is kept. Codes are
short lived, invalidated when a new one is issued and consumed in the same
transaction that changes the password.
"""
import datetime as dt
import hashlib
import hmac
import secrets
import uuid

from sqlalchemy import select, update

from models.PasswordReset import PasswordReset
from models.UserWeb import UserWeb
from settings import SECRET_KEY

CODE_MINUTES = 30
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I
_GROUP_SIZE = 5
_GROUPS = 2


def generate_code() -> str:
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(_GROUPS * _GROUP_SIZE))
    return "-".join(raw[index:index + _GROUP_SIZE] for index in range(0, len(raw), _GROUP_SIZE))


def normalize(code: str) -> str:
    return "".join(character for character in code.upper() if character.isalnum())


def hash_code(code: str) -> str:
    return hmac.new(SECRET_KEY.encode(), normalize(code).encode(), hashlib.sha256).hexdigest()


def issue(db, user: UserWeb) -> tuple[str, dt.datetime]:
    """Invalidate previous codes, create a new one and flush it."""
    now = dt.datetime.now(dt.timezone.utc)
    db.execute(update(PasswordReset).where(
        PasswordReset.user_web_id == user.user_web_id,
        PasswordReset.used_at.is_(None),
    ).values(used_at=now))
    code = generate_code()
    expires_at = now + dt.timedelta(minutes=CODE_MINUTES)
    db.add(PasswordReset(
        reset_id=uuid.uuid4(), user_web_id=user.user_web_id,
        code_hash=hash_code(code), created_at=now, expires_at=expires_at,
    ))
    db.flush()
    return code, expires_at


def find(db, user: UserWeb, code: str) -> PasswordReset | None:
    """Lock the matching unused, unexpired code for the current transaction."""
    now = dt.datetime.now(dt.timezone.utc)
    return db.scalar(select(PasswordReset).where(
        PasswordReset.user_web_id == user.user_web_id,
        PasswordReset.code_hash == hash_code(code),
        PasswordReset.used_at.is_(None),
        PasswordReset.expires_at > now,
    ).with_for_update())
