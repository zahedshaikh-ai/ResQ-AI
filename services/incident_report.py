"""
incident_report.py
------------------
Incident Report Generator

Creates a structured incident report from the
current conversation memory. The generated report
can be stored in the database, used for analytics,
or provided to the AI for further reasoning.
"""

import logging
import uuid
from datetime import datetime
from typing import Any, Dict

# ------------------------------------------------------------------
# Logging
# ------------------------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# Helper Functions
# ------------------------------------------------------------------

def _value(memory: Dict[str, Any], key: str, default: Any):
    """
    Safely retrieve a value from conversation memory.

    Args:
        memory: Conversation memory.
        key: Dictionary key.
        default: Default value if key is missing or empty.

    Returns:
        Stored value or default.
    """

    value = memory.get(key)

    if value in (None, "", []):
        return default

    return value


def _generate_incident_id() -> str:
    """
    Generate a unique ResQ AI incident ID.

    Example:
        RESQ-20260723-7F92AB
    """

    return (
        f"RESQ-"
        f"{datetime.now():%Y%m%d}-"
        f"{uuid.uuid4().hex[:6].upper()}"
    )


# ------------------------------------------------------------------
# Report Generator
# ------------------------------------------------------------------

def generate_incident_report(memory: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate a complete incident report.

    Args:
        memory: Current conversation memory.

    Returns:
        dict: Structured incident report.
    """

    report = {
        "incident_id": _generate_incident_id(),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

        # ----------------------------------------------------------
        # Incident Information
        # ----------------------------------------------------------

        "incident_type": _value(
            memory,
            "disaster",
            "Unknown",
        ),

        "severity": _value(
            memory,
            "severity",
            "LOW",
        ),

        "status": _value(
            memory,
            "status",
            "ACTIVE",
        ),

        # ----------------------------------------------------------
        # Location
        # ----------------------------------------------------------

        "location": _value(
            memory,
            "location",
            "Unknown",
        ),

        "building": _value(
            memory,
            "building",
            "Unknown",
        ),

        "floor": _value(
            memory,
            "floor",
            "Unknown",
        ),

        "area": _value(
            memory,
            "area",
            "Unknown",
        ),

        # ----------------------------------------------------------
        # Environment
        # ----------------------------------------------------------

        "weather": _value(
            memory,
            "weather",
            "Unknown",
        ),

        # ----------------------------------------------------------
        # Victims
        # ----------------------------------------------------------

        "victim": _value(
            memory,
            "victim",
            "Unknown",
        ),

        "injury": _value(
            memory,
            "injury",
            "None",
        ),

        "people": _value(
            memory,
            "people",
            [],
        ),

        "pets": _value(
            memory,
            "pets",
            [],
        ),

        # ----------------------------------------------------------
        # Hazards
        # ----------------------------------------------------------

        "hazards": _value(
            memory,
            "hazards",
            [],
        ),

        # ----------------------------------------------------------
        # Timeline
        # ----------------------------------------------------------

        "timeline": _value(
            memory,
            "timeline",
            [],
        ),
    }

    logger.info(
        "Incident report generated successfully (%s).",
        report["incident_id"],
    )

    return report