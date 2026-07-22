"""
Incident History Service

Stores generated incident reports during
the current application session.
"""

from copy import deepcopy

# In-memory storage
_INCIDENT_HISTORY = []


def save_incident(report: dict):
    """
    Save a copy of an incident report.
    """

    _INCIDENT_HISTORY.append(deepcopy(report))


def get_incident_history():
    """
    Return all saved incident reports.
    """

    return deepcopy(_INCIDENT_HISTORY)


def latest_incident():
    """
    Return the latest incident.
    """

    if not _INCIDENT_HISTORY:
        return None

    return deepcopy(_INCIDENT_HISTORY[-1])


def clear_history():
    """
    Remove every stored incident.
    """

    _INCIDENT_HISTORY.clear()