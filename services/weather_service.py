"""
Weather Service
Fetches current weather and 5-day forecast from OpenWeatherMap and/or
Open-Meteo (free, CC BY 4.0, no API key required) with caching,
stale-data labeling, timeouts, and honest offline fallbacks.
"""

from datetime import datetime, timezone
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from config import Config
from services.astronomy_service import format_time, get_wind_direction, is_daytime
from services.environment_service import (
    get_feels_like_status,
    get_humidity_status,
    get_pressure_status,
    get_visibility_status,
)
from services.weather_alerts import generate_weather_alert

logger = logging.getLogger(__name__)


def sanitize_error(err: Any) -> str:
    """Redacts API keys or tokens from exception messages before logging."""
    return re.sub(
        r"(appid|api_key|apikey|key|token)=[^&\s'\"]+",
        r"\1=***",
        str(err),
        flags=re.IGNORECASE,
    )


BASE_URL = "https://api.openweathermap.org/data/2.5/weather"
FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

OPEN_METEO_ATTRIBUTION = "Weather data by Open-Meteo.com (CC BY 4.0)"
OPENWEATHER_ATTRIBUTION = "Weather data by OpenWeatherMap"

# In-memory caches: key -> (timestamp, data)
_WEATHER_CACHE: Dict[Tuple[float, float], Tuple[float, Dict[str, Any]]] = {}
_FORECAST_CACHE: Dict[Tuple[float, float], Tuple[float, List[Dict[str, Any]]]] = {}
CACHE_TTL_SECONDS = 600  # 10 minutes cache validity


def clear_weather_cache() -> None:
    """Clear in-memory weather and forecast caches."""
    _WEATHER_CACHE.clear()
    _FORECAST_CACHE.clear()


def _map_wmo_code(code: Optional[int]) -> str:
    """Map WMO meteorological code (Open-Meteo) to concise condition label."""
    if code is None:
        return "Clear"
    if code == 0:
        return "Clear"
    if code in (1, 2, 3):
        return "Clouds"
    if code in (45, 48):
        return "Fog"
    if code in (51, 53, 55, 56, 57):
        return "Drizzle"
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return "Rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "Snow"
    if code in (95, 96, 99):
        return "Thunderstorm"
    return "Clouds"


def _format_iso_clock(iso_str: Optional[str]) -> str:
    """Convert an ISO local timestamp (e.g. 2026-12-26T06:52) to 12-hour clock text."""
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
        return dt.strftime("%I:%M %p")
    except ValueError:
        return "—"


def calculate_risk(weather_data: Dict[str, Any]) -> str:
    """Calculate heuristic disaster risk label from normalized OWM-style dict."""
    try:
        temperature = weather_data.get("main", {}).get("temp", 25.0)
        wind_speed_ms = weather_data.get("wind", {}).get("speed", 0.0)
        wind = wind_speed_ms * 3.6  # m/s -> km/h
        weather_list = weather_data.get("weather", [])
        condition = weather_list[0].get("main", "").lower() if weather_list else "clear"

        if condition in ["thunderstorm", "tornado"]:
            return "EXTREME"
        if condition in ["rain", "drizzle"]:
            return "MODERATE"
        if condition == "snow":
            return "HIGH"
        if wind >= 60:
            return "HIGH"
        if wind >= 40:
            return "MODERATE"
        if temperature >= 45:
            return "HIGH"
        if temperature >= 40:
            return "MODERATE"
        return "LOW"
    except Exception as e:
        logger.warning("Error calculating risk: %s", e)
        return "LOW"


def get_fallback_weather(
    latitude: float,
    longitude: float,
    error_message: str = "Weather service temporarily unavailable.",
) -> Dict[str, Any]:
    """Structured offline response when external weather APIs are unreachable."""
    return {
        "available": False,
        "temperature": None,
        "feels_like": None,
        "feels_like_status": "Unavailable",
        "feels_like_advice": "Weather intelligence offline.",
        "humidity": None,
        "humidity_status": "Unavailable",
        "humidity_advice": "Humidity data unavailable.",
        "pressure": None,
        "pressure_status": "Unavailable",
        "pressure_advice": "Pressure data unavailable.",
        "visibility": None,
        "visibility_status": "Unavailable",
        "visibility_advice": "Visibility data unavailable.",
        "wind": None,
        "wind_direction": "—",
        "precipitation": None,
        "clouds": None,
        "uv_index": None,
        "sunrise": "—",
        "sunset": "—",
        "is_day": True,
        "risk": "UNKNOWN",
        "condition": "Offline",
        "alerts": [],
        "city": "Weather Offline",
        "source": "None (Offline)",
        "attribution": "No live meteorological source reachable.",
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "cached": False,
        "stale": False,
        "error": error_message,
        "latitude": latitude,
        "longitude": longitude,
    }


def _fetch_open_meteo_current(latitude: float, longitude: float) -> Optional[Dict[str, Any]]:
    """Fetch current observations (plus UV/precipitation/sunrise/sunset) from Open-Meteo."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,"
            "precipitation,weather_code,cloud_cover,pressure_msl,"
            "wind_speed_10m,wind_direction_10m"
        ),
        "daily": "sunrise,sunset,uv_index_max",
        "timezone": "auto",
        "forecast_days": 1,
    }
    try:
        response = requests.get(OPEN_METEO_URL, params=params, timeout=8)
        response.raise_for_status()
        payload = response.json()
        current = payload.get("current") or {}
        if "temperature_2m" not in current:
            return None

        daily = payload.get("daily") or {}
        temp = float(current["temperature_2m"])
        feels_like = float(current.get("apparent_temperature", temp))
        humidity = int(round(float(current.get("relative_humidity_2m", 50))))
        pressure = int(round(float(current.get("pressure_msl", 1013))))
        wind_kmh = round(float(current.get("wind_speed_10m", 0.0)), 2)
        wind_deg = float(current.get("wind_direction_10m", 0.0))
        clouds = int(round(float(current.get("cloud_cover", 0))))
        precipitation = round(float(current.get("precipitation", 0.0)), 2)
        wmo_code = current.get("weather_code")
        condition = _map_wmo_code(wmo_code)
        is_day_val = bool(current.get("is_day", 1))

        sunrise_list = daily.get("sunrise") or []
        sunset_list = daily.get("sunset") or []
        uv_list = daily.get("uv_index_max") or []
        uv_max = round(float(uv_list[0]), 1) if uv_list and uv_list[0] is not None else None

        owm_like = {
            "main": {"temp": temp, "humidity": humidity, "pressure": pressure},
            "wind": {"speed": wind_kmh / 3.6, "deg": wind_deg},
            "weather": [{"main": condition}],
            "rain": {"1h": precipitation},
            "visibility": None,
        }

        feels_like_info = get_feels_like_status(feels_like)
        humidity_info = get_humidity_status(humidity)
        pressure_info = get_pressure_status(pressure)

        tz_label = payload.get("timezone") or "Coordinates"
        return {
            "available": True,
            "temperature": round(temp, 1),
            "feels_like": round(feels_like, 1),
            "feels_like_status": feels_like_info["status"],
            "feels_like_advice": feels_like_info["advice"],
            "humidity": humidity,
            "humidity_status": humidity_info["status"],
            "humidity_advice": humidity_info["advice"],
            "pressure": pressure,
            "pressure_status": pressure_info["status"],
            "pressure_advice": pressure_info["advice"],
            "visibility": None,
            "visibility_status": "Not reported",
            "visibility_advice": "Visibility is not included in this Open-Meteo model query.",
            "wind": wind_kmh,
            "wind_direction": get_wind_direction(wind_deg),
            "precipitation": precipitation,
            "clouds": clouds,
            "uv_index": uv_max,
            "sunrise": _format_iso_clock(sunrise_list[0] if sunrise_list else None),
            "sunset": _format_iso_clock(sunset_list[0] if sunset_list else None),
            "is_day": is_day_val,
            "risk": calculate_risk(owm_like),
            "condition": condition,
            "alerts": generate_weather_alert(owm_like),
            "city": f"{tz_label} ({round(latitude, 2)}, {round(longitude, 2)})",
            "source": "Open-Meteo",
            "attribution": OPEN_METEO_ATTRIBUTION,
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "data_kind": "model_forecast_current",
            "cached": False,
            "stale": False,
            "latitude": latitude,
            "longitude": longitude,
        }
    except requests.exceptions.Timeout:
        logger.warning("Open-Meteo request timed out for (%s, %s).", latitude, longitude)
    except requests.exceptions.ConnectionError:
        logger.warning("Network connection failed while connecting to Open-Meteo.")
    except requests.exceptions.RequestException as e:
        logger.warning("Open-Meteo HTTP request failed: %s", sanitize_error(e))
    except Exception as e:
        logger.error("Unexpected error in Open-Meteo current fetch: %s", sanitize_error(e))
    return None


def _fetch_open_meteo_forecast(latitude: float, longitude: float) -> List[Dict[str, Any]]:
    """Fetch 5-day daily forecast summary from Open-Meteo (free, no key)."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum",
        "timezone": "auto",
        "forecast_days": 5,
    }
    try:
        response = requests.get(OPEN_METEO_URL, params=params, timeout=8)
        response.raise_for_status()
        daily = (response.json() or {}).get("daily") or {}
        dates = daily.get("time") or []
        max_temps = daily.get("temperature_2m_max") or []
        min_temps = daily.get("temperature_2m_min") or []
        codes = daily.get("weather_code") or []
        precip = daily.get("precipitation_sum") or []

        results: List[Dict[str, Any]] = []
        for idx, date_key in enumerate(dates[:5]):
            try:
                day_name = datetime.strptime(date_key, "%Y-%m-%d").strftime("%A")
            except ValueError:
                day_name = date_key
            results.append({
                "date": date_key,
                "day_name": day_name,
                "min_temp": round(float(min_temps[idx]), 1) if idx < len(min_temps) and min_temps[idx] is not None else None,
                "max_temp": round(float(max_temps[idx]), 1) if idx < len(max_temps) and max_temps[idx] is not None else None,
                "condition": _map_wmo_code(codes[idx] if idx < len(codes) else None),
                "rain_mm": round(float(precip[idx]), 1) if idx < len(precip) and precip[idx] is not None else 0.0,
                "source": "Open-Meteo",
            })
        return results
    except Exception as e:
        logger.warning("Open-Meteo forecast failed: %s", sanitize_error(e))
        return []


def _fetch_openweather_current(latitude: float, longitude: float) -> Optional[Dict[str, Any]]:
    if not Config.OPENWEATHER_API_KEY:
        return None

    params = {
        "lat": latitude,
        "lon": longitude,
        "appid": Config.OPENWEATHER_API_KEY,
        "units": "metric",
    }

    try:
        response = requests.get(BASE_URL, params=params, timeout=8)
        if response.status_code == 401:
            logger.error("OpenWeatherMap returned 401 Unauthorized (Invalid API Key).")
            return None

        response.raise_for_status()
        data = response.json()

        risk = calculate_risk(data)
        alerts = generate_weather_alert(data)
        feels_like = data["main"].get("feels_like", data["main"]["temp"])
        feels_like_info = get_feels_like_status(feels_like)
        humidity = data["main"].get("humidity", 50)
        humidity_info = get_humidity_status(humidity)
        pressure = data["main"].get("pressure", 1013)
        pressure_info = get_pressure_status(pressure)

        wind_speed_ms = data.get("wind", {}).get("speed", 0.0)
        wind_speed = round(wind_speed_ms * 3.6, 2)

        raw_visibility = data.get("visibility")
        visibility = round(raw_visibility / 1000, 1) if raw_visibility is not None else 10.0
        visibility_info = get_visibility_status(visibility)

        rain_data = data.get("rain") or {}
        precipitation = round(float(rain_data.get("1h") or rain_data.get("3h") or 0.0), 2)

        wind_direction = get_wind_direction(data.get("wind", {}).get("deg", 0))

        sys_data = data.get("sys", {})
        sunrise_ts = sys_data.get("sunrise", 0)
        sunset_ts = sys_data.get("sunset", 0)
        sunrise = format_time(sunrise_ts) if sunrise_ts else "—"
        sunset = format_time(sunset_ts) if sunset_ts else "—"

        daytime = is_daytime(data.get("dt", 0), sunrise_ts, sunset_ts) if (sunrise_ts and sunset_ts) else True
        weather_condition = data.get("weather", [{}])[0].get("main", "Clear")

        return {
            "available": True,
            "temperature": round(data["main"]["temp"], 1),
            "feels_like": round(feels_like, 1),
            "feels_like_status": feels_like_info["status"],
            "feels_like_advice": feels_like_info["advice"],
            "humidity": humidity,
            "humidity_status": humidity_info["status"],
            "humidity_advice": humidity_info["advice"],
            "pressure": pressure,
            "pressure_status": pressure_info["status"],
            "pressure_advice": pressure_info["advice"],
            "visibility": visibility,
            "visibility_status": visibility_info["status"],
            "visibility_advice": visibility_info["advice"],
            "wind": wind_speed,
            "wind_direction": wind_direction,
            "precipitation": precipitation,
            "clouds": data.get("clouds", {}).get("all", 0),
            "uv_index": None,
            "sunrise": sunrise,
            "sunset": sunset,
            "is_day": daytime,
            "risk": risk,
            "condition": weather_condition,
            "alerts": alerts,
            "city": data.get("name", "Unknown Location"),
            "source": "OpenWeatherMap",
            "attribution": OPENWEATHER_ATTRIBUTION,
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "data_kind": "station_observation",
            "cached": False,
            "stale": False,
            "latitude": latitude,
            "longitude": longitude,
        }
    except requests.exceptions.Timeout:
        logger.warning("OpenWeatherMap request timed out for coordinates (%s, %s).", latitude, longitude)
    except requests.exceptions.ConnectionError:
        logger.warning("Network connection failed while connecting to OpenWeatherMap.")
    except requests.exceptions.RequestException as e:
        logger.warning("OpenWeatherMap HTTP request failed: %s", sanitize_error(e))
    except Exception as e:
        logger.error("Unexpected error in get_weather: %s", sanitize_error(e))
    return None


def get_weather(latitude: float, longitude: float) -> Dict[str, Any]:
    """
    Fetch current weather using configured provider strategy:
      - auto (default): OpenWeatherMap (if key set) -> Open-Meteo (free) fallback
      - open-meteo: Open-Meteo only (no API key required)
      - openweather: OpenWeatherMap only
    Falls back to stale cache (clearly marked) or honest offline response.
    """
    cache_key = (round(float(latitude), 2), round(float(longitude), 2))
    now = time.time()

    if cache_key in _WEATHER_CACHE:
        cached_time, cached_data = _WEATHER_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            result = cached_data.copy()
            result["cached"] = True
            result["stale"] = False
            return result

    provider = (Config.WEATHER_PROVIDER or "auto").strip().lower()
    result: Optional[Dict[str, Any]] = None

    if provider == "open-meteo":
        result = _fetch_open_meteo_current(latitude, longitude)
    elif provider == "openweather":
        if not Config.OPENWEATHER_API_KEY:
            logger.warning("Config.OPENWEATHER_API_KEY is not set.")
            return get_fallback_weather(latitude, longitude, "OpenWeatherMap API key is missing.")
        result = _fetch_openweather_current(latitude, longitude)
    else:
        if Config.OPENWEATHER_API_KEY:
            result = _fetch_openweather_current(latitude, longitude)
        if result is None:
            result = _fetch_open_meteo_current(latitude, longitude)

    if result is not None:
        _WEATHER_CACHE[cache_key] = (now, result)
        return result

    if cache_key in _WEATHER_CACHE:
        _, cached_data = _WEATHER_CACHE[cache_key]
        stale_result = cached_data.copy()
        stale_result["cached"] = True
        stale_result["stale"] = True
        return stale_result

    return get_fallback_weather(latitude, longitude, "Live weather data currently unreachable.")


def _fetch_openweather_forecast(latitude: float, longitude: float) -> List[Dict[str, Any]]:
    if not Config.OPENWEATHER_API_KEY:
        return []

    params = {
        "lat": latitude,
        "lon": longitude,
        "appid": Config.OPENWEATHER_API_KEY,
        "units": "metric",
    }

    try:
        response = requests.get(FORECAST_URL, params=params, timeout=8)
        response.raise_for_status()
        data = response.json()

        daily: Dict[str, Dict[str, Any]] = {}
        for item in data.get("list", []):
            dt_txt = item.get("dt_txt", "")
            date_key = (
                dt_txt.split(" ")[0]
                if dt_txt
                else datetime.fromtimestamp(item.get("dt", 0)).strftime("%Y-%m-%d")
            )
            temp = item.get("main", {}).get("temp", 0)
            condition = item.get("weather", [{}])[0].get("main", "Clear")
            rain = item.get("rain", {}).get("3h", 0.0)

            if date_key not in daily:
                try:
                    day_name = datetime.strptime(date_key, "%Y-%m-%d").strftime("%A")
                except ValueError:
                    day_name = date_key
                daily[date_key] = {
                    "date": date_key,
                    "day_name": day_name,
                    "min_temp": temp,
                    "max_temp": temp,
                    "condition": condition,
                    "rain_total": rain,
                    "count": 1,
                }
            else:
                daily[date_key]["min_temp"] = min(daily[date_key]["min_temp"], temp)
                daily[date_key]["max_temp"] = max(daily[date_key]["max_temp"], temp)
                daily[date_key]["rain_total"] += rain
                daily[date_key]["count"] += 1

        forecast_list = []
        for k in sorted(daily.keys())[:5]:
            d = daily[k]
            forecast_list.append({
                "date": d["date"],
                "day_name": d["day_name"],
                "min_temp": round(d["min_temp"], 1),
                "max_temp": round(d["max_temp"], 1),
                "condition": d["condition"],
                "rain_mm": round(d["rain_total"], 1),
                "source": "OpenWeatherMap",
            })
        return forecast_list
    except Exception as e:
        logger.warning("Forecast API call failed: %s", sanitize_error(e))
        return []


def get_forecast(latitude: float, longitude: float) -> List[Dict[str, Any]]:
    """
    Fetch 5-day weather forecast using OpenWeatherMap -> Open-Meteo (free) fallback.
    """
    cache_key = (round(float(latitude), 2), round(float(longitude), 2))
    now = time.time()

    if cache_key in _FORECAST_CACHE:
        cached_time, cached_list = _FORECAST_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_list

    provider = (Config.WEATHER_PROVIDER or "auto").strip().lower()
    forecast_list: List[Dict[str, Any]] = []

    if provider == "open-meteo":
        forecast_list = _fetch_open_meteo_forecast(latitude, longitude)
    elif provider == "openweather":
        forecast_list = _fetch_openweather_forecast(latitude, longitude)
    else:
        if Config.OPENWEATHER_API_KEY:
            forecast_list = _fetch_openweather_forecast(latitude, longitude)
        if not forecast_list:
            forecast_list = _fetch_open_meteo_forecast(latitude, longitude)

    if forecast_list:
        _FORECAST_CACHE[cache_key] = (now, forecast_list)
        return forecast_list

    if cache_key in _FORECAST_CACHE:
        return _FORECAST_CACHE[cache_key][1]

    return []
