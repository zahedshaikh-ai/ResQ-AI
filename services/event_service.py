"""
event_service.py
----------------
Incident Event Service

Provides business logic for creating and retrieving
incident events.
"""

import logging
from typing import Dict, List, Optional

from models.event_model import (
    fetch_events,
    save_event,
)

# ------------------------------------------------------------------
# Logging
# ------------------------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# Create Event
# ------------------------------------------------------------------

def create_event(
    incident_id: int,
    event_type: str,
    description: str,
    severity: Optional[str] = None,
    created_by: str = "AI",
) -> Dict:
    """
    Create a new incident event.

    Args:
        incident_id: Incident ID.
        event_type: Type of event.
        description: Event description.
        severity: Optional severity level.
        created_by: Creator of the event.

    Returns:
        dict: Saved event data.
    """

    event = {
        "incident_id": incident_id,
        "event_type": event_type,
        "description": description,
        "severity": severity,
        "created_by": created_by,
    }

    try:
        logger.info(
            "Creating event '%s' for incident %s",
            event_type,
            incident_id,
        )

        save_event(event)

        logger.info("Incident event created successfully.")

        return event

    except Exception as e:
        logger.exception("Failed to create incident event.")
        raise RuntimeError(f"Event Creation Error: {e}") from e


# ------------------------------------------------------------------
# Retrieve Events
# ------------------------------------------------------------------

def get_incident_events(incident_id: int) -> List[Dict]:
    """
    Retrieve all events for a specific incident.

    Args:
        incident_id: Incident ID.

    Returns:
        list[dict]: Incident event history.
    """

    try:
        rows = fetch_events(incident_id)

        events = [
            {
                "id": row[0],
                "incident_id": row[1],
                "event_type": row[2],
                "description": row[3],
                "severity": row[4],
                "created_by": row[5],
                "timestamp": row[6],
            }
            for row in rows
        ]

        logger.info(
            "Retrieved %d event(s) for incident %s.",
            len(events),
            incident_id,
        )

        return events

    except Exception as e:
        logger.exception("Failed to retrieve incident events.")
        raise RuntimeError(f"Event Retrieval Error: {e}") from e