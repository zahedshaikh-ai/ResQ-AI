"""
archive_service.py
------------------
Incident Archive Service

Moves completed incidents into the archive database for historical records and analytics.
Prevents duplicate archival and supports transactional cleanup.
"""

import logging
import sqlite3

from database.init_db import get_db_connection

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def archive_incident(incident_id: int, delete_original: bool = False) -> bool:
    """
    Archive an incident.

    Args:
        incident_id (int): ID of the incident.
        delete_original (bool): If True, removes from incidents table after archiving.

    Returns:
        bool: True if archived successfully, False if incident not found.
    """
    try:
        with get_db_connection(row_factory=False) as conn:
            cursor = conn.cursor()

            # Prevent duplicate archival
            cursor.execute(
                "SELECT id FROM incident_archive WHERE original_incident_id = ?",
                (incident_id,)
            )
            existing = cursor.fetchone()

            cursor.execute(
                """
                SELECT id, type, severity, status, description
                FROM incidents
                WHERE id = ?
                """,
                (incident_id,),
            )
            incident = cursor.fetchone()

            if incident is None:
                if existing:
                    return True  # Already archived
                logger.warning("Archive failed. Incident %s not found.", incident_id)
                return False

            if not existing:
                cursor.execute(
                    """
                    INSERT INTO incident_archive (
                        original_incident_id,
                        incident_type,
                        severity,
                        status,
                        description
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    incident,
                )

            if delete_original:
                cursor.execute("DELETE FROM incidents WHERE id = ?", (incident_id,))

            conn.commit()
            logger.info("Incident %s archived successfully (deleted_original=%s).", incident_id, delete_original)
            return True

    except Exception as e:
        logger.exception("Unexpected error while archiving incident: %s", e)
        raise RuntimeError(f"Archive Error: {e}") from e
