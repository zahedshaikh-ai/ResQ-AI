from flask import Blueprint, jsonify, request
from services.incident_service import (
    create_incident,
    fetch_incidents,
    fetch_incident_timeline,
    change_incident_status,
    generate_incident_summary
)
from services.analytics_service import get_incident_statistics
from services.search_service import search_incidents

incident_bp = Blueprint("incident", __name__)

# Get all incidents
@incident_bp.route("/api/incidents", methods=["GET"])
def get_incidents():

    rows = fetch_incidents()

    data = []

    for row in rows:

        data.append({

            "id":          row[0],
            "type":        row[1],
            "severity":    row[2],
            "description": row[3],
            "lat":         row[4],
            "lng":         row[5],
            "timestamp":   row[6],
            "status":      row[7] if len(row) > 7 else "ACTIVE"

        })

    return jsonify(data)


# Create a new incident
@incident_bp.route("/api/incidents", methods=["POST"])
def add_incident():

    data = request.json

    create_incident(data)

    return jsonify({

        "success": True,
        "message": "Incident Added Successfully"

    })

@incident_bp.route("/api/incidents/<int:incident_id>/timeline", methods=["GET"])
def incident_timeline(incident_id):
    """
    Return the full event timeline for an incident.
    """
    return {
        "success": True,
        "events": fetch_incident_timeline(incident_id)
    }, 200

@incident_bp.route("/api/incidents/<int:incident_id>/status", methods=["PUT"])
def update_status(incident_id):
    """
    Update incident status.
    """

    data = request.get_json()

    status = data.get("status")

    if not status:
        return {
            "success": False,
            "message": "Status is required."
        }, 400

    change_incident_status(incident_id, status)

    return {
        "success": True,
        "message": f"Incident status updated to {status}."
    }, 200

@incident_bp.route("/api/incidents/<int:incident_id>/summary", methods=["GET"])
def incident_summary(incident_id):
    """
    Return the final incident summary.
    """

    summary = generate_incident_summary(incident_id)

    return jsonify({
        "success": True,
        "summary": summary
    })

@incident_bp.route("/api/incidents/analytics", methods=["GET"])
def incident_analytics():
    """
    Returns incident analytics.
    """

    try:
        analytics = get_incident_statistics()

        return jsonify({
            "success": True,
            "analytics": analytics
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@incident_bp.route("/api/incidents/search", methods=["GET"])
def search_incidents_api():
    """
    Search incidents using optional filters:
    - status
    - severity
    - type
    - keyword
    """

    try:
        status = request.args.get("status")
        severity = request.args.get("severity")
        incident_type = request.args.get("type")
        keyword = request.args.get("keyword")

        results = search_incidents(
            status=status,
            severity=severity,
            incident_type=incident_type,
            keyword=keyword
        )

        return jsonify({
            "success": True,
            "count": len(results),
            "incidents": results
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500