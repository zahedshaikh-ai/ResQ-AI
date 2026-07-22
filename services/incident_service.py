from models.incident_model import (
    save_incident,
    get_incidents,
    get_latest_incident,
    update_incident,
    update_incident_status
)
from services.event_service import (
    create_event,
    get_incident_events
)
from services.archive_service import archive_incident

def create_incident(data):
    incident_id = save_incident(data)

    create_event(
    incident_id=incident_id,
    event_type="INCIDENT_CREATED",
    description=f"{report.get('incident_type', 'Incident').title()} incident created.",
    severity=report.get("severity")
)


def fetch_incidents():
    return get_incidents()

def fetch_latest_incident():
    """
    Return the latest incident as a dictionary.
    """

    row = get_latest_incident()

    if row is None:
        return None

    return {
        "id": row[0],
        "type": row[1],
        "severity": row[2],
        "description": row[3],
        "latitude": row[4],
        "longitude": row[5],
        "timestamp": row[6]
    }

def create_ai_incident(report):
    print("=" * 60)
    print("AI INCIDENT RECEIVED")
    print(report)
    print("=" * 60)
    """
    Convert an AI incident report into the
    database format used by the incident table.
    """

    data = {

        "type": report.get("incident_type", "Unknown").upper(),

        "severity": report.get("severity", "LOW"),

        "description": (
            f"{report.get('incident_type', 'Incident').title()} detected at "
            f"{report.get('location', 'Unknown')}."
        ),

        # AI currently doesn't know coordinates.
        # We'll add geocoding in a later phase.
        "latitude": 0.0,

        "longitude": 0.0
    }

    print("DATA BEING SAVED:")
    print(data)

    incident_id = save_incident(data)
    
    print(f"DEBUG: incident_id = {incident_id}")

    create_event(
        incident_id=incident_id,
        event_type="INCIDENT_CREATED",
        description=f"{report.get('incident_type', 'Incident').title()} incident created.",
        severity=report.get("severity")
    )
    print("DEBUG: create_event() finished")

def update_ai_incident(incident_id, report):
    """
    Update an existing AI-generated incident
    and record the update as an event.
    """

    data = {
        "type": report.get("incident_type", "Unknown").upper(),
        "severity": report.get("severity", "LOW"),
        "description": (
            f"{report.get('incident_type', 'Incident').title()} detected at "
            f"{report.get('location', 'Unknown')}."
        ),
        "latitude": 0.0,
        "longitude": 0.0
    }

    print("=" * 60)
    print(f"UPDATING INCIDENT #{incident_id}")
    print(data)
    print("=" * 60)

    update_incident(incident_id, data)

    create_event(
        incident_id=incident_id,
        event_type="INCIDENT_UPDATED",
        description=f"{report.get('incident_type', 'Incident').title()} incident updated.",
        severity=report.get("severity")
    )

def fetch_incident_timeline(incident_id):
    """
    Return the complete event timeline
    for an incident.
    """
    return get_incident_events(incident_id)

def change_incident_status(incident_id, status):
    """
    Change incident status and record it in the timeline.
    Automatically generate a summary when resolved.
    """

    update_incident_status(incident_id, status)

    create_event(
        incident_id=incident_id,
        event_type="STATUS_CHANGED",
        description=f"Incident status changed to {status}.",
        severity=None
    )

    if status.upper() == "RESOLVED":

        summary = generate_incident_summary(incident_id)

        print("\n" + "=" * 60)
        print("📄 FINAL INCIDENT SUMMARY")
        print("=" * 60)
        print(summary)
        print("=" * 60)

    if status.upper() == "CLOSED":
        archive_incident(incident_id)
    
def generate_incident_summary(incident_id):
    """
    Generate a complete incident summary from
    the incident timeline.
    """

    events = get_incident_events(incident_id)

    if not events:
        return "No incident events found."

    summary = []

    summary.append(f"Incident #{incident_id} Summary")
    summary.append("-" * 40)

    for event in events:
        summary.append(
            f"[{event['timestamp']}] "
            f"{event['event_type']} - "
            f"{event['description']}"
        )

    return "\n".join(summary)