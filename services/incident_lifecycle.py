"""
incident_lifecycle.py
---------------------
Incident Lifecycle Manager

Determines whether an AI-generated incident should
create a new database record or continue updating
the active incident associated with the user's session.
"""

import logging
from typing import Dict, Optional, Tuple

from services.incident_service import fetch_incident_by_id, fetch_latest_incident
from services.incident_transition import (
    clear_transition_flag,
    transition_happened,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _normalize_incident_type(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    return str(value).strip().upper()


def should_create_new_incident(
    current_memory: Dict,
    session_id: Optional[str] = None,
) -> Tuple[bool, Optional[Dict]]:
    """
    Determine whether a new incident should be created
    or the active session incident should be updated.
    """
    if transition_happened(session_id):
        logger.info("Incident transition detected for session %s.", session_id)
        clear_transition_flag(session_id)
        return True, None

    # First check the session's tracked incident_id
    session_incident_id = current_memory.get("incident_id")
    active_incident = fetch_incident_by_id(session_incident_id) if session_incident_id else None

    current_type = _normalize_incident_type(
        current_memory.get("incident_type")
        or current_memory.get("disaster")
    )

    # Do not auto-create DB incidents if no disaster type has even been identified yet
    if current_type is None and active_incident is None:
        return False, None

    if active_incident is None:
        # Check if the session just started with a clear emergency disaster topic
        if current_type is not None:
            return True, None
        return False, None

    previous_type = _normalize_incident_type(active_incident.get("type"))
    if current_type is not None and current_type != previous_type:
        logger.info(
            "Incident type changed (%s -> %s). Creating new incident.",
            previous_type,
            current_type,
        )
        return True, active_incident

    return False, active_incident
