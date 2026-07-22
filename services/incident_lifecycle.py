from services.incident_service import fetch_latest_incident
from services.incident_transition import (
    transition_happened,
    clear_transition_flag
)
"""
Incident Lifecycle Manager

Determines whether an AI-generated incident
should create a new database record or update
an existing active incident.
"""


def should_create_new_incident(current_memory):
    """
    Decide whether to create a new incident
    or continue the latest active one.

    Returns:
        (True, latest_incident)  -> INSERT
        (False, latest_incident) -> UPDATE
    """

    # A new incident was detected by the transition manager.
    if transition_happened():
        clear_transition_flag()
        return True, None

    latest_incident = fetch_latest_incident()
    
    # No incidents exist yet
    if latest_incident is None:
        return True, None

    current_type = (
        current_memory.get("incident_type")
        or current_memory.get("disaster")
    )

    previous_type = latest_incident.get("type")

    # If we can't determine the type,
    # continue the existing incident.
    if current_type is None:
        return False, latest_incident

    # Different disaster type → New incident
    if current_type.upper() != previous_type.upper():
        return True, latest_incident

    # Same disaster type → Continue existing incident
    return False, latest_incident 