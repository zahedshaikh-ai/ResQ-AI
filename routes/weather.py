import logging
import math

from flask import Blueprint, jsonify, request

from ml.predict import predict_disaster_risk
from services.aqi_service import get_air_quality
from services.disaster_service import get_external_disaster_events
from services.uv_service import get_uv_index
from services.weather_service import get_forecast, get_weather

logger = logging.getLogger(__name__)

weather_bp = Blueprint("weather", __name__)

DEFAULT_LATITUDE = 19.8762
DEFAULT_LONGITUDE = 75.3433


def _parse_coordinates(req):
    """Safely extract and validate latitude and longitude query parameters."""
    lat = req.args.get("lat")
    lon = req.args.get("lon")
    is_default = lat is None and lon is None

    try:
        latitude = float(lat) if lat is not None else DEFAULT_LATITUDE
        longitude = float(lon) if lon is not None else DEFAULT_LONGITUDE
        if not (math.isfinite(latitude) and math.isfinite(longitude)):
            return None, None, "Latitude and longitude must be finite numbers.", False
        if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
            return None, None, "Invalid latitude or longitude coordinates.", False
        return latitude, longitude, None, is_default
    except (ValueError, TypeError):
        return None, None, "Latitude and longitude must be valid numbers.", False


def _uv_level_from_index(uv: float) -> tuple[str, str]:
    if uv <= 2:
        return "Low", "Minimal protection required."
    if uv <= 5:
        return "Moderate", "Wear sunglasses and use sunscreen."
    if uv <= 7:
        return "High", "Reduce midday sun exposure."
    if uv <= 10:
        return "Very High", "Avoid direct sunlight during peak hours."
    return "Extreme", "Stay indoors when possible and wear full protection."


@weather_bp.route("/api/weather", methods=["GET"])
def weather():
    """
    Fetch current weather, air quality index, and UV data.
    Uses OpenWeatherMap when configured, falling back automatically to free Open-Meteo.
    """
    latitude, longitude, error_msg, is_default = _parse_coordinates(request)
    if error_msg:
        return jsonify({"success": False, "message": error_msg}), 400

    try:
        weather_data = get_weather(latitude, longitude)
        aqi_data = get_air_quality(latitude, longitude)
        uv_data = get_uv_index(latitude, longitude)

        # Populate free UV reading from Open-Meteo when OpenWeather OneCall 3.0 is unavailable
        if (not uv_data or not uv_data.get("available")) and weather_data and weather_data.get("uv_index") is not None:
            uv_val = float(weather_data["uv_index"])
            level, advice = _uv_level_from_index(uv_val)
            uv_data = {
                "available": True,
                "uv_index": round(uv_val, 1),
                "uv_level": level,
                "uv_advice": advice,
                "source": weather_data.get("source", "Open-Meteo"),
            }

        return jsonify({
            "success": True,
            "weather": weather_data,
            "air_quality": aqi_data,
            "uv": uv_data,
            "is_default_location": is_default,
        }), 200

    except Exception:
        logger.exception("Unexpected error in /api/weather route")
        return jsonify({
            "success": False,
            "message": "Internal error retrieving environmental data.",
        }), 500


@weather_bp.route("/api/weather/forecast", methods=["GET"])
def forecast():
    """Fetch 5-day multi-day weather forecast."""
    latitude, longitude, error_msg, is_default = _parse_coordinates(request)
    if error_msg:
        return jsonify({"success": False, "message": error_msg}), 400

    try:
        forecast_data = get_forecast(latitude, longitude)
        source = forecast_data[0].get("source") if forecast_data else None
        return jsonify({
            "success": True,
            "forecast": forecast_data,
            "count": len(forecast_data),
            "source": source,
            "is_default_location": is_default,
        }), 200
    except Exception:
        logger.exception("Unexpected error in /api/weather/forecast route")
        return jsonify({
            "success": False,
            "forecast": [],
            "message": "Unable to retrieve weather forecast.",
        }), 500


@weather_bp.route("/api/disasters/events", methods=["GET"])
@weather_bp.route("/api/weather/events", methods=["GET"])
def external_disaster_events():
    """Return live verified global disaster events from USGS & NASA EONET."""
    category = request.args.get("category")
    raw_limit = request.args.get("limit", "50")
    try:
        limit = max(1, min(int(raw_limit), 100))
    except (TypeError, ValueError):
        return jsonify({"success": False, "message": "limit must be an integer."}), 400

    try:
        payload = get_external_disaster_events(category=category, limit=limit)
        return jsonify({"success": True, **payload}), 200
    except Exception:
        logger.exception("Unexpected error in /api/disasters/events route")
        return jsonify({
            "success": False,
            "available": False,
            "events": [],
            "message": "Unable to retrieve external disaster feeds.",
        }), 500


@weather_bp.route("/api/weather/risk-prediction", methods=["GET"])
@weather_bp.route("/api/ml/predict-risk", methods=["GET", "POST"])
def risk_prediction():
    """Predict disaster risk from current weather or user-supplied parameters."""
    if request.method == "POST" and request.is_json:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"success": False, "message": "JSON object body is required."}), 400
        for key in ("temperature", "humidity", "wind", "wind_speed", "clouds", "cloud_cover", "pressure", "aqi"):
            if key in data and data[key] is not None:
                try:
                    val = float(data[key])
                    if not math.isfinite(val):
                        return jsonify({"success": False, "message": f"Invalid numeric value for '{key}'."}), 400
                except (TypeError, ValueError):
                    return jsonify({"success": False, "message": f"'{key}' must be a valid number."}), 400
        prediction = predict_disaster_risk(data)
        return jsonify(prediction), 200

    latitude, longitude, error_msg, _ = _parse_coordinates(request)
    if error_msg:
        return jsonify({"success": False, "message": error_msg}), 400

    try:
        w_data = get_weather(latitude, longitude)
        aqi_data = get_air_quality(latitude, longitude)

        if not w_data or not w_data.get("available"):
            return jsonify({
                "success": True,
                "available": False,
                "risk_level": "UNKNOWN",
                "confidence": 0.0,
                "probabilities": {},
                "contributing_factors": [
                    w_data.get("error", "Live atmospheric observations are currently unavailable.")
                    if w_data
                    else "Live atmospheric observations unavailable."
                ],
                "recommendations": [
                    "Monitor local emergency broadcasts until automated telemetry reconnects."
                ],
                "disclaimer": "ML disaster risk cannot be evaluated while weather observations are offline.",
            }), 200

        aqi_live = bool(aqi_data and aqi_data.get("available"))
        aqi_raw = aqi_data.get("aqi") if aqi_live else 50.0
        # OpenWeather AQI is 1-5 scale; map cleanly to 0-500 EPA scale proxy for trained model
        aqi_scaled = {1: 35.0, 2: 85.0, 3: 150.0, 4: 240.0, 5: 380.0}.get(aqi_raw, float(aqi_raw or 50.0))

        features = {
            "temperature": w_data.get("temperature"),
            "humidity": w_data.get("humidity"),
            "wind_speed": w_data.get("wind"),
            "cloud_cover": w_data.get("clouds"),
            "pressure": w_data.get("pressure"),
            "aqi": aqi_scaled,
        }

        prediction = predict_disaster_risk(features)
        prediction["weather_source"] = w_data.get("source")
        prediction["aqi_live"] = aqi_live
        return jsonify(prediction), 200
    except Exception:
        logger.exception("Unexpected error in /api/weather/risk-prediction route")
        return jsonify({
            "success": False,
            "available": False,
            "risk_level": "UNKNOWN",
            "confidence": 0.0,
            "message": "Unable to evaluate disaster risk.",
        }), 500
