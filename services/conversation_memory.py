"""
conversation_memory.py
----------------------
Conversation Memory Service

Maintains session-isolated conversation state for the ResQ AI assistant.
Persists memory to SQLite to ensure:
  1. User A cannot access or bleed into User B's context.
  2. Context survives page refreshes and multi-worker WSGI restarts.
  3. Seamless support for conversation reset.
"""

from copy import deepcopy
from datetime import datetime
import json
import logging
import os
import re
import sqlite3
from typing import Any, Dict, List, Optional, Tuple
import uuid

from config import Config

_SAFE_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _sanitize_session_id(raw_sid: Optional[str]) -> Optional[str]:
    if not raw_sid:
        return None
    cleaned = str(raw_sid).strip()
    if _SAFE_SESSION_ID_RE.match(cleaned):
        return cleaned
    return None

# ------------------------------------------------------------------
# Logging
# ------------------------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Default Conversation State
# ------------------------------------------------------------------

DEFAULT_STATE: Dict[str, Any] = {
    "incident_id": None,
    "disaster": None,
    "location": None,
    "building": None,
    "floor": None,
    "area": None,
    "vehicle": None,
    "weather": None,

    "severity": "LOW",
    "status": "ACTIVE",

    "victim": None,
    "injury": None,

    "people": [],
    "pets": [],
    "hazards": [],
    "timeline": [],

    "emergency": False,
    "transition_happened": False,
}


# ------------------------------------------------------------------
# Session Identifier Resolution
# ------------------------------------------------------------------

def resolve_session_id(explicit_session_id: Optional[str] = None) -> str:
    """
    Resolve the active session ID.
    Prioritizes:
      1. Explicit argument.
      2. Request header 'X-Session-ID' or request body.
      3. Flask cookie session['session_id'].
      4. Fallback 'default'.
    """
    if explicit_session_id:
        safe_explicit = _sanitize_session_id(explicit_session_id)
        if safe_explicit:
            return safe_explicit

    try:
        from flask import has_request_context, request, session
        if has_request_context():
            # Check header
            header_sid = _sanitize_session_id(request.headers.get("X-Session-ID"))
            if header_sid:
                return header_sid

            # Check JSON body or Form
            if request.is_json:
                body = request.get_json(silent=True) or {}
                body_sid = _sanitize_session_id(body.get("session_id"))
                if body_sid:
                    return body_sid
            elif request.form and "session_id" in request.form:
                form_sid = _sanitize_session_id(request.form.get("session_id"))
                if form_sid:
                    return form_sid

            # Check Flask session
            sess_sid = _sanitize_session_id(session.get("session_id"))
            if sess_sid:
                return sess_sid

            # Assign new session ID
            new_sid = str(uuid.uuid4())
            session["session_id"] = new_sid
            return new_sid
    except Exception as e:
        logger.debug("Failed to resolve session from Flask context: %s", e)

    return "default"


def _get_connection():
    """Create SQLite connection with busy timeout and WAL enabled."""
    from database.init_db import get_db_connection
    return get_db_connection(row_factory=False)


def _ensure_session_exists(cursor, session_id: str) -> Tuple[Dict[str, Any], List[List[str]]]:
    """Ensure a row exists in chat_sessions and return (state_dict, history_list)."""
    cursor.execute(
        "SELECT state_json, history_json FROM chat_sessions WHERE session_id = ?",
        (session_id,)
    )
    row = cursor.fetchone()
    if row:
        try:
            state = json.loads(row[0])
            history = json.loads(row[1])
            # Ensure all default keys exist
            for k, v in DEFAULT_STATE.items():
                if k not in state:
                    state[k] = deepcopy(v)
            return state, history
        except Exception as e:
            logger.warning("Error parsing session json for %s: %s", session_id, e)

    # Initialize new session
    initial_state = deepcopy(DEFAULT_STATE)
    initial_history: List[List[str]] = []
    cursor.execute("""
        INSERT INTO chat_sessions (session_id, state_json, history_json, updated_at)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(session_id) DO UPDATE SET
            state_json = excluded.state_json,
            history_json = excluded.history_json,
            updated_at = CURRENT_TIMESTAMP
    """, (session_id, json.dumps(initial_state), json.dumps(initial_history)))
    return initial_state, initial_history


# ------------------------------------------------------------------
# Memory Operations
# ------------------------------------------------------------------

def get_state(session_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Return the conversation state for the given or current session.
    """
    sid = resolve_session_id(session_id)
    try:
        with _get_connection() as conn:
            cursor = conn.cursor()
            state, _ = _ensure_session_exists(cursor, sid)
            return state
    except Exception as e:
        logger.error("get_state failed for session %s: %s", sid, e)
        return deepcopy(DEFAULT_STATE)


def reset_state(session_id: Optional[str] = None) -> None:
    """
    Reset conversation memory to its default state for the session.
    """
    sid = resolve_session_id(session_id)
    try:
        with _get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO chat_sessions (session_id, state_json, history_json, updated_at)
                VALUES (?, ?, '[]', CURRENT_TIMESTAMP)
                ON CONFLICT(session_id) DO UPDATE SET
                    state_json = excluded.state_json,
                    history_json = '[]',
                    updated_at = CURRENT_TIMESTAMP
            """, (sid, json.dumps(DEFAULT_STATE)))
            conn.commit()
            logger.info("Conversation memory reset for session: %s", sid)
    except Exception as e:
        logger.error("reset_state failed for session %s: %s", sid, e)


def update_state(session_id: Optional[str] = None, **kwargs) -> None:
    """
    Update one or more conversation fields for the session.
    List fields (people, pets, hazards) are merged without duplicates.
    """
    sid = resolve_session_id(session_id)
    list_fields = {"people", "pets", "hazards"}

    try:
        with _get_connection() as conn:
            cursor = conn.cursor()
            state, history = _ensure_session_exists(cursor, sid)

            for key, value in kwargs.items():
                if value is None:
                    continue

                if key not in DEFAULT_STATE and key not in state:
                    logger.warning("Unknown conversation field: %s", key)
                    continue

                if key in list_fields:
                    if not isinstance(value, list):
                        value = [value]
                    existing = state.get(key, [])
                    if not isinstance(existing, list):
                        existing = [existing] if existing else []

                    for item in value:
                        item_str = str(item).strip()
                        if item_str and item_str not in existing:
                            existing.append(item_str)
                    state[key] = existing
                else:
                    state[key] = value

            cursor.execute("""
                UPDATE chat_sessions
                SET state_json = ?, updated_at = CURRENT_TIMESTAMP
                WHERE session_id = ?
            """, (json.dumps(state), sid))
            conn.commit()
    except Exception as e:
        logger.error("update_state failed for session %s: %s", sid, e)


def add_timeline_event(event: str, session_id: Optional[str] = None) -> None:
    """
    Add a timestamped event to the conversation timeline for the session.
    """
    if not event:
        return

    sid = resolve_session_id(session_id)
    timestamp = datetime.now().strftime("%H:%M")
    entry = f"{timestamp} - {event}"

    try:
        with _get_connection() as conn:
            cursor = conn.cursor()
            state, _ = _ensure_session_exists(cursor, sid)

            timeline = state.get("timeline", [])
            if not isinstance(timeline, list):
                timeline = []

            # Prevent duplicate consecutive events
            if timeline and timeline[-1] == entry:
                return

            timeline.append(entry)
            state["timeline"] = timeline[-20:]

            cursor.execute("""
                UPDATE chat_sessions
                SET state_json = ?, updated_at = CURRENT_TIMESTAMP
                WHERE session_id = ?
            """, (json.dumps(state), sid))
            conn.commit()
    except Exception as e:
        logger.error("add_timeline_event failed for session %s: %s", sid, e)


# ------------------------------------------------------------------
# Conversation History Management (Session-Scoped)
# ------------------------------------------------------------------

def get_history(session_id: Optional[str] = None) -> List[Tuple[str, str]]:
    """
    Return recent dialogue exchanges [(role, message)] for the session.
    """
    sid = resolve_session_id(session_id)
    try:
        with _get_connection() as conn:
            cursor = conn.cursor()
            _, history = _ensure_session_exists(cursor, sid)
            return [(item[0], item[1]) for item in history if isinstance(item, (list, tuple)) and len(item) >= 2]
    except Exception as e:
        logger.error("get_history failed for session %s: %s", sid, e)
        return []


def append_history(role: str, message: str, session_id: Optional[str] = None) -> None:
    """
    Append a dialogue entry (role, message) to the session history.
    Retains up to 20 entries.
    """
    sid = resolve_session_id(session_id)
    try:
        with _get_connection() as conn:
            cursor = conn.cursor()
            _, history = _ensure_session_exists(cursor, sid)
            history.append([role, message])
            history = history[-20:]

            cursor.execute("""
                UPDATE chat_sessions
                SET history_json = ?, updated_at = CURRENT_TIMESTAMP
                WHERE session_id = ?
            """, (json.dumps(history), sid))
            conn.commit()
    except Exception as e:
        logger.error("append_history failed for session %s: %s", sid, e)


def clear_history(session_id: Optional[str] = None) -> None:
    """Clear chat history for the session."""
    sid = resolve_session_id(session_id)
    try:
        with _get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE chat_sessions
                SET history_json = '[]', updated_at = CURRENT_TIMESTAMP
                WHERE session_id = ?
            """, (sid,))
            conn.commit()
    except Exception as e:
        logger.error("clear_history failed for session %s: %s", sid, e)


# ------------------------------------------------------------------
# Field Management & Utilities
# ------------------------------------------------------------------

def clear_field(field: str, session_id: Optional[str] = None) -> bool:
    """
    Reset a single field in the session's conversation state.
    """
    sid = resolve_session_id(session_id)
    if field not in DEFAULT_STATE:
        logger.warning("Unknown field: %s", field)
        return False

    try:
        with _get_connection() as conn:
            cursor = conn.cursor()
            state, _ = _ensure_session_exists(cursor, sid)

            if field == "status":
                state[field] = "ACTIVE"
            elif field == "severity":
                state[field] = "LOW"
            elif isinstance(DEFAULT_STATE[field], list):
                state[field] = []
            elif isinstance(DEFAULT_STATE[field], bool):
                state[field] = False
            else:
                state[field] = None

            cursor.execute("""
                UPDATE chat_sessions
                SET state_json = ?, updated_at = CURRENT_TIMESTAMP
                WHERE session_id = ?
            """, (json.dumps(state), sid))
            conn.commit()
            return True
    except Exception as e:
        logger.error("clear_field failed for session %s: %s", sid, e)
        return False


def is_emergency(session_id: Optional[str] = None) -> bool:
    """Check whether the current incident is marked as an emergency."""
    return bool(get_state(session_id).get("emergency", False))


def set_emergency(status: bool = True, session_id: Optional[str] = None) -> None:
    """Update the emergency flag for the session."""
    update_state(session_id=session_id, emergency=status)


def has_context(session_id: Optional[str] = None) -> bool:
    """Returns True if the conversation contains meaningful incident information."""
    state = get_state(session_id)
    for key, value in state.items():
        if key == "timeline":
            continue
        if isinstance(value, list) and value:
            return True
        if value not in (None, False, "", "LOW", "ACTIVE"):
            return True
    return False


def export_state(session_id: Optional[str] = None) -> Dict[str, Any]:
    """Return a deep copy of the current session state."""
    return deepcopy(get_state(session_id))
