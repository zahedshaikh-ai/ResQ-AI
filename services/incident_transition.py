"""
incident_transition.py
----------------------
Incident Transition Manager

Detects when the conversation shifts from one
disaster incident to another within a session.
State is strictly isolated per session in SQLite.
"""

import logging
from typing import Dict, List, Optional

from services.conversation_memory import (
    get_state,
    reset_state,
    update_state,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DISASTER_ALIASES: Dict[str, List[str]] = {
    "earthquake": ["earthquake", "quake", "aftershock", "tremor"],
    "fire": ["fire", "smoke", "burn", "burning"],
    "flood": ["flood", "flooding"],
    "cyclone": ["cyclone", "storm", "hurricane", "tornado", "typhoon"],
    "landslide": ["landslide", "mudslide", "rockfall"],
    "heatwave": ["heatwave", "heat stroke"],
    "lightning": ["lightning", "thunderstorm"],
    "first aid": ["first aid", "cpr", "bleeding", "fracture", "burn injury"],
}


def detect_disaster_type(text: str) -> Optional[str]:
    """Detect the disaster type mentioned in a user message."""
    if not text:
        return None
    text = text.lower()
    for disaster, keywords in DISASTER_ALIASES.items():
        if any(keyword in text for keyword in keywords):
            return disaster
    return None


def handle_incident_transition(question: str, session_id: Optional[str] = None) -> None:
    """
    Detect whether the user has started describing a completely different incident
    within their session.
    """
    detected = detect_disaster_type(question)
    if detected is None:
        return

    memory = get_state(session_id)
    current = memory.get("disaster")

    if current is None:
        update_state(session_id=session_id, disaster=detected)
        logger.info("Started new incident (%s) for session %s.", detected, session_id)
        return

    if current == detected:
        return

    logger.info("Incident transition detected for session %s: %s -> %s", session_id, current, detected)
    reset_state(session_id)
    update_state(session_id=session_id, disaster=detected, transition_happened=True)


def transition_happened(session_id: Optional[str] = None) -> bool:
    """Return True if a new incident transition was detected in this session."""
    return bool(get_state(session_id).get("transition_happened", False))


def clear_transition_flag(session_id: Optional[str] = None) -> None:
    """Reset the per-session transition flag."""
    update_state(session_id=session_id, transition_happened=False)
