import re
from typing import Optional, Dict, Any, List
from werkzeug.security import generate_password_hash, check_password_hash
from database.init_db import (
    INTEGRITY_ERRORS,
    get_db_connection as _base_conn,
    insert_returning_id,
)

ALLOWED_ROLES = {"ADMIN", "DISPATCHER", "RESPONDER", "PUBLIC_USER"}

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_db_connection():
    return _base_conn(row_factory=True)


def create_user(
    username: str,
    email: str,
    password: str,
    role: str = "PUBLIC_USER",
    allow_elevated_role: bool = False,
) -> Dict[str, Any]:
    username = (username or "").strip()
    email = (email or "").strip().lower()
    requested_role = (role or "PUBLIC_USER").strip().upper()

    if not username or len(username) < 3:
        raise ValueError("Username must be at least 3 characters.")
    if not re.match(r"^[a-zA-Z0-9_-]+$", username):
        raise ValueError("Username can only contain alphanumeric characters, underscores, and hyphens.")

    if not email or not EMAIL_REGEX.match(email):
        raise ValueError("Valid email address is required.")

    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")

    if allow_elevated_role and requested_role in ALLOWED_ROLES:
        role = requested_role
    else:
        role = "PUBLIC_USER"

    password_hash = generate_password_hash(password)

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        user_id = insert_returning_id(
            cursor,
            conn,
            """
            INSERT INTO users (username, email, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            (username, email, password_hash, role),
        )
        conn.commit()
        return {
            "id": user_id,
            "username": username,
            "email": email,
            "role": role,
        }
    except INTEGRITY_ERRORS as e:
        conn.rollback()
        err_msg = str(e).lower()
        if "username" in err_msg:
            raise ValueError("Username is already taken.")
        elif "email" in err_msg:
            raise ValueError("Email is already registered.")
        raise ValueError("User registration failed: username or email already exists.")
    finally:
        conn.close()


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, email, role, created_at FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return dict(row)
    return None


def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, email, password_hash, role, created_at FROM users WHERE username = ?", (username.strip(),))
    row = cursor.fetchone()
    conn.close()
    if row:
        return dict(row)
    return None


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, email, password_hash, role, created_at FROM users WHERE email = ?", (email.strip().lower(),))
    row = cursor.fetchone()
    conn.close()
    if row:
        return dict(row)
    return None


def verify_user_credentials(username_or_email: str, password: str) -> Optional[Dict[str, Any]]:
    if not username_or_email or not password:
        return None

    ident = username_or_email.strip()
    if "@" in ident:
        user = get_user_by_email(ident)
    else:
        user = get_user_by_username(ident)

    if not user:
        return None

    if check_password_hash(user["password_hash"], password):
        return {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "role": user["role"],
            "created_at": user.get("created_at"),
        }
    return None


def list_users() -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, username, email, role, created_at FROM users ORDER BY id ASC")
        rows = cursor.fetchall()
        return [dict(r) for r in rows]


def update_user_role(user_id: int, new_role: str) -> Optional[Dict[str, Any]]:
    role_clean = (new_role or "").strip().upper()
    if role_clean not in ALLOWED_ROLES:
        raise ValueError(f"Invalid role '{new_role}'. Must be one of: {', '.join(sorted(ALLOWED_ROLES))}")

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET role = ? WHERE id = ?", (role_clean, user_id))
        conn.commit()
        if cursor.rowcount == 0:
            return None
    return get_user_by_id(user_id)
