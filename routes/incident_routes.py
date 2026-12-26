"""
Incident Routes
Provides full REST API for incident management, timeline tracking, and analytics.
"""

import logging
import math

from flask import Blueprint, jsonify, request, session
from werkzeug.exceptions import HTTPException

from routes.auth import role_required
from services.analytics_service import get_incident_statistics
from services.image_processor import validate_image
from services.incident_service import (
    ALLOWED_STATUSES,
    DuplicateIncidentError,
    change_incident_status,
    create_incident,
    delete_incident_by_id,
    fetch_incident_by_id,
    fetch_incident_timeline,
    fetch_incidents_as_dicts,
    generate_incident_summary,
    update_incident_details,
)
from services.rate_limiter import rate_limit
from services.search_service import search_incidents

logger = logging.getLogger(__name__)

incident_bp = Blueprint("incident", __name__)

_ALLOWED_CLIENT_SOURCES = {"MANUAL", "USER_REPORT", "VISION_AI"}


@incident_bp.route("/api/incidents", methods=["GET"])
def get_incidents():
    """Return all incidents ordered newest first."""
    try:
        incidents = fetch_incidents_as_dicts()
        return jsonify({
            "success": True,
            "count": len(incidents),
            "incidents": incidents,
        }), 200
    except Exception:
        logger.exception("Failed to fetch incidents")
        return jsonify({"success": False, "error": "Unable to retrieve incidents."}), 500


@incident_bp.route("/api/incidents/<int:incident_id>", methods=["GET"])
def get_single_incident(incident_id):
    """Return details for a single incident."""
    try:
        inc = fetch_incident_by_id(incident_id)
        if not inc:
            return jsonify({
                "success": False,
                "error": f"Incident #{incident_id} not found.",
            }), 404

        return jsonify({"success": True, "incident": inc}), 200
    except Exception:
        logger.exception("Failed to fetch incident #%s", incident_id)
        return jsonify({"success": False, "error": "Unable to retrieve incident details."}), 500


@incident_bp.route("/api/incidents", methods=["POST"])
@incident_bp.route("/api/report", methods=["POST"])
@rate_limit(max_requests=30, window_seconds=60)
def add_incident():
    """Create a new user-reported incident (JSON or multipart with optional image validation)."""
    try:
        if request.is_json:
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return jsonify({"success": False, "message": "JSON request body is required."}), 400
            image = None
        else:
            data = request.form.to_dict() if request.form else {}
            image = request.files.get("image")
            if not data:
                return jsonify({"success": False, "message": "Request body is required."}), 400

        inc_type = data.get("type")
        if not inc_type or str(inc_type).strip() == "":
            return jsonify({"success": False, "error": "Incident type is required."}), 400

        # Validate optional attached image without retaining untrusted file on disk
        image_validated = False
        if image and getattr(image, "filename", ""):
            ok, img_res = validate_image(image)
            if not ok:
                return jsonify({"success": False, "error": str(img_res)}), 400
            image_validated = True

        # Validate coordinates: reject Null Island, NaN/Inf, and invalid bounds
        lat = data.get("latitude", data.get("lat"))
        lng = data.get("longitude", data.get("lng"))
        if (lat is not None and str(lat).strip() != "") or (lng is not None and str(lng).strip() != ""):
            try:
                lat_f = float(lat)
                lng_f = float(lng)
                if (
                    not (math.isfinite(lat_f) and math.isfinite(lng_f))
                    or (lat_f == 0.0 and lng_f == 0.0)
                    or not (-90.0 <= lat_f <= 90.0)
                    or not (-180.0 <= lng_f <= 180.0)
                ):
                    return jsonify({
                        "success": False,
                        "error": "Invalid coordinates. Coordinates cannot be (0.0, 0.0) and must be within valid latitude (-90 to 90) and longitude (-180 to 180) ranges.",
                    }), 400
            except (ValueError, TypeError):
                return jsonify({
                    "success": False,
                    "error": "Latitude and longitude must be valid floating point numbers.",
                }), 400

        # Prevent clients from spoofing official/AI/government sources
        raw_source = str(data.get("source", "MANUAL")).strip().upper()
        safe_source = raw_source if raw_source in _ALLOWED_CLIENT_SOURCES else "USER_REPORT"

        incident_id = create_incident(data, source=safe_source)
        created = fetch_incident_by_id(incident_id)

        logger.info("New incident #%s created via %s (image_validated=%s)", incident_id, safe_source, image_validated)

        return jsonify({
            "success": True,
            "message": "Incident logged on ResQ AI. Note: This does NOT dispatch emergency responders — call 112 (India) for urgent emergencies.",
            "official_dispatch": False,
            "image_validated": image_validated,
            "incident_id": incident_id,
            "incident": created,
        }), 201

    except HTTPException:
        raise
    except DuplicateIncidentError as dup_err:
        return jsonify({
            "success": False,
            "error": str(dup_err),
            "existing_incident_id": dup_err.existing_id,
        }), 409
    except Exception:
        logger.exception("Failed to create incident")
        return jsonify({"success": False, "error": "Unable to submit incident report."}), 500


@incident_bp.route("/api/incidents/<int:incident_id>", methods=["PUT"])
@role_required("ADMIN", "DISPATCHER", "RESPONDER")
def update_incident_endpoint(incident_id):
    """Update details of an existing incident."""
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"success": False, "message": "JSON request body is required."}), 400

        operator = session.get("username") or "OPERATOR"
        updated = update_incident_details(incident_id, data, updated_by=operator)
        if not updated:
            return jsonify({"success": False, "error": f"Incident #{incident_id} not found."}), 404

        return jsonify({
            "success": True,
            "message": f"Incident #{incident_id} updated successfully.",
            "incident": updated,
        }), 200

    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except Exception:
        logger.exception("Failed to update incident #%s", incident_id)
        return jsonify({"success": False, "error": "Unable to update incident."}), 500


@incident_bp.route("/api/incidents/<int:incident_id>", methods=["DELETE"])
@role_required("ADMIN", "DISPATCHER")
def delete_incident_endpoint(incident_id):
    """Safely archive and delete an incident."""
    try:
        success = delete_incident_by_id(incident_id)
        if not success:
            return jsonify({"success": False, "error": f"Incident #{incident_id} not found."}), 404

        return jsonify({
            "success": True,
            "message": f"Incident #{incident_id} deleted and archived successfully.",
        }), 200
    except Exception:
        logger.exception("Failed to delete incident #%s", incident_id)
        return jsonify({"success": False, "error": "Unable to delete incident."}), 500


@incident_bp.route("/api/incidents/<int:incident_id>/timeline", methods=["GET"])
def incident_timeline(incident_id):
    """Return incident timeline."""
    try:
        timeline = fetch_incident_timeline(incident_id)
        return jsonify({"success": True, "events": timeline}), 200
    except Exception:
        logger.exception("Failed to fetch timeline for incident #%s", incident_id)
        return jsonify({"success": False, "error": "Unable to retrieve incident timeline."}), 500


@incident_bp.route("/api/incidents/<int:incident_id>/status", methods=["PUT"])
@role_required("ADMIN", "DISPATCHER", "RESPONDER")
def update_status(incident_id):
    """Update incident status with validation, session-derived actor, and optional audit note."""
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"success": False, "message": "JSON request body is required."}), 400

        status = data.get("status")
        if not status:
            return jsonify({"success": False, "message": "Status is required."}), 400

        status_clean = str(status).strip().upper()
        if status_clean not in ALLOWED_STATUSES:
            return jsonify({
                "success": False,
                "message": f"Invalid status '{status}'. Allowed statuses: {', '.join(ALLOWED_STATUSES)}",
            }), 400

        # Always derive actor from authenticated session instead of trusting client JSON
        updated_by = session.get("username") or "OPERATOR"
        note = str(data.get("note") or "").strip()
        change_incident_status(incident_id, status_clean, updated_by=updated_by, note=note)

        return jsonify({
            "success": True,
            "message": f"Incident #{incident_id} status updated to '{status_clean}'.",
        }), 200

    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception:
        logger.exception("Failed to update status for incident #%s", incident_id)
        return jsonify({"success": False, "error": "Unable to update incident status."}), 500


@incident_bp.route("/api/incidents/<int:incident_id>/summary", methods=["GET"])
def incident_summary(incident_id):
    """Generate summary for an incident."""
    try:
        summary = generate_incident_summary(incident_id)
        return jsonify({"success": True, "summary": summary}), 200
    except Exception:
        logger.exception("Failed to generate summary for incident #%s", incident_id)
        return jsonify({"success": False, "error": "Unable to generate incident summary."}), 500


@incident_bp.route("/api/incidents/analytics", methods=["GET"])
def incident_analytics():
    """Return incident analytics."""
    try:
        analytics = get_incident_statistics()
        return jsonify({"success": True, "analytics": analytics}), 200
    except Exception:
        logger.exception("Failed to fetch incident analytics")
        return jsonify({"success": False, "error": "Unable to retrieve incident analytics."}), 500


@incident_bp.route("/api/incidents/search", methods=["GET"])
def search_incidents_api():
    """Search incidents using optional filters."""
    try:
        results = search_incidents(
            status=request.args.get("status"),
            severity=request.args.get("severity"),
            incident_type=request.args.get("type"),
            keyword=request.args.get("keyword"),
        )
        return jsonify({
            "success": True,
            "count": len(results),
            "incidents": results,
        }), 200
    except Exception:
        logger.exception("Incident search failed")
        return jsonify({"success": False, "error": "Unable to search incidents."}), 500


@incident_bp.route("/api/incidents/health", methods=["GET"])
def health():
    """API health check."""
    return jsonify({
        "success": True,
        "service": "Incident Service",
        "status": "Running",
    }), 200
