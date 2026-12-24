import jwt
import datetime
import sqlite3
from typing import Dict, Any, Optional

from app.security import (
    hash_password,
    verify_password,
    is_default_student_password,
    is_default_admin_password,
    get_secret_key,
)

ALGORITHM = "HS256"

def _secret_key():
    return get_secret_key()


def get_bootstrap_admin_credentials():
    """Read bootstrap account configuration only from environment variables."""
    accounts = {}
    configs = [
        ("cr", "BOOTSTRAP_CR_USERNAME", "BOOTSTRAP_CR_PASSWORD", "BOOTSTRAP_CR_NAME", "BOOTSTRAP_CR_EMAIL"),
    ]
    import os
    for role, user_key, pwd_key, name_key, email_key in configs:
        username = os.environ.get(user_key, "").strip().lower()
        password = os.environ.get(pwd_key, "").strip()
        name = os.environ.get(name_key, role.upper()).strip()
        email = os.environ.get(email_key, "").strip().lower()
        if username and password and email:
            accounts[username] = {"password": password, "name": name, "role": role, "email": email}
    return accounts


ADMIN_CREDENTIALS = get_bootstrap_admin_credentials()


def create_access_token(data: dict, expires_delta: Optional[datetime.timedelta] = None):
    to_encode = data.copy()
    expire = datetime.datetime.now(datetime.timezone.utc) + (expires_delta or datetime.timedelta(days=30))
    to_encode.update({"exp": expire, "token_type": "access"})
    return jwt.encode(to_encode, _secret_key(), algorithm=ALGORITHM)


def create_refresh_token(data: dict, expires_delta: Optional[datetime.timedelta] = None):
    """Legacy-compatible refresh token. Session rotation/revocation is a later security phase."""
    to_encode = data.copy()
    expire = datetime.datetime.now(datetime.timezone.utc) + (expires_delta or datetime.timedelta(days=3650))
    to_encode.update({"exp": expire, "token_type": "refresh"})
    return jwt.encode(to_encode, _secret_key(), algorithm=ALGORITHM)


def refresh_access_token(refresh_token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(refresh_token, _secret_key(), algorithms=[ALGORITHM])
        if payload.get("token_type") != "refresh":
            return None
        access_payload = {k: v for k, v in payload.items() if k not in {"exp", "token_type"}}
        return create_access_token(access_payload)
    except Exception:
        return None


def upgrade_legacy_session(access_token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(access_token, _secret_key(), algorithms=[ALGORITHM])
        if payload.get("token_type") == "refresh":
            return None
        clean = {k: v for k, v in payload.items() if k not in {"exp", "token_type"}}
        return create_refresh_token(clean)
    except Exception:
        return None


def verify_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, _secret_key(), algorithms=[ALGORITHM])
        if payload.get("token_type") == "refresh":
            return None
        return payload
    except Exception:
        return None


def _row_value(row, key, default=None):
    try:
        if row is None:
            return default
        keys = row.keys() if hasattr(row, "keys") else []
        return row[key] if key in keys else default
    except Exception:
        return default


def _admin_payload(admin):
    return {
        "token": create_access_token({
            "sub": admin["username"],
            "role": admin["role"],
            "name": admin["name"],
            "user_id": admin["id"],
            "email": admin["email"],
        }),
        "refresh_token": create_refresh_token({
            "sub": admin["username"],
            "role": admin["role"],
            "name": admin["name"],
            "user_id": admin["id"],
            "email": admin["email"],
        }),
        "role": admin["role"],
        "username": admin["username"],
        "reg_no": admin["username"],
        "name": admin["name"],
        "email": admin["email"],
        "user_id": admin["id"],
        "must_setup": not bool(_row_value(admin, "password_changed_at")),
    }


def _authenticate_admin(conn: sqlite3.Connection, user_key: str, clean_pwd: str, clean_role: str):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM admin_accounts WHERE LOWER(username) = ? AND LOWER(role) = ?",
        (user_key, clean_role),
    )
    admin = cursor.fetchone()
    if not admin:
        # An admin email is also a login identifier, but the selected role must still match.
        cursor.execute(
            "SELECT * FROM admin_accounts WHERE LOWER(email) = ? AND LOWER(role) = ?",
            (user_key, clean_role),
        )
        admin = cursor.fetchone()

    if not admin:
        return None

    # First-time accounts cannot use the bootstrap password as a permanent login.
    if not _row_value(admin, "password_changed_at"):
        return {"setup_required": True, "role": admin["role"], "username": admin["username"], "email": admin["email"], "name": admin["name"]}

    stored = _row_value(admin, "password_hash")
    is_valid, needs_upgrade = verify_password(clean_pwd, stored)
    if is_valid and is_default_admin_password(admin["username"], clean_pwd):
        return None
    if not is_valid:
        return None

    if needs_upgrade:
        cursor.execute(
            "UPDATE admin_accounts SET password_hash = ? WHERE id = ?",
            (hash_password(clean_pwd), admin["id"]),
        )

    return _admin_payload(admin)


def _authenticate_student(conn: sqlite3.Connection, clean_id: str, clean_pwd: str):
    cursor = conn.cursor()
    cursor.execute("""SELECT s.* FROM students s
        JOIN semesters sem ON sem.id = s.semester_id
        WHERE (LOWER(s.reg_no) = LOWER(?) OR LOWER(COALESCE(s.email, '')) = LOWER(?))
          AND sem.is_active = 1
        ORDER BY s.id DESC LIMIT 1""", (clean_id, clean_id))
    student = cursor.fetchone()
    if not student:
        return None

    # Accounts without a completed password setup must use the email verification flow.
    if not _row_value(student, "password_changed_at"):
        return {
            "setup_required": True,
            "role": "student",
            "reg_no": student["reg_no"],
            "email": student["email"],
            "name": student["name"],
            "user_id": student["id"],
        }

    stored = _row_value(student, "password")
    if not stored:
        return None
    is_valid, needs_upgrade = verify_password(clean_pwd, stored)
    if not is_valid:
        return None

    if needs_upgrade:
        cursor.execute(
            "UPDATE students SET password = ? WHERE id = ?",
            (hash_password(clean_pwd), student["id"]),
        )

    return _student_payload(student)


def _student_payload(student):
    """The ONE place a student session is built (normal login AND first-time setup).

    `sub` (registration number) is what the dashboard endpoints read, so every session
    must carry it - otherwise a freshly set-up account has a token that is valid but
    cannot load attendance until the user logs out and in again.
    """
    token_data = {
        "sub": student["reg_no"],
        "role": "student",
        "name": student["name"],
        "user_id": student["id"],
        "email": student["email"],
    }
    return {
        "token": create_access_token(token_data),
        "refresh_token": create_refresh_token(token_data),
        "role": "student",
        "reg_no": student["reg_no"],
        "name": student["name"],
        "user_id": student["id"],
        "batch": student["batch"],
        "email": student["email"],
        "mobile": student["mobile"],
        "category": student["category"],
        "admission_no": student["admission_no"],
        "semester_id": student["semester_id"],
        "must_setup": False,
    }


def _main_cr_payload(admin):
    payload = _admin_payload(admin)
    payload["role"] = "cr"
    payload["permissions_scope"] = "all"
    payload["is_main_cr"] = True
    # Re-issue tokens so they carry the same claims a normal Main CR login carries.
    claims = {
        "sub": admin["username"], "role": "cr", "name": admin["name"],
        "user_id": admin["id"], "email": admin["email"],
        "permissions_scope": "all", "is_main_cr": True,
    }
    payload["token"] = create_access_token(claims)
    payload["refresh_token"] = create_refresh_token(claims)
    return payload


def session_for_account(conn: sqlite3.Connection, account_type: str, account_id: int) -> Optional[Dict[str, Any]]:
    """Build the exact same session a normal login returns, for an account whose
    password was JUST created by first-time setup (no password check happens here)."""
    if account_type == "student":
        row = conn.execute("SELECT * FROM students WHERE id = ?", (account_id,)).fetchone()
        return _student_payload(row) if row else None
    if account_type == "cr":
        row = conn.execute("SELECT * FROM admin_accounts WHERE id = ? AND LOWER(role) = 'cr'", (account_id,)).fetchone()
        return _main_cr_payload(row) if row else None
    row = conn.execute("""
        SELECT s.*, a.role AS assigned_role, a.batch AS assigned_batch
        FROM cr_lr_assignments a JOIN students s ON s.id = a.student_id
        WHERE a.id = ? AND a.active = 1
    """, (account_id,)).fetchone()
    if not row:
        return None
    return _assignment_payload(row, {"role": row["assigned_role"], "batch": row["assigned_batch"]})


def main_cr_expected_email(conn: sqlite3.Connection, admin_row=None) -> str:
    """The email the Main CR must prove: the environment value when configured
    (authoritative), otherwise the stored account email."""
    import os
    env_email = os.environ.get("BOOTSTRAP_CR_EMAIL", "").strip().lower()
    if env_email:
        return env_email
    return ((admin_row["email"] if admin_row is not None else "") or "").strip().lower()


def _assignment_payload(student, assignment):
    role = assignment["role"]
    token_data = {
        "sub": student["reg_no"],
        "role": role,
        "name": student["name"],
        "user_id": student["id"],
        "student_id": student["id"],
        "email": student["email"],
        "batch": student["batch"],
        "assigned_batch": assignment["batch"],
        "semester_id": student["semester_id"],
        "permissions_scope": "all" if role == "main_lr" else "batch",
        "is_main_cr": False,
    }
    return {
        "token": create_access_token(token_data),
        "refresh_token": create_refresh_token(token_data),
        **token_data,
        "reg_no": student["reg_no"],
        "must_setup": False,
    }

def _rebind_assignment_to_active_student(conn: sqlite3.Connection, clean_id: str):
    """Repair a semester-stale CR/LR assignment using the same registration number."""
    active_student = conn.execute("""
        SELECT s.* FROM students s
        JOIN semesters sem ON sem.id = s.semester_id
        WHERE sem.is_active = 1 AND LOWER(s.reg_no) = LOWER(?)
        ORDER BY s.id DESC LIMIT 1
    """, (clean_id,)).fetchone()
    if not active_student:
        return None

    current = conn.execute("""
        SELECT a.*, s.reg_no, s.name, s.email, s.batch AS student_batch, s.semester_id
        FROM cr_lr_assignments a
        JOIN students s ON s.id = a.student_id
        WHERE a.active = 1 AND LOWER(s.reg_no) = LOWER(?)
        ORDER BY a.id DESC LIMIT 1
    """, (clean_id,)).fetchone()
    if not current:
        return None
    if current["student_id"] == active_student["id"]:
        return current

    target_assignment = conn.execute(
        "SELECT * FROM cr_lr_assignments WHERE student_id = ? AND active = 1 LIMIT 1",
        (active_student["id"],),
    ).fetchone()
    if target_assignment:
        conn.execute(
            "UPDATE cr_lr_assignments SET active = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (current["id"],),
        )
        return conn.execute("""
            SELECT a.*, s.reg_no, s.name, s.email, s.batch AS student_batch, s.semester_id
            FROM cr_lr_assignments a JOIN students s ON s.id = a.student_id
            WHERE a.id = ?
        """, (target_assignment["id"],)).fetchone()

    conn.execute(
        "UPDATE cr_lr_assignments SET student_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (active_student["id"], current["id"]),
    )
    return conn.execute("""
        SELECT a.*, s.reg_no, s.name, s.email, s.batch AS student_batch, s.semester_id
        FROM cr_lr_assignments a JOIN students s ON s.id = a.student_id
        WHERE a.id = ?
    """, (current["id"],)).fetchone()


def _authenticate_assigned_cr_lr(conn: sqlite3.Connection, clean_id: str, clean_pwd: str):
    cur = conn.cursor()
    row = _rebind_assignment_to_active_student(conn, clean_id)
    if row:
        row = conn.execute("""
            SELECT s.*, a.id AS assignment_id, a.role AS assigned_role, a.batch AS assigned_batch,
                   a.password_hash AS assignment_password_hash, a.password_changed_at AS assignment_password_changed_at
            FROM cr_lr_assignments a
            JOIN students s ON s.id = a.student_id
            WHERE a.id = ?
        """, (row["id"],)).fetchone()
    if not row:
        return None
    if not row["assignment_password_changed_at"]:
        return {
            "setup_required": True, "role": row["assigned_role"],
            "reg_no": row["reg_no"], "email": row["email"], "name": row["name"],
            "user_id": row["id"], "student_id": row["id"], "batch": row["batch"],
            "assigned_batch": row["assigned_batch"],
        }
    stored = row["assignment_password_hash"]
    valid, needs_upgrade = verify_password(clean_pwd, stored) if stored else (False, False)
    if not valid:
        return None
    if needs_upgrade:
        cur.execute("UPDATE cr_lr_assignments SET password_hash = ? WHERE id = ?", (hash_password(clean_pwd), row["assignment_id"]))
    assignment = {"role": row["assigned_role"], "batch": row["assigned_batch"]}
    return _assignment_payload(row, assignment)

def _main_cr_payload_from_login(main_cr):
    main_cr["role"] = "cr"
    main_cr["permissions_scope"] = "all"
    main_cr["is_main_cr"] = True
    return main_cr


def authenticate_main_cr(conn: sqlite3.Connection, identifier: str, password: str):
    return _authenticate_admin(conn, identifier.lower(), password, "cr")

def authenticate_user(conn: sqlite3.Connection, identifier: str, password: str, role: str) -> Optional[Dict[str, Any]]:
    clean_id = (identifier or "").strip()
    clean_pwd = (password or "").strip()
    clean_role = (role or "student").strip().lower()
    if not clean_id or not clean_pwd:
        return None
    if clean_role == "student":
        return _authenticate_student(conn, clean_id, clean_pwd)
    if clean_role == "crlr":
        # Main CR uses its dedicated username/email account. Main LR and batch
        # CR/LR use the registration number of the student assigned by Main CR.
        # Main CR normal login is username + password. Email is used only for the
        # first-time verification step, so knowing the email alone never becomes a
        # normal login identifier. Assigned Main LR / Batch CR / Batch LR use reg no.
        main_cr = _authenticate_admin(conn, clean_id.lower(), clean_pwd, "cr")
        if main_cr:
            if main_cr.get("setup_required"):
                return main_cr
            return _main_cr_payload_from_login(main_cr)
        if "@" in clean_id:
            return None  # an email is only ever a Main CR identifier; never a student/LR one
        return _authenticate_assigned_cr_lr(conn, clean_id, clean_pwd)
    # Legacy role-specific login is deliberately disabled. There is now one CR/LR portal.
    return None
