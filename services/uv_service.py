"""
UV Index Service
Fetches UV Index from OpenWeather One Call API with defensive subscription handling
and TTL caching (including negative-caching 401/403 so free-tier keys do not repeat
failing OneCall 3.0 requests on every weather call).
"""

import logging
import time
from typing import Any, Dict, Tuple

import requests

from config import Config
from services.weather_service import sanitize_error

logger = logging.getLogger(__name__)

UV_URL = "https://api.openweathermap.org/data/3.0/onecall"

_UV_CACHE: Dict[Tuple[float, float], Tuple[float, Dict[str, Any]]] = {}
_SUBSCRIPTION_BLOCKED_UNTIL: float = 0.0
CACHE_TTL_SECONDS = 600          # 10 minutes for valid UV data
SUBSCRIPTION_CACHE_TTL = 21600   # 6 hours for 401/403 paid-plan unavailable status


def clear_uv_cache() -> None:
    """Reset UV data cache and subscription block flag (used in tests)."""
    global _SUBSCRIPTION_BLOCKED_UNTIL
    _UV_CACHE.clear()
    _SUBSCRIPTION_BLOCKED_UNTIL = 0.0


def _unavailable_response(advice: str) -> Dict[str, Any]:
    return {
        "available": False,
        "uv_index": None,
        "uv_level": "Unavailable",
        "uv_advice": advice,
    }


def get_uv_index(latitude: float, longitude: float) -> Dict[str, Any]:
    """
    Fetch UV Index and return safety guidance.
    Caches both successful readings and 401/403 OneCall subscription errors.
    """
    global _SUBSCRIPTION_BLOCKED_UNTIL

    if not Config.OPENWEATHER_API_KEY:
        return _unavailable_response("UV data requires OpenWeatherMap API key.")

    now = time.time()
    if now < _SUBSCRIPTION_BLOCKED_UNTIL:
        return _unavailable_response("UV Index requires an active OpenWeather OneCall 3.0 subscription.")

    cache_key = (round(float(latitude), 2), round(float(longitude), 2))
    if cache_key in _UV_CACHE:
        cached_time, cached_data = _UV_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_data

    params = {
        "lat": latitude,
        "lon": longitude,
        "appid": Config.OPENWEATHER_API_KEY,
        "exclude": "minutely,hourly,daily,alerts",
        "units": "metric",
    }

    try:
        response = requests.get(UV_URL, params=params, timeout=5)
        if response.status_code in (401, 403):
            logger.info(
                "UV OneCall 3.0 API requires a paid OpenWeather subscription. "
                "Caching unavailable status for 6h."
            )
            _SUBSCRIPTION_BLOCKED_UNTIL = now + SUBSCRIPTION_CACHE_TTL
            return _unavailable_response("UV Index requires an active OpenWeather OneCall 3.0 subscription.")

        response.raise_for_status()
        data = response.json()

        uv = data.get("current", {}).get("uvi")
        if uv is None:
            return _unavailable_response("UV index not reported for this location.")

        if uv <= 2:
            level = "Low"
            advice = "Minimal protection required."
        elif uv <= 5:
            level = "Moderate"
            advice = "Wear sunglasses and use sunscreen."
        elif uv <= 7:
            level = "High"
            advice = "Reduce midday sun exposure."
        elif uv <= 10:
            level = "Very High"
            advice = "Avoid direct sunlight during peak hours."
        else:
            level = "Extreme"
            advice = "Stay indoors when possible and wear full protection."

        result = {
            "available": True,
            "uv_index": round(uv, 1),
            "uv_level": level,
            "uv_advice": advice,
        }
        _UV_CACHE[cache_key] = (now, result)
        return result

    except requests.exceptions.RequestException as e:
        logger.debug("UV Index request failed: %s", sanitize_error(e))
        return _unavailable_response("UV Index service currently unreachable.")
    except Exception as e:
        logger.warning("Unexpected error in get_uv_index: %s", sanitize_error(e))
        return _unavailable_response("UV Index data unavailable.")
