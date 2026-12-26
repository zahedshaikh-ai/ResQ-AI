"""
Environmental Health Intelligence
Provides health classifications and safety recommendations.
"""


def get_feels_like_status(feels_like: float):

    if feels_like >= 45:
        return {
            "status": "Extreme Heat",
            "advice": "🔥 Avoid outdoor activities. Stay hydrated."
        }

    if feels_like >= 35:
        return {
            "status": "Very Hot",
            "advice": "☀️ Drink plenty of water."
        }

    if feels_like >= 28:
        return {
            "status": "Warm",
            "advice": "🙂 Stay hydrated during outdoor activities."
        }

    if feels_like >= 18:
        return {
            "status": "Comfortable",
            "advice": "✅ Comfortable weather."
        }

    if feels_like >= 10:
        return {
            "status": "Cool",
            "advice": "🧥 Consider wearing a light jacket."
        }

    return {
        "status": "Cold",
        "advice": "❄️ Wear warm clothing."
    }


def get_humidity_status(humidity: int):

    if humidity >= 85:
        return {
            "status": "Very High",
            "advice": "💧 High humidity may cause discomfort."
        }

    if humidity >= 70:
        return {
            "status": "High",
            "advice": "🙂 Humid conditions."
        }

    if humidity >= 40:
        return {
            "status": "Comfortable",
            "advice": "✅ Comfortable humidity."
        }

    return {
        "status": "Low",
        "advice": "💨 Air may feel dry."
    }


def get_pressure_status(pressure: int):

    if pressure < 980:
        return {
            "status": "Storm Risk",
            "advice": "⚠️ Low pressure may indicate severe weather."
        }

    if pressure <= 1020:
        return {
            "status": "Normal",
            "advice": "✅ Stable atmospheric pressure."
        }

    return {
        "status": "High",
        "advice": "☀️ Generally stable weather."
    }


def get_visibility_status(visibility: float):

    if visibility < 1:
        return {
            "status": "Dangerous",
            "advice": "🌫 Extremely poor visibility."
        }

    if visibility < 5:
        return {
            "status": "Poor",
            "advice": "🚗 Drive carefully."
        }

    if visibility < 8:
        return {
            "status": "Moderate",
            "advice": "⚠ Reduced visibility."
        }

    return {
        "status": "Excellent",
        "advice": "✅ Visibility is good."
    }