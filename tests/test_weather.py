import unittest
from unittest.mock import MagicMock, patch
import requests

from services.weather_service import (
    _WEATHER_CACHE,
    _FORECAST_CACHE,
    sanitize_error,
)
from services.aqi_service import _AQI_CACHE
from tests.base_test import IsolatedAppTestCase


class TestWeatherAndHealthAPI(IsolatedAppTestCase):
    def setUp(self):
        _WEATHER_CACHE.clear()
        _FORECAST_CACHE.clear()
        _AQI_CACHE.clear()

    def test_01_health_endpoints(self):
        for endpoint in ("/health", "/api/health"):
            res = self.client.get(endpoint)
            self.assertEqual(res.status_code, 200)
            data = res.get_json()
            self.assertEqual(data.get("status"), "healthy")
            self.assertEqual(data.get("database"), "connected")

    def test_02_weather_invalid_coords_rejected(self):
        res_lat = self.client.get("/api/weather?lat=999&lon=72.8777")
        self.assertEqual(res_lat.status_code, 400)

        res_str = self.client.get("/api/weather?lat=abc&lon=def")
        self.assertEqual(res_str.status_code, 400)

        res_fc_bad = self.client.get("/api/weather/forecast?lat=-150&lon=10")
        self.assertEqual(res_fc_bad.status_code, 400)

        res_risk_bad = self.client.get("/api/weather/risk-prediction?lat=bad&lon=0")
        self.assertEqual(res_risk_bad.status_code, 400)

    @patch("requests.get")
    def test_03_offline_weather_and_honest_unknown_risk(self, mock_get):
        mock_get.side_effect = requests.exceptions.ConnectionError("DNS unreachable")

        w_res = self.client.get("/api/weather?lat=19.8762&lon=75.3433")
        self.assertEqual(w_res.status_code, 200)
        w_data = w_res.get_json()
        self.assertTrue(w_data.get("success"))
        self.assertFalse(w_data["weather"]["available"])

        # Offline weather must NOT fabricate a LOW/MEDIUM prediction; must return UNKNOWN
        r_res = self.client.get("/api/weather/risk-prediction?lat=19.8762&lon=75.3433")
        self.assertEqual(r_res.status_code, 200)
        r_data = r_res.get_json()
        self.assertFalse(r_data.get("available"))
        self.assertEqual(r_data.get("risk_level"), "UNKNOWN")

    @patch("requests.get")
    def test_04_online_weather_forecast_and_ml_risk(self, mock_get):
        def fake_owm(url, *args, **kwargs):
            resp = MagicMock()
            resp.raise_for_status = MagicMock()
            if "forecast" in url:
                resp.status_code = 200
                resp.json.return_value = {
                    "list": [
                        {
                            "dt": 1794400000 + i * 86400,
                            "dt_txt": f"2026-11-{12 + i:02d} 12:00:00",
                            "main": {"temp": 29.0 + i},
                            "weather": [{"main": "Rain" if i == 1 else "Clear"}],
                            "rain": {"3h": 14.5 if i == 1 else 0.0},
                        }
                        for i in range(5)
                    ]
                }
            elif "air_pollution" in url:
                resp.status_code = 200
                resp.json.return_value = {"list": [{"main": {"aqi": 4}, "components": {"pm2_5": 65.0}}]}
            elif "onecall" in url:
                resp.status_code = 401
            else:
                resp.status_code = 200
                resp.json.return_value = {
                    "name": "Aurangabad",
                    "dt": 1794400000,
                    "main": {"temp": 34.5, "feels_like": 37.0, "humidity": 65, "pressure": 1004},
                    "wind": {"speed": 15.0, "deg": 210},
                    "clouds": {"all": 75},
                    "visibility": 6000,
                    "sys": {"sunrise": 1794358800, "sunset": 1794399600},
                    "weather": [{"main": "Thunderstorm", "description": "heavy thunderstorm"}],
                }
            return resp

        mock_get.side_effect = fake_owm

        w_res = self.client.get("/api/weather?lat=19.8762&lon=75.3433")
        self.assertEqual(w_res.status_code, 200)
        w_data = w_res.get_json()
        self.assertTrue(w_data["weather"]["available"])
        self.assertEqual(w_data["weather"]["city"], "Aurangabad")
        self.assertEqual(w_data["air_quality"]["aqi"], 4)
        self.assertFalse(w_data["uv"]["available"])

        fc_res = self.client.get("/api/weather/forecast?lat=19.8762&lon=75.3433")
        self.assertEqual(fc_res.status_code, 200)
        fc_data = fc_res.get_json()
        self.assertEqual(fc_data["count"], 5)

        risk_res = self.client.get("/api/weather/risk-prediction?lat=19.8762&lon=75.3433")
        self.assertEqual(risk_res.status_code, 200)
        risk_data = risk_res.get_json()
        self.assertIn(risk_data["risk_level"], ["LOW", "MEDIUM", "HIGH", "CRITICAL"])
        self.assertIn("predicted_at", risk_data)

    def test_05_sanitize_error_redacts_secrets(self):
        raw = "HTTPSConnectionPool(host='api.openweathermap.org'): url=/data/2.5/weather?lat=10&appid=SECRETKEY999"
        cleaned = sanitize_error(raw)
        self.assertNotIn("SECRETKEY999", cleaned)
        self.assertIn("appid=***", cleaned)


if __name__ == "__main__":
    unittest.main()
