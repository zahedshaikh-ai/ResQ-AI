print("USING AI ROUTE FILE")

from flask import Blueprint, request, jsonify
from services.ai_service import ask_ai
from services.incident_history import get_incident_history

ai_bp = Blueprint("ai", __name__)


@ai_bp.route("/chat", methods=["POST"])
def chat():
    print("\n========== CHAT ROUTE START ==========")

    try:
        print("1. Request received")

        print("FORM DATA:", request.form)
        print("FILES:", request.files)

        image = request.files.get("image")

        if request.is_json:
            data = request.get_json(silent=True) or {}
            message = (data.get("message") or "").strip()
        else:
            message = request.form.get("message", "").strip()

        print("Content-Type:", request.content_type)
        print("Message:", repr(message))
        print("Image:", image)

        print("2. Message:", message)
        print("3. Image:", image)

        print("4. About to call ask_ai()")
        result = ask_ai(message, image)
        print("5. ask_ai() returned successfully")

        return jsonify({
            "success": True,
            **result
        })

    except Exception as e:
        import traceback

        print("\n========== EXCEPTION ==========")
        traceback.print_exc()
        print("===============================\n")

        raise