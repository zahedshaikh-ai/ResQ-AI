"""
Event Service

Business logic for incident events.
"""

from models.event_model import (
    save_event,
    fetch_events
)


def create_event(
    incident_id,
    event_type,
    description,
    severity=None,
    created_by="AI"
):
    """
    Create a new event for an incident.
    """

    data = {
        "incident_id": incident_id,
        "event_type": event_type,
        "description": description,
        "severity": severity,
        "created_by": created_by
    }

    print("=" * 60)
    print("📝 NEW INCIDENT EVENT")
    print(data)
    print("=" * 60)

    save_event(data)


def get_incident_events(incident_id):
    """
    Return all events belonging to an incident.
    """

    rows = fetch_events(incident_id)

    events = []

    for row in rows:
        events.append({
            "id": row[0],
            "incident_id": row[1],
            "event_type": row[2],
            "description": row[3],
            "severity": row[4],
            "created_by": row[5],
            "timestamp": row[6]
        })

    return events