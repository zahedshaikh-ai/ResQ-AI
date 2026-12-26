"""
ml/predict.py
-------------
ResQ AI Predictive Disaster Risk Inference Engine.

Loads the trained multi-class risk model artifact from `risk_model.pkl`
and computes real-time disaster risk assessments, class probabilities,
key atmospheric risk factors, and actionable command advisories.
"""

from datetime import datetime, timezone
import math
import os
import pickle
from typing import Any, Dict, List, Optional

MODEL_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(MODEL_DIR, "risk_model.pkl")

# Cache model in memory
_CACHED_MODEL: Optional[Dict[str, Any]] = None


def _load_model() -> Optional[Dict[str, Any]]:
    global _CACHED_MODEL
    if _CACHED_MODEL is not None:
        return _CACHED_MODEL

    if not os.path.exists(MODEL_PATH):
        return None

    try:
        with open(MODEL_PATH, "rb") as f:
            _CACHED_MODEL = pickle.load(f)
            return _CACHED_MODEL
    except Exception as e:
        print(f"[PredictML] Error loading model: {e}")
        return None


def _softmax(logits: List[float]) -> List[float]:
    max_logit = max(logits)
    exps = [math.exp(logit - max_logit) for logit in logits]
    sum_exps = sum(exps)
    return [e / sum_exps for e in exps]


def _extract_contributing_factors(temp: float, humidity: float, wind: float, clouds: float, pressure: float, aqi: float) -> List[str]:
    factors = []
    if temp >= 42.0:
        factors.append(f"Extreme Heat ({temp:.1f}°C) - Extreme Hyperthermia & Fire Hazard")
    elif temp >= 36.0:
        factors.append(f"Elevated Heat ({temp:.1f}°C) - Heat Exhaustion Advisory")
    elif temp <= 0.0:
        factors.append(f"Sub-Zero Freeze ({temp:.1f}°C) - Hypothermia Hazard")

    if wind >= 80.0:
        factors.append(f"Violent Gale/Cyclone Winds ({wind:.1f} km/h) - Structural Damage Likely")
    elif wind >= 50.0:
        factors.append(f"High Winds ({wind:.1f} km/h) - Flying Debris & Power Disruption")

    if pressure <= 980.0:
        factors.append(f"Severe Low Atmospheric Pressure ({pressure:.1f} hPa) - Cyclone / Hurricane Core")
    elif pressure <= 1000.0:
        factors.append(f"Depression Low Pressure ({pressure:.1f} hPa) - Storm Formation Potential")

    if humidity >= 92.0 and clouds >= 85.0:
        factors.append(f"Atmospheric Saturation (Humidity {humidity:.0f}%, Cloud {clouds:.0f}%) - Flash Flood Potential")

    if aqi >= 300.0:
        factors.append(f"Hazardous Air Quality (AQI {aqi:.0f}) - Acute Toxicity / Dense Smoke")
    elif aqi >= 180.0:
        factors.append(f"Unhealthy Air Quality (AQI {aqi:.0f}) - Respiratory Distress")

    if not factors:
        factors.append("Atmospheric parameters within nominal safety thresholds.")

    return factors


def _get_recommendations(risk_level: str) -> List[str]:
    if risk_level == "CRITICAL":
        return [
            "Initiate immediate emergency evacuation protocols for vulnerable sectors.",
            "Alert all regional search & rescue and medical response teams.",
            "Open high-capacity emergency shelters and verify back-up power.",
            "Issue emergency cell broadcast alerts to residents.",
        ]
    elif risk_level == "HIGH":
        return [
            "Place first responder teams on high-alert standby.",
            "Inspect and prepare local flood barriers and drainage channels.",
            "Advise citizens to secure outdoor objects and remain indoors.",
            "Verify shelter bed capacity and medical supply availability.",
        ]
    elif risk_level == "MEDIUM":
        return [
            "Monitor localized weather radar and meteorological feeds continuously.",
            "Review emergency communication channels and volunteer readiness.",
            "Broadcast standard cautionary guidance to the public.",
        ]
    else:
        return [
            "Maintain standard situational monitoring.",
            "Routine logistics and preventive maintenance permitted.",
        ]


def predict_disaster_risk(weather_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Evaluates weather parameters and returns ML disaster risk assessment.
    Accepts keys: temperature, humidity, wind (or wind_speed), clouds (or cloud_cover), pressure, aqi.
    """
    model = _load_model()

    # Extract input values with safe fallbacks
    try:
        temp = float(weather_data.get("temperature", 25.0))
    except (ValueError, TypeError):
        temp = 25.0

    try:
        humidity = float(weather_data.get("humidity", 50.0))
    except (ValueError, TypeError):
        humidity = 50.0

    try:
        wind = float(weather_data.get("wind_speed", weather_data.get("wind", 10.0)))
    except (ValueError, TypeError):
        wind = 10.0

    try:
        clouds = float(weather_data.get("cloud_cover", weather_data.get("clouds", 20.0)))
    except (ValueError, TypeError):
        clouds = 20.0

    try:
        pressure = float(weather_data.get("pressure", 1013.0))
    except (ValueError, TypeError):
        pressure = 1013.0

    try:
        aqi = float(weather_data.get("aqi", 50.0))
    except (ValueError, TypeError):
        aqi = 50.0

    factors = _extract_contributing_factors(temp, humidity, wind, clouds, pressure, aqi)

    predicted_at = datetime.now(timezone.utc).isoformat()

    if model is None:
        # Fallback heuristic calculation if model file was not found
        risk_score = 0
        if wind > 65 or pressure < 990 or aqi > 300:
            risk_score += 3
        elif wind > 45 or pressure < 1002 or aqi > 180 or (temp > 40 and humidity < 25):
            risk_score += 2
        elif wind > 30 or temp > 35 or aqi > 120 or (humidity > 85 and clouds > 80):
            risk_score += 1

        level = ["LOW", "MEDIUM", "HIGH", "CRITICAL"][min(risk_score, 3)]
        return {
            "success": True,
            "risk_level": level,
            "confidence": 0.85,
            "probabilities": {lvl: (0.85 if lvl == level else 0.05) for lvl in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
            "contributing_factors": factors,
            "recommendations": _get_recommendations(level),
            "engine": "Heuristic Fallback",
            "predicted_at": predicted_at,
            "disclaimer": "Heuristic fallback threshold assessment (trained ML artifact unavailable). Use alongside official alerts.",
        }

    # Normalize input features
    raw_features = [temp, humidity, wind, clouds, pressure, aqi]
    norm_features = [
        (raw_features[j] - model["means"][j]) / model["stds"][j]
        for j in range(len(raw_features))
    ]

    weights = model["weights"]
    biases = model["biases"]
    classes = model["classes"]

    logits = [
        sum(weights[c][j] * norm_features[j] for j in range(len(norm_features))) + biases[c]
        for c in range(len(classes))
    ]
    probs = _softmax(logits)

    predicted_idx = max(range(len(classes)), key=lambda c: probs[c])
    risk_level = classes[predicted_idx]
    confidence = round(probs[predicted_idx], 3)

    provenance = model.get("dataset_provenance") or {}
    evaluation = model.get("evaluation") or {}

    return {
        "success": True,
        "risk_level": risk_level,
        "confidence": confidence,
        "probabilities": {classes[c]: round(probs[c], 3) for c in range(len(classes))},
        "contributing_factors": factors,
        "recommendations": _get_recommendations(risk_level),
        "engine": "ResQ Predictive ML (Multinomial Softmax)",
        "predicted_at": predicted_at,
        "dataset_type": provenance.get(
            "dataset_type",
            "Calibrated Meteorological Benchmark Dataset (Synthetic Scenario Simulation)",
        ),
        "disclaimer": provenance.get(
            "disclaimer",
            "Advisory ML assessment trained on calibrated weather scenarios; verify against official disaster bulletins.",
        ),
        "model_metrics": {
            "test_accuracy": evaluation.get("test_accuracy", model.get("test_accuracy")),
            "macro_f1": evaluation.get("macro_f1"),
            "cv_mean_accuracy": evaluation.get("cv_mean_accuracy"),
        },
        "features": {
            "temperature": temp,
            "humidity": humidity,
            "wind_speed": wind,
            "cloud_cover": clouds,
            "pressure": pressure,
            "aqi": aqi,
        },
    }


def reset_model_cache() -> None:
    """Clears the cached ML artifact (useful after retraining or during tests)."""
    global _CACHED_MODEL
    _CACHED_MODEL = None
