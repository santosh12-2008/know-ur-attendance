"""First-login email verification helpers.

Verification codes are short-lived, single-purpose and stored only as keyed hashes.
The plaintext code exists only long enough to send the email and verify the user's entry.
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any

from app.security import get_secret_key

CODE_TTL_MINUTES = 10
MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _db_timestamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


def hash_code(code: str) -> str:
    secret = get_secret_key().encode("utf-8")
    return hmac.new(secret, code.encode("utf-8"), hashlib.sha256).hexdigest()


def mask_email(email: str) -> str:
    email = (email or "").strip()
    if "@" not in email:
        return "hidden email"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        shown = local[:1] + "*" * max(1, len(local) - 1)
    else:
        shown = local[:2] + "*" * max(1, len(local) - 2)
    return f"{shown}@{domain}"


def create_verification(conn, *, account_type: str, account_id: int, email: str, purpose: str = "FIRST_LOGIN") -> Dict[str, Any]:
    now = utc_now()
    email = email.strip().lower()

    # Do not allow multiple live codes for the same account/purpose.
    conn.execute(
        "DELETE FROM auth_verification_codes WHERE account_type = ? AND account_id = ? AND purpose = ?",
        (account_type, account_id, purpose),
    )

    code = f"{secrets.randbelow(1_000_000):06d}"
    verification_id = secrets.token_urlsafe(32)
    expires_at = now + timedelta(minutes=CODE_TTL_MINUTES)

    conn.execute(
        """
        INSERT INTO auth_verification_codes
        (verification_id, account_type, account_id, email, purpose, code_hash, attempts, max_attempts, expires_at)
        VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
        """,
        (
            verification_id,
            account_type,
            account_id,
            email,
            purpose,
            hash_code(code),
            MAX_ATTEMPTS,
            _db_timestamp(expires_at),
        ),
    )
    return {
        "verification_id": verification_id,
        "code": code,
        "expires_at": expires_at,
        "masked_email": mask_email(email),
    }


def get_verification(conn, verification_id: str):
    return conn.execute(
        "SELECT * FROM auth_verification_codes WHERE verification_id = ?",
        (verification_id,),
    ).fetchone()


def verify_code(conn, verification_id: str, code: str) -> Optional[Dict[str, Any]]:
    row = get_verification(conn, verification_id)
    if not row:
        return None
    if row["consumed_at"] or row["verified_at"]:
        return None

    try:
        expires = datetime.fromisoformat(str(row["expires_at"]).replace("Z", "+00:00"))
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
    except Exception:
        return None

    if utc_now() >= expires or int(row["attempts"] or 0) >= int(row["max_attempts"] or MAX_ATTEMPTS):
        return None

    attempts = int(row["attempts"] or 0) + 1
    conn.execute(
        "UPDATE auth_verification_codes SET attempts = ? WHERE id = ?",
        (attempts, row["id"]),
    )

    if not hmac.compare_digest(hash_code(code.strip()), row["code_hash"]):
        return None

    conn.execute(
        "UPDATE auth_verification_codes SET verified_at = CURRENT_TIMESTAMP WHERE id = ?",
        (row["id"],),
    )
    return dict(row)


def consume_verification(conn, verification_id: str) -> None:
    conn.execute(
        "UPDATE auth_verification_codes SET consumed_at = CURRENT_TIMESTAMP WHERE verification_id = ?",
        (verification_id,),
    )
