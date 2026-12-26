"""
Weather Alert Engine
Generates disaster-related alerts based on live weather data with defensive parsing.
"""

from datetime import datetime, timezone


def generate_weather_alert(weather_data):
    """
    Generate weather alerts from OpenWeatherMap data safely.
    Assigns severity levels, timestamps, and avoids duplicate entries.
    """
    if not isinstance(weather_data, dict):
        return []

    main_info = weather_data.get("main") or {}
    wind_info = weather_data.get("wind") or {}
    weather_list = weather_data.get("weather") or []

    temperature = main_info.get("temp")
    humidity = main_info.get("humidity")
    wind_speed_ms = wind_info.get("speed")
    wind = (wind_speed_ms * 3.6) if wind_speed_ms is not None else 0.0
    visibility_m = weather_data.get("visibility")
    condition = (
        weather_list[0].get("main", "").lower()
        if weather_list and isinstance(weather_list[0], dict)
        else ""
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    alerts = []

    def add_alert(alert_type: str, severity: str, message: str):
        if any(a["type"] == alert_type for a in alerts):
            return
        alerts.append({
            "type": alert_type,
            "severity": severity,
            "message": message,
            "timestamp": now_iso,
        })

    if condition in ("thunderstorm", "tornado"):
        add_alert("THUNDERSTORM", "CRITICAL", "Severe thunderstorm/storm cell. Stay indoors and avoid electrical equipment.")

    if condition in ("rain", "drizzle"):
        rain_vol = (weather_data.get("rain") or {}).get("1h") or (weather_data.get("rain") or {}).get("3h") or 0
        if rain_vol and rain_vol >= 15:
            add_alert("HEAVY_RAIN", "HIGH", f"Heavy rainfall ({rain_vol} mm). Flash flooding risk in low-lying areas.")
        else:
            add_alert("FLOOD", "MODERATE", "Rainfall detected. Monitor drainage and localized flooding risk.")

    if condition == "snow":
        add_alert("SNOW", "HIGH", "Snowfall may reduce traction and make roads hazardous.")

    if wind >= 60:
        add_alert("HIGH_WIND", "HIGH", f"Strong winds detected ({round(wind, 1)} km/h). Secure loose outdoor objects.")
    elif wind >= 40:
        add_alert("WIND_ADVISORY", "MODERATE", f"Gusty winds ({round(wind, 1)} km/h). Exercise caution outdoors.")

    if temperature is not None:
        if temperature >= 42:
            add_alert("HEATWAVE", "HIGH", f"Extreme heat ({round(temperature, 1)}°C). Avoid strenuous outdoor activity and stay hydrated.")
        elif temperature <= 4:
            add_alert("COLD_WAVE", "HIGH", f"Cold wave conditions ({round(temperature, 1)}°C). Protect vulnerable individuals.")

    if visibility_m is not None and visibility_m < 1000:
        add_alert("VISIBILITY", "HIGH", f"Poor visibility ({round(visibility_m / 1000, 2)} km) due to fog/haze. Avoid high-speed travel.")
    elif condition == "fog":
        add_alert("FOG", "MODERATE", "Dense fog conditions. Drive cautiously with low beams.")

    if humidity is not None and humidity >= 90:
        add_alert("HUMIDITY", "LOW", f"Very high humidity ({humidity}%).")

    return alerts
