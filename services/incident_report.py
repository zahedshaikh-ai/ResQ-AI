"""
Incident Report Generator
"""

from datetime import datetime
import uuid


def generate_incident_report(memory):
    """
    Generate a professional incident report
    from the current conversation memory.
    """

    incident_id = (
        f"RESQ-"
        f"{datetime.now().strftime('%Y%m%d')}-"
        f"{uuid.uuid4().hex[:6].upper()}"
    )

    report = {

        "incident_id": incident_id,

        "timestamp":
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

        "incident_type":
            memory.get("disaster") or "Unknown",

        "severity":
            memory.get("severity") or "LOW",

        "status":
            memory.get("status") or "ACTIVE",

        "location":
            memory.get("location") or "Unknown",

        "building":
            memory.get("building") or "Unknown",

        "floor":
            memory.get("floor") or "Unknown",

        "area":
            memory.get("area") or "Unknown",

        "weather":
            memory.get("weather") or "Unknown",

        "victim":
            memory.get("victim") or "Unknown",

        "injury":
            memory.get("injury") or "None",

        "people":
            memory.get("people", []),

        "pets":
            memory.get("pets", []),

        "hazards":
            memory.get("hazards", []),

        "timeline":
            memory.get("timeline", [])
    }

    return report