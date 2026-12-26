import io
import logging
import os
import re
import sys

# Force UTF-8 output so emoji/unicode in logs don't raise
# UnicodeEncodeError on Windows consoles that default to cp1252.
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "buffer"):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from flask import Flask, jsonify, render_template, request, session
from werkzeug.exceptions import RequestEntityTooLarge

from config import Config
from database.init_db import init_database


class SecretRedactionFilter(logging.Filter):
    """Prevents API keys and sensitive query parameters from appearing in log output."""

    _QUERY_SECRET_RE = re.compile(
        r"(appid|api_key|apikey|x-goog-api-key|key|token)=([^&\s'\"]+)",
        re.IGNORECASE,
    )
    _PG_URL_PASS_RE = re.compile(
        r"(postgres(?:ql)?://[^:\s/@]+:)([^@\s]+)(@)",
        re.IGNORECASE,
    )
    _GOOGLE_KEY_RE = re.compile(r"AIza[0-9A-Za-z_\-]{20,}")

    def _scrub(self, text: str) -> str:
        scrubbed = self._QUERY_SECRET_RE.sub(r"\1=***", text)
        scrubbed = self._PG_URL_PASS_RE.sub(r"\1***\3", scrubbed)
        scrubbed = self._GOOGLE_KEY_RE.sub("***REDACTED***", scrubbed)
        for secret in (Config.GEMINI_API_KEY, Config.OPENWEATHER_API_KEY, Config.DATABASE_URL):
            if secret and len(secret) >= 8 and secret in scrubbed:
                scrubbed = scrubbed.replace(secret, "***REDACTED***")
        return scrubbed

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            formatted = record.getMessage()
            scrubbed = self._scrub(formatted)
            if scrubbed != formatted:
                record.msg = scrubbed
                record.args = ()
        except Exception:
            pass
        return True


def _configure_logging() -> None:
    level = getattr(logging, Config.LOG_LEVEL, logging.INFO)
    root = logging.getLogger()
    root.setLevel(level)
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )
        root.addHandler(handler)
    redactor = SecretRedactionFilter()
    for handler in root.handlers:
        if not any(isinstance(f, SecretRedactionFilter) for f in handler.filters):
            handler.addFilter(redactor)


_configure_logging()
logger = logging.getLogger(__name__)

from routes.home import home_bp
from routes.weather import weather_bp
from routes.incident_routes import incident_bp
from routes.ai import ai_bp
from routes.shelter import shelter_bp
from routes.auth import auth_bp, generate_csrf_token, validate_csrf_request

app = Flask(__name__)
app.config.from_object(Config)

# Ensure fresh SQLite container boots have tables created without hitting remote PostgreSQL at import
if not Config.DATABASE_URL and not os.path.exists(Config.DB_PATH):
    try:
        init_database(Config.DB_PATH)
    except Exception as exc:
        logger.warning("Automatic initial database setup skipped: %s", exc)

app.register_blueprint(home_bp)
app.register_blueprint(weather_bp)
app.register_blueprint(incident_bp)
app.register_blueprint(ai_bp, url_prefix="/api")
app.register_blueprint(shelter_bp)
app.register_blueprint(auth_bp)

# Content Security Policy permitting required map, font, and markdown CDN origins
_CSP_POLICY = "; ".join([
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline' https://unpkg.com https://cdn.jsdelivr.net",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com",
    "font-src 'self' https://fonts.gstatic.com data:",
    "img-src 'self' data: blob: https://tile.openstreetmap.org https://*.tile.openstreetmap.org https://tilecache.rainviewer.com https://unpkg.com",
    "connect-src 'self' https://api.rainviewer.com https://nominatim.openstreetmap.org https://api.open-meteo.com https://earthquake.usgs.gov https://eonet.gsfc.nasa.gov",
    "frame-ancestors 'self'",
    "base-uri 'self'",
    "form-action 'self'",
])


@app.context_processor
def inject_csrf():
    return dict(csrf_token=generate_csrf_token)


@app.before_request
def enforce_csrf_protection():
    if not app.config.get("CSRF_ENABLED", True):
        return None
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        # If the caller holds a session with a CSRF token (browser or logged-in user), require matching token
        if "csrf_token" in session:
            if not validate_csrf_request():
                if request.is_json or request.path.startswith("/api/"):
                    return jsonify({"success": False, "error": "Invalid or missing CSRF token."}), 403
                return "<h3>Forbidden: Invalid or missing CSRF token.</h3>", 403
    return None


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
    response.headers.setdefault("Content-Security-Policy", _CSP_POLICY)

    if request.is_secure or request.headers.get("X-Forwarded-Proto", "").lower() == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    # Explicit opt-in CORS allowlist (default: same-origin only)
    origin = request.headers.get("Origin")
    allowed_origins = app.config.get("CORS_ALLOWED_ORIGINS") or []
    if origin and origin in allowed_origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-CSRFToken, X-Session-ID"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Credentials"] = "true"

    # Caching discipline
    if request.path.startswith("/api/auth/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "public, max-age=3600")

    return response


@app.errorhandler(404)
def not_found_error(error):
    if request.path.startswith("/api/"):
        return jsonify({"success": False, "error": "Resource not found"}), 404
    return render_template("404.html"), 404


@app.errorhandler(RequestEntityTooLarge)
@app.errorhandler(413)
def payload_too_large(error):
    if request.path.startswith("/api/"):
        return jsonify({
            "success": False,
            "error": "Upload payload exceeds the maximum allowed size.",
        }), 413
    return "<h3>Payload Too Large</h3>", 413


@app.errorhandler(500)
def internal_error(error):
    logger.exception("Unhandled internal server error on %s", request.path)
    if request.path.startswith("/api/"):
        return jsonify({"success": False, "error": "Internal server error"}), 500
    return "<h3>Internal Server Error</h3>", 500


if __name__ == "__main__":
    try:
        init_database(Config.DB_PATH)
    except Exception as exc:
        logger.warning("Startup database migration warning: %s", exc)
    logger.info("Registered routes: %d", sum(1 for _ in app.url_map.iter_rules()))
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
