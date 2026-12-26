"""
search_service.py
-----------------
Incident Search Service

Provides case-insensitive filtering and searching for incident records.
"""

import logging
from typing import Any, Dict, List, Optional

from database.init_db import DB_ERRORS, get_db_connection

logger = logging.getLogger(__name__)


def search_incidents(
    status: Optional[str] = None,
    severity: Optional[str] = None,
    incident_type: Optional[str] = None,
    keyword: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Search incidents using optional filters (parameterized, case-insensitive)."""
    query = ["SELECT *", "FROM incidents", "WHERE 1=1"]
    params: List[Any] = []

    if status:
        query.append("AND UPPER(status) = ?")
        params.append(status.strip().upper())

    if severity:
        query.append("AND UPPER(severity) = ?")
        params.append(severity.strip().upper())

    if incident_type:
        query.append("AND UPPER(type) = ?")
        params.append(incident_type.strip().upper())

    if keyword:
        kw = f"%{keyword.strip().lower()}%"
        query.append("AND (LOWER(COALESCE(description, '')) LIKE ? OR LOWER(COALESCE(type, '')) LIKE ?)")
        params.extend([kw, kw])

    query.append("ORDER BY id DESC")
    sql = "\n".join(query)

    try:
        with get_db_connection(row_factory=True) as conn:
            rows = conn.execute(sql, params).fetchall()
            incidents = []
            for row in rows:
                d = dict(row)
                d.setdefault("lat", d.get("latitude"))
                d.setdefault("lng", d.get("longitude"))
                incidents.append(d)

        logger.info("Incident search returned %d result(s).", len(incidents))
        return incidents
    except DB_ERRORS as exc:
        logger.exception("Incident search failed.")
        raise RuntimeError("Unable to search incidents.") from exc
