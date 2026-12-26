import logging

from flask import Blueprint, request, jsonify
from werkzeug.exceptions import HTTPException

from services.ai_service import ask_ai, clear_memory_context
from services.conversation_memory import resolve_session_id
from services.rate_limiter import rate_limit

# ------------------------------------------------------------------
# Logging Configuration
# ------------------------------------------------------------------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Blueprint
# ------------------------------------------------------------------
ai_bp = Blueprint("ai", __name__)

logger.info("AI Route Loaded Successfully")


# ------------------------------------------------------------------
# AI Chat Endpoint
# ------------------------------------------------------------------
@ai_bp.route("/chat", methods=["POST"])
@rate_limit(max_requests=30, window_seconds=60)
def chat():
    """
    Handles AI chat requests.

    Supports:
    - JSON requests
    - Multipart form-data
    - Optional image uploads
    """

    try:
        logger.info("Received AI chat request")

        # ----------------------------------------------------------
        # Read Request Data
        # ----------------------------------------------------------
        if request.is_json:
            data = request.get_json(silent=True) or {}
            message = (data.get("message") or "").strip()
            raw_lat = data.get("latitude")
            raw_lon = data.get("longitude")
            explicit_sid = data.get("session_id")
        else:
            message = request.form.get("message", "").strip()
            raw_lat = request.form.get("latitude")
            raw_lon = request.form.get("longitude")
            explicit_sid = request.form.get("session_id")

        # Session Resolution
        from services.conversation_memory import resolve_session_id
        session_id = resolve_session_id(explicit_sid)

        # Validate Coordinates
        latitude = None
        longitude = None
        if raw_lat is not None and str(raw_lat).strip() != "":
            try:
                latitude = float(raw_lat)
                if not (-90.0 <= latitude <= 90.0):
                    return jsonify({
                        "success": False,
                        "error": "Latitude must be between -90 and 90 degrees."
                    }), 400
            except (TypeError, ValueError):
                return jsonify({
                    "success": False,
                    "error": "Latitude must be a valid numeric value."
                }), 400

        if raw_lon is not None and str(raw_lon).strip() != "":
            try:
                longitude = float(raw_lon)
                if not (-180.0 <= longitude <= 180.0):
                    return jsonify({
                        "success": False,
                        "error": "Longitude must be between -180 and 180 degrees."
                    }), 400
            except (TypeError, ValueError):
                return jsonify({
                    "success": False,
                    "error": "Longitude must be a valid numeric value."
                }), 400

        image = request.files.get("image")

        logger.info("Content-Type: %s", request.content_type)
        logger.info("Message Length: %d", len(message))
        logger.info("Image Uploaded: %s", image is not None)
        logger.info("Session ID: %s", session_id)

        # ----------------------------------------------------------
        # Validation
        # ----------------------------------------------------------
        if not message and image is None:
            return jsonify({
                "success": False,
                "error": "Please provide a message or an image."
            }), 400

        logger.info(
            "User Location: latitude=%s longitude=%s",
            latitude,
            longitude
        )

        result = ask_ai(
            message=message,
            image=image,
            latitude=latitude,
            longitude=longitude,
            session_id=session_id
        )

        logger.info("AI response generated successfully for session %s", session_id)

        return jsonify({
            "success": True,
            "session_id": session_id,
            **result
        }), 200

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("AI Chat Route Error")

        return jsonify({
            "success": False,
            "error": "Internal server error."
        }), 500


@ai_bp.route("/chat/reset", methods=["POST"])
def reset_chat_session():
    """Clear conversation history and extracted memory state for the caller's session."""
    try:
        data = request.get_json(silent=True) or {}
        explicit_sid = data.get("session_id") or request.form.get("session_id")
        session_id = resolve_session_id(explicit_sid)
        clear_memory_context(session_id=session_id)
        return jsonify({
            "success": True,
            "session_id": session_id,
            "message": "Conversation context reset successfully."
        }), 200
    except Exception:
        logger.exception("Failed to reset AI session")
        return jsonify({"success": False, "error": "Unable to reset conversation session."}), 500