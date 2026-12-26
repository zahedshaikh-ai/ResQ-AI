"""
analytics_service.py
--------------------
Incident Analytics Service for ResQ AI

Provides dashboard statistics and analytics
for disaster incidents.
"""

import logging

from database.init_db import DB_ERRORS, get_db_connection

# ------------------------------------------------------------------
# Configuration
# ------------------------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# Database Helpers
# ------------------------------------------------------------------

def execute_scalar(cursor, query, params=()):
    """
    Execute a query that returns a single value.
    """
    cursor.execute(query, params)
    result = cursor.fetchone()
    return result[0] if result else 0


def execute_distribution(cursor, query):
    """
    Execute a GROUP BY query and return a dictionary.
    """
    cursor.execute(query)
    return {key: value for key, value in cursor.fetchall()}


# ------------------------------------------------------------------
# Analytics Service
# ------------------------------------------------------------------

def get_incident_statistics():
    """
    Generate incident analytics for the dashboard.

    Returns:
        dict: Incident statistics.
    """

    try:
        with get_db_connection(row_factory=False) as conn:
            cursor = conn.cursor()

            stats = {}

            # Combine scalar counts into a single SQL round-trip for low latency over remote DBs
            cursor.execute("""
                SELECT
                    (SELECT COUNT(*) FROM incidents),
                    (SELECT COUNT(*) FROM incidents WHERE UPPER(status) = 'ACTIVE'),
                    (SELECT COUNT(*) FROM incidents WHERE UPPER(status) = 'RESOLVED'),
                    (SELECT COUNT(*) FROM incidents WHERE UPPER(status) = 'CLOSED'),
                    (SELECT COUNT(*) FROM incident_archive),
                    (SELECT COUNT(*) FROM incident_events)
            """)
            counts_row = cursor.fetchone() or (0, 0, 0, 0, 0, 0)
            stats["total_incidents"] = counts_row[0] or 0
            stats["active_incidents"] = counts_row[1] or 0
            stats["resolved_incidents"] = counts_row[2] or 0
            stats["closed_incidents"] = counts_row[3] or 0
            stats["archived_incidents"] = counts_row[4] or 0
            total_events = counts_row[5] or 0

            # Severity & Status distributions
            stats["severity_distribution"] = execute_distribution(
                cursor,
                "SELECT severity, COUNT(*) FROM incidents GROUP BY severity",
            )
            stats["status_distribution"] = execute_distribution(
                cursor,
                "SELECT status, COUNT(*) FROM incidents GROUP BY status",
            )

            stats["total_events"] = total_events
            stats["average_events_per_incident"] = (
                round(total_events / stats["total_incidents"], 2)
                if stats["total_incidents"] > 0
                else 0
            )

            logger.info("Incident analytics generated successfully.")

            return stats

    except DB_ERRORS as e:
        logger.exception("Database error while generating analytics.")
        raise RuntimeError(f"Database Error: {e}") from e

    except Exception as e:
        logger.exception("Unexpected error while generating analytics.")
        raise RuntimeError(f"Analytics Error: {e}") from e