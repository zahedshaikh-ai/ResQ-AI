import logging
from datetime import datetime, timezone

from flask import Blueprint, jsonify, render_template, request

from database.init_db import get_backend_name, get_db_connection
from services.emergency_data import (
    EDUCATIONAL_DISCLAIMER,
    FIRST_AID_ESSENTIALS,
    get_all_guidance,
    get_emergency_contacts,
    get_guidance_for_topic,
)

logger = logging.getLogger(__name__)

home_bp = Blueprint("home", __name__)

logger.info("Home Routes Loaded")


@home_bp.route("/", methods=["GET"])
def home():
    """Render the landing page."""
    return render_template("index.html")


@home_bp.route("/dashboard", methods=["GET"])
def dashboard():
    """Render the ResQ AI Command Center dashboard."""
    return render_template("dashboard.html")


@home_bp.route("/emergency", methods=["GET"])
def emergency_contacts_page():
    """Render offline-accessible Emergency Contacts Directory."""
    region = request.args.get("region", "IN")
    directory = get_emergency_contacts(region)
    return render_template("emergency.html", directory=directory)


@home_bp.route("/safety", methods=["GET"])
def safety_guidelines_page():
    """Render offline-accessible Disaster Preparedness & First-Aid Guidance."""
    guidance = get_all_guidance()
    return render_template("safety.html", guidance=guidance)


@home_bp.route("/about", methods=["GET"])
def about_page():
    """Render platform overview, data sources, and limitations page."""
    return render_template("about.html", disclaimer=EDUCATIONAL_DISCLAIMER)


@home_bp.route("/privacy", methods=["GET"])
def privacy_page():
    """Render Privacy Policy & Data Handling page."""
    return render_template("privacy.html")


@home_bp.route("/api/emergency/contacts", methods=["GET"])
def api_emergency_contacts():
    """Return verified emergency helpline numbers (works offline without AI API)."""
    region = request.args.get("region", "IN")
    return jsonify({"success": True, **get_emergency_contacts(region)}), 200


@home_bp.route("/api/emergency/guidance", methods=["GET"])
def api_emergency_guidance():
    """Return evidence-based disaster guidance & first-aid checklists (works offline)."""
    topic = request.args.get("topic")
    if topic:
        return jsonify({"success": True, "guidance": get_guidance_for_topic(topic)}), 200
    return jsonify({"success": True, **get_all_guidance(), "first_aid_count": len(FIRST_AID_ESSENTIALS)}), 200


@home_bp.route("/health", methods=["GET"])
@home_bp.route("/api/health", methods=["GET"])
def health_check():
    """Production health check verifying database connectivity."""
    try:
        with get_db_connection() as conn:
            conn.execute("SELECT 1").fetchone()
        return jsonify({
            "status": "healthy",
            "database": "connected",
            "database_backend": get_backend_name(),
            "version": "1.3.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }), 200
    except Exception:
        logger.exception("Health check failed")
        return jsonify({
            "status": "unhealthy",
            "database": "disconnected",
        }), 503
