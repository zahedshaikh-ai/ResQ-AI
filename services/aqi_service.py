"""
AQI Service
Fetches Air Quality Index from OpenWeatherMap with safe caching and error handling.
"""

import logging
import time
from typing import Any, Dict, Tuple

import requests

from config import Config
from services.weather_service import sanitize_error

logger = logging.getLogger(__name__)

AQI_URL = "https://api.openweathermap.org/data/2.5/air_pollution"

_AQI_CACHE: Dict[Tuple[float, float], Tuple[float, Dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 600

AQI_LEVELS = {
    1: "Good",
    2: "Fair",
    3: "Moderate",
    4: "Poor",
    5: "Very Poor",
}


def get_fallback_aqi() -> Dict[str, Any]:
    return {
        "available": False,
        "aqi": None,
        "status": "Unavailable",
        "components": {},
    }


def get_air_quality(latitude: float, longitude: float) -> Dict[str, Any]:
    """
    Fetch AQI from OpenWeatherMap safely.
    """
    cache_key = (round(float(latitude), 2), round(float(longitude), 2))
    now = time.time()

    if cache_key in _AQI_CACHE:
        cached_time, cached_data = _AQI_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_data

    if not Config.OPENWEATHER_API_KEY:
        return get_fallback_aqi()

    params = {
        "lat": latitude,
        "lon": longitude,
        "appid": Config.OPENWEATHER_API_KEY,
    }

    try:
        response = requests.get(AQI_URL, params=params, timeout=8)
        if response.status_code == 401:
            logger.warning("OpenWeatherMap AQI 401 Unauthorized.")
            return get_fallback_aqi()

        response.raise_for_status()
        data = response.json()

        air_list = data.get("list", [])
        if not air_list:
            return get_fallback_aqi()

        air = air_list[0]
        aqi = air.get("main", {}).get("aqi", 1)

        result = {
            "available": True,
            "aqi": aqi,
            "status": AQI_LEVELS.get(aqi, "Unknown"),
            "components": air.get("components", {}),
        }

        _AQI_CACHE[cache_key] = (now, result)
        return result

    except requests.exceptions.RequestException as e:
        logger.warning("AQI API request failed: %s", sanitize_error(e))
    except Exception as e:
        logger.error("Unexpected error in get_air_quality: %s", sanitize_error(e))

    if cache_key in _AQI_CACHE:
        return _AQI_CACHE[cache_key][1]

    return get_fallback_aqi()
