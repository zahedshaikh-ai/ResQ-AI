"""
incident_service.py
-------------------
Incident Service

Provides business logic for creating, updating, tracking, and summarizing
disaster incidents with full lifecycle management, duplicate prevention,
unique incident ID generation, and status validation.
"""

import logging
import math
from typing import Any, Dict, List, Optional, Tuple

from models.incident_model import (
    delete_incident,
    find_recent_duplicate,
    get_incident_by_id,
    get_incident_column_names,
    get_incidents,
    get_latest_incident,
    save_incident,
    update_incident,
    update_incident_status,
)
from services.archive_service import archive_incident
from services.event_service import create_event, get_incident_events
from services.incident_report import _generate_incident_id

logger = logging.getLogger(__name__)

# Includes legacy statuses + UI VERIFIED + master-prompt workflow statuses
ALLOWED_STATUSES = [
    "ACTIVE",
    "REPORTED",
    "UNDER_REVIEW",
    "VERIFIED",
    "IN_PROGRESS",
    "ESCALATING",
    "STABLE",
    "CONTAINED",
    "RESOLVED",
    "CLOSED",
    "REJECTED",
]
ALLOWED_SEVERITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class DuplicateIncidentError(ValueError):
    """Raised when an identical incident report is submitted within the deduplication window."""

    def __init__(self, message: str, existing_id: int):
        super().__init__(message)
        self.existing_id = existing_id


def row_to_incident_dict(row: Tuple, col_names: Optional[List[str]] = None) -> Dict[str, Any]:
    """Convert an incident SQLite row tuple into a backward-compatible API dict."""
    names = col_names or [
        "id",
        "type",
        "severity",
        "description",
        "latitude",
        "longitude",
        "timestamp",
        "status",
    ]
    mapped = {names[i]: row[i] for i in range(min(len(names), len(row)))}
    lat = mapped.get("latitude")
    lng = mapped.get("longitude")
    return {
        "id": mapped.get("id"),
        "incident_uid": mapped.get("incident_uid") or f"RESQ-LEGACY-{mapped.get('id')}",
        "type": mapped.get("type"),
        "severity": mapped.get("severity"),
        "description": mapped.get("description"),
        "lat": lat,
        "lng": lng,
        "latitude": lat,
        "longitude": lng,
        "location_description": mapped.get("location_description") or "",
        "timestamp": mapped.get("timestamp"),
        "status": mapped.get("status") or "ACTIVE",
        "verification_status": mapped.get("verification_status") or "UNVERIFIED",
        "source": mapped.get("source") or "MANUAL",
    }


def _safe_coord(val: Any, min_v: float, max_v: float) -> Optional[float]:
    if val is None or str(val).strip() == "":
        return None
    try:
        parsed = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed) or not (min_v <= parsed <= max_v):
        return None
    return parsed


def _build_incident_data(report: Dict[str, Any]) -> Dict[str, Any]:
    """Convert an AI incident report into the database schema without inventing (0, 0) coordinates."""
    lat = _safe_coord(report.get("latitude"), -90.0, 90.0)
    lng = _safe_coord(report.get("longitude"), -180.0, 180.0)
    if lat == 0.0 and lng == 0.0:
        lat, lng = None, None

    severity = str(report.get("severity", "LOW")).upper()
    if severity not in ALLOWED_SEVERITIES:
        severity = "LOW"

    status = str(report.get("status", "ACTIVE")).upper()
    if status not in ALLOWED_STATUSES:
        status = "ACTIVE"

    return {
        "incident_uid": report.get("incident_id") or _generate_incident_id(),
        "type": str(report.get("incident_type", "Unknown")).upper(),
        "severity": severity,
        "description": (
            f"{report.get('incident_type', 'Incident').title()} "
            f"detected at {report.get('location', 'Unknown')}."
        ),
        "latitude": lat,
        "longitude": lng,
        "location_description": str(report.get("location", "")).strip() or "",
        "status": status,
        "verification_status": "UNVERIFIED",
        "source": "AI",
    }


def create_incident(data: Dict[str, Any], source: str = "MANUAL", check_duplicate: bool = True) -> int:
    """Create a new incident, guard against accidental duplicates, and log creation milestone."""
    inc_type = str(data.get("type", "UNKNOWN")).strip().upper()
    severity = str(data.get("severity", "LOW")).strip().upper()
    if severity not in ALLOWED_SEVERITIES:
        severity = "LOW"

    description = str(data.get("description", "")).strip() or f"{inc_type} reported."

    lat = _safe_coord(data.get("latitude", data.get("lat")), -90.0, 90.0)
    lng = _safe_coord(data.get("longitude", data.get("lng")), -180.0, 180.0)
    if lat == 0.0 and lng == 0.0:
        lat, lng = None, None

    status = str(data.get("status", "ACTIVE")).strip().upper()
    if status not in ALLOWED_STATUSES:
        status = "ACTIVE"

    if check_duplicate:
        dup_id = find_recent_duplicate(inc_type, description, lat, lng, window_seconds=60)
        if dup_id is not None:
            raise DuplicateIncidentError(
                f"Duplicate incident report detected (matches existing Incident #{dup_id}).",
                existing_id=dup_id,
            )

    location_desc = str(data.get("location_description", "")).strip()
    incident_uid = data.get("incident_uid") or _generate_incident_id()

    clean_data = {
        "incident_uid": incident_uid,
        "type": inc_type,
        "severity": severity,
        "description": description,
        "latitude": lat,
        "longitude": lng,
        "location_description": location_desc,
        "status": status,
        "verification_status": "UNVERIFIED",
        "source": source,
    }

    incident_id = save_incident(clean_data)

    create_event(
        incident_id=incident_id,
        event_type="INCIDENT_CREATED",
        description=f"{inc_type} incident ({incident_uid}) reported via {source}.",
        severity=severity,
        created_by=source,
    )

    logger.info("Incident #%s (%s) created via %s.", incident_id, incident_uid, source)
    return incident_id


def create_ai_incident(report: Dict[str, Any]) -> int:
    """Create an incident from an AI report."""
    incident_data = _build_incident_data(report)
    incident_id = create_incident(incident_data, source="AI", check_duplicate=True)
    logger.info("AI created incident %s (%s).", incident_id, incident_data["type"])
    return incident_id


def update_ai_incident(incident_id: int, report: Dict[str, Any]) -> None:
    """Update an AI-generated incident."""
    incident_data = _build_incident_data(report)
    update_incident(incident_id, incident_data)

    create_event(
        incident_id=incident_id,
        event_type="INCIDENT_UPDATED",
        description=f"{incident_data['type']} incident updated by AI.",
        severity=incident_data["severity"],
        created_by="AI",
    )
    logger.info("Incident %s updated by AI.", incident_id)


def update_incident_details(incident_id: int, data: Dict[str, Any], updated_by: str = "OPERATOR") -> Optional[Dict[str, Any]]:
    """Update general incident information with defensive coordinate validation."""
    row = get_incident_by_id(incident_id)
    if not row:
        return None

    col_names = get_incident_column_names()
    current = row_to_incident_dict(row, col_names)

    inc_type = str(data.get("type", current["type"])).strip().upper()
    severity = str(data.get("severity", current["severity"])).strip().upper()
    description = str(data.get("description", current["description"])).strip()
    location_description = str(data.get("location_description", current["location_description"])).strip()

    raw_lat = data.get("latitude", data.get("lat", current["latitude"]))
    raw_lng = data.get("longitude", data.get("lng", current["longitude"]))

    if raw_lat is not None and raw_lng is not None:
        try:
            lat = float(raw_lat)
            lng = float(raw_lng)
            if not (math.isfinite(lat) and math.isfinite(lng)):
                raise ValueError("Coordinates must be finite numbers.")
            if (lat == 0.0 and lng == 0.0) or not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
                raise ValueError("Invalid coordinates: must be non-(0,0) and within valid latitude/longitude ranges.")
        except (TypeError, ValueError) as exc:
            raise ValueError(str(exc)) from exc
    else:
        lat, lng = current["latitude"], current["longitude"]

    update_dict = {
        "type": inc_type,
        "severity": severity if severity in ALLOWED_SEVERITIES else current["severity"],
        "description": description,
        "latitude": lat,
        "longitude": lng,
        "location_description": location_description,
    }
    update_incident(incident_id, update_dict)

    create_event(
        incident_id=incident_id,
        event_type="INCIDENT_UPDATED",
        description="Incident details updated.",
        severity=update_dict["severity"],
        created_by=updated_by,
    )
    return fetch_incident_by_id(incident_id)


def fetch_incidents() -> List[Tuple]:
    """Return all incident raw tuples (legacy compatibility)."""
    return get_incidents()


def fetch_incidents_as_dicts() -> List[Dict[str, Any]]:
    """Return all incidents as normalized dicts including migrated columns."""
    col_names = get_incident_column_names()
    return [row_to_incident_dict(row, col_names) for row in get_incidents()]


def fetch_incident_by_id(incident_id: int) -> Optional[Dict[str, Any]]:
    """Return a single incident dictionary by ID."""
    row = get_incident_by_id(incident_id)
    if not row:
        return None
    return row_to_incident_dict(row, get_incident_column_names())


def fetch_latest_incident() -> Optional[Dict[str, Any]]:
    """Return the latest incident."""
    row = get_latest_incident()
    if row is None:
        return None
    return row_to_incident_dict(row, get_incident_column_names())


def fetch_incident_timeline(incident_id: int) -> List[Dict]:
    """Return the complete event timeline."""
    return get_incident_events(incident_id)


def change_incident_status(
    incident_id: int,
    status: str,
    updated_by: str = "OPERATOR",
    note: str = "",
) -> None:
    """Update incident status with validation, optional audit note, and archival on CLOSED."""
    status = status.strip().upper()
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"Invalid status '{status}'. Must be one of: {', '.join(ALLOWED_STATUSES)}")

    row = get_incident_by_id(incident_id)
    if not row:
        raise ValueError(f"Incident #{incident_id} not found.")

    update_incident_status(incident_id, status)

    clean_note = (note or "").strip()
    event_desc = f"Status transitioned to {status}."
    if clean_note:
        event_desc = f"{event_desc} Note: {clean_note[:400]}"

    create_event(
        incident_id=incident_id,
        event_type="STATUS_CHANGED",
        description=event_desc,
        created_by=updated_by,
    )

    logger.info("Incident %s status changed to %s by %s.", incident_id, status, updated_by)

    if status == "CLOSED":
        archive_incident(incident_id, delete_original=False)


def delete_incident_by_id(incident_id: int) -> bool:
    """Safely archive an incident snapshot first, then delete the active record."""
    row = get_incident_by_id(incident_id)
    if not row:
        return False

    archive_incident(incident_id, delete_original=False)
    deleted = delete_incident(incident_id)
    if deleted:
        logger.info("Incident #%s archived and deleted.", incident_id)
    return deleted


def generate_incident_summary(incident_id: int) -> str:
    """Generate a chronological summary of an incident."""
    events = get_incident_events(incident_id)
    if not events:
        return "No incident events found."

    lines = [
        f"Incident #{incident_id} Summary",
        "-" * 40,
    ]
    lines.extend(
        f"[{event['timestamp']}] {event['event_type']} - {event['description']}"
        for event in events
    )
    return "\n".join(lines)
