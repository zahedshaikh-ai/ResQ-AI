"""
Shelter Service
Handles all shelter database operations, capacity management, and proximity queries.
"""

import logging
from typing import Any, Dict, List, Optional

from database.init_db import get_db_connection, insert_returning_id
from services.location_service import calculate_distance

logger = logging.getLogger(__name__)


_DEMO_PHONE_SUFFIXES = {
    "9876543210",
    "9876500001", "9876500002", "9876500003", "9876500004",
    "9876500005", "9876500006", "9876500007", "9876500008", "9876500009",
    "1234567890", "0000000000",
}


def _is_demo_phone(phone: Any) -> bool:
    """Detect obvious placeholder/synthetic phone numbers so they are never shown as verified contacts."""
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    if not digits:
        return False
    tail = digits[-10:]
    return tail in _DEMO_PHONE_SUFFIXES or tail.startswith("90000000")


def _annotate_shelter(row_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Attach contact verification metadata without altering stored database records."""
    is_demo = _is_demo_phone(row_dict.get("phone"))
    row_dict["phone_is_demo"] = is_demo
    row_dict["contact_verified"] = False
    if is_demo:
        row_dict["contact_note"] = (
            "Demonstration placeholder number — NOT a verified emergency contact. "
            "Call 112 for emergencies."
        )
    elif row_dict.get("phone"):
        row_dict["contact_note"] = "Unverified listing contact — confirm locally or call 112 for emergencies."
    else:
        row_dict["contact_note"] = "No phone listed — call 112 for emergencies."
    return row_dict


def get_connection():
    """Return SQLite database connection with Row factory and foreign keys enabled."""
    return get_db_connection(row_factory=True)


def get_all_shelters() -> List[Dict[str, Any]]:
    """Return all shelters ordered by name."""
    with get_connection() as connection:
        shelters = connection.execute(
            """
            SELECT *
            FROM shelters
            ORDER BY name
            """
        ).fetchall()
        return [_annotate_shelter(dict(row)) for row in shelters]


def get_shelter(shelter_id: int) -> Optional[Dict[str, Any]]:
    """Return one shelter by ID."""
    with get_connection() as connection:
        shelter = connection.execute(
            """
            SELECT *
            FROM shelters
            WHERE id = ?
            """,
            (shelter_id,)
        ).fetchone()
        return _annotate_shelter(dict(shelter)) if shelter else None


def get_open_shelters() -> List[Dict[str, Any]]:
    """Return all open shelters ordered by available beds descending."""
    with get_connection() as connection:
        shelters = connection.execute(
            """
            SELECT *
            FROM shelters
            WHERE status = 'OPEN'
            ORDER BY available DESC
            """
        ).fetchall()
        return [_annotate_shelter(dict(row)) for row in shelters]


def get_shelter_statistics() -> Dict[str, Any]:
    """Return aggregated shelter statistics."""
    with get_connection() as connection:
        total = connection.execute("SELECT COUNT(*) FROM shelters").fetchone()[0] or 0
        open_count = connection.execute("SELECT COUNT(*) FROM shelters WHERE status = 'OPEN'").fetchone()[0] or 0
        full_count = connection.execute("SELECT COUNT(*) FROM shelters WHERE status = 'FULL'").fetchone()[0] or 0
        closed_count = connection.execute("SELECT COUNT(*) FROM shelters WHERE status = 'CLOSED'").fetchone()[0] or 0
        available_beds = connection.execute("SELECT SUM(available) FROM shelters WHERE status = 'OPEN'").fetchone()[0] or 0
        total_capacity = connection.execute("SELECT SUM(capacity) FROM shelters").fetchone()[0] or 0
        total_occupied = connection.execute("SELECT SUM(occupied) FROM shelters").fetchone()[0] or 0
        medical_count = connection.execute("SELECT COUNT(*) FROM shelters WHERE medical = 1").fetchone()[0] or 0

        occupancy_rate = round((total_occupied / total_capacity * 100), 1) if total_capacity > 0 else 0.0

        return {
            "total": total,
            "open": open_count,
            "full": full_count,
            "closed": closed_count,
            "available_beds": available_beds,
            "total_capacity": total_capacity,
            "total_occupied": total_occupied,
            "occupancy_rate": occupancy_rate,
            "medical": medical_count,
        }


def get_available_beds() -> int:
    """Return total available beds across open shelters."""
    with get_connection() as connection:
        beds = connection.execute(
            """
            SELECT SUM(available)
            FROM shelters
            WHERE status = 'OPEN'
            """
        ).fetchone()[0]
        return beds or 0


def create_shelter(data: Dict[str, Any]) -> int:
    """
    Create a new shelter record.
    Validates limits and auto-computes available beds and status.
    """
    name = str(data.get("name", "")).strip()
    if not name:
        raise ValueError("Shelter name is required.")

    try:
        latitude = float(data["latitude"])
        longitude = float(data["longitude"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Valid latitude and longitude are required.")
    if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
        raise ValueError("Coordinates must be within valid latitude (-90 to 90) and longitude (-180 to 180) ranges.")

    capacity = int(data.get("capacity", 100))
    if capacity <= 0:
        raise ValueError("Capacity must be greater than zero.")

    occupied = int(data.get("occupied", 0))
    if occupied < 0:
        raise ValueError("Occupied beds cannot be negative.")
    if occupied > capacity:
        raise ValueError("Occupied beds cannot exceed total capacity.")

    available = capacity - occupied
    raw_status = str(data.get("status", "")).strip().upper()
    if raw_status in ("OPEN", "FULL", "CLOSED"):
        status = raw_status
    else:
        status = "FULL" if available == 0 else "OPEN"

    with get_connection() as connection:
        cursor = connection.cursor()
        new_id = insert_returning_id(
            cursor,
            connection,
            """
            INSERT INTO shelters (
                name, latitude, longitude, address,
                capacity, occupied, available,
                medical, food, water, electricity, internet,
                status, phone
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                latitude,
                longitude,
                data.get("address", ""),
                capacity,
                occupied,
                available,
                1 if data.get("medical") else 0,
                1 if data.get("food") else 0,
                1 if data.get("water") else 0,
                1 if data.get("electricity") else 0,
                1 if data.get("internet") else 0,
                status,
                data.get("phone", ""),
            ),
        )
        connection.commit()
        return new_id


def update_shelter(shelter_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Update general shelter details."""
    current = get_shelter(shelter_id)
    if not current:
        return None

    name = str(data.get("name", current["name"])).strip()
    if not name:
        raise ValueError("Shelter name is required.")
    latitude = float(data.get("latitude", current["latitude"]))
    longitude = float(data.get("longitude", current["longitude"]))
    if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
        raise ValueError("Coordinates must be within valid latitude (-90 to 90) and longitude (-180 to 180) ranges.")
    address = data.get("address", current["address"])
    phone = data.get("phone", current["phone"])
    capacity = int(data.get("capacity", current["capacity"]))
    occupied = int(data.get("occupied", current["occupied"]))

    if capacity <= 0:
        raise ValueError("Capacity must be greater than zero.")
    if occupied < 0:
        raise ValueError("Occupied beds cannot be negative.")
    if occupied > capacity:
        raise ValueError("Occupied beds cannot exceed total capacity.")

    available = capacity - occupied
    status = data.get("status", current["status"]).upper()
    if status not in ("OPEN", "FULL", "CLOSED"):
        status = "FULL" if available == 0 else "OPEN"

    medical = 1 if data.get("medical", current["medical"]) else 0
    food = 1 if data.get("food", current["food"]) else 0
    water = 1 if data.get("water", current["water"]) else 0
    electricity = 1 if data.get("electricity", current["electricity"]) else 0
    internet = 1 if data.get("internet", current["internet"]) else 0

    with get_connection() as connection:
        connection.execute(
            """
            UPDATE shelters
            SET name = ?, latitude = ?, longitude = ?, address = ?,
                capacity = ?, occupied = ?, available = ?,
                medical = ?, food = ?, water = ?, electricity = ?, internet = ?,
                status = ?, phone = ?
            WHERE id = ?
            """,
            (
                name, latitude, longitude, address,
                capacity, occupied, available,
                medical, food, water, electricity, internet,
                status, phone, shelter_id
            )
        )
        connection.commit()

    return get_shelter(shelter_id)


def update_shelter_capacity(
    shelter_id: int,
    occupied: Optional[int] = None,
    capacity: Optional[int] = None,
    status_override: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Specifically update capacity, occupied counts, and optionally status.
    Ensures data integrity (occupied <= capacity) and auto-toggles OPEN/FULL status.
    """
    current = get_shelter(shelter_id)
    if not current:
        return None

    new_capacity = int(capacity) if capacity is not None else current["capacity"]
    new_occupied = int(occupied) if occupied is not None else current["occupied"]

    if new_capacity <= 0:
        raise ValueError("Capacity must be greater than zero.")
    if new_occupied < 0:
        raise ValueError("Occupied beds cannot be negative.")
    if new_occupied > new_capacity:
        raise ValueError("Occupied beds cannot exceed total capacity.")

    new_available = new_capacity - new_occupied
    raw_override = str(status_override).strip().upper() if status_override else ""
    if raw_override in ("OPEN", "FULL", "CLOSED"):
        status = raw_override
        if status == "OPEN" and new_available == 0:
            status = "FULL"
    else:
        status = current["status"]
        if status != "CLOSED":
            status = "FULL" if new_available == 0 else "OPEN"

    with get_connection() as connection:
        connection.execute(
            """
            UPDATE shelters
            SET capacity = ?, occupied = ?, available = ?, status = ?
            WHERE id = ?
            """,
            (new_capacity, new_occupied, new_available, status, shelter_id)
        )
        connection.commit()

    return get_shelter(shelter_id)


def delete_shelter(shelter_id: int) -> bool:
    """Delete a shelter record by ID."""
    with get_connection() as connection:
        cursor = connection.cursor()
        cursor.execute("DELETE FROM shelters WHERE id = ?", (shelter_id,))
        connection.commit()
        return cursor.rowcount > 0


def find_nearest_shelter(latitude: float, longitude: float) -> Optional[Dict[str, Any]]:
    """Find the nearest open shelter with available beds."""
    shelters = get_open_shelters()
    if not shelters:
        # Fallback to all shelters if none are currently open
        shelters = get_all_shelters()

    nearest = None
    shortest_distance = float("inf")

    for shelter in shelters:
        distance = calculate_distance(
            latitude,
            longitude,
            shelter["latitude"],
            shelter["longitude"]
        )

        if distance < shortest_distance:
            shortest_distance = distance
            nearest = shelter.copy()
            nearest["distance"] = distance
            nearest["distance_km"] = distance

    return nearest


def get_shelters_sorted_by_distance(latitude: float, longitude: float) -> List[Dict[str, Any]]:
    """Return all shelters annotated with distance from given coordinates, sorted ascending."""
    shelters = get_all_shelters()
    for shelter in shelters:
        dist = calculate_distance(
            latitude,
            longitude,
            shelter["latitude"],
            shelter["longitude"],
        )
        shelter["distance"] = dist
        shelter["distance_km"] = dist
    return sorted(shelters, key=lambda s: s["distance"])
