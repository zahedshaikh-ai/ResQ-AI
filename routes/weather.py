from flask import Blueprint, jsonify

weather_bp = Blueprint("weather", __name__)

@weather_bp.route("/api/weather")
def weather():

    data = {
        "city":"Aurangabad",
        "temperature":31,
        "humidity":68,
        "wind":12,
        "condition":"Cloudy",
        "risk":"Moderate"
    }

    return jsonify(data)