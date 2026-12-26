import os
import pickle
import unittest
from unittest.mock import patch

import ml.predict as predict_mod
from ml.train_model import MODEL_PATH


class TestMLRiskEngine(unittest.TestCase):
    def test_01_artifact_evaluation_and_provenance(self):
        self.assertTrue(os.path.exists(MODEL_PATH), "Trained ML artifact risk_model.pkl missing")
        with open(MODEL_PATH, "rb") as f:
            artifact = pickle.load(f)

        evaluation = artifact.get("evaluation", {})
        provenance = artifact.get("dataset_provenance", {})

        self.assertGreaterEqual(evaluation.get("test_accuracy", 0.0), 0.80)
        self.assertGreaterEqual(evaluation.get("macro_f1", 0.0), 0.80)
        self.assertEqual(evaluation.get("cv_folds"), 5)
        self.assertGreaterEqual(evaluation.get("cv_mean_accuracy", 0.0), 0.80)

        cm = evaluation.get("confusion_matrix", [])
        self.assertEqual(len(cm), 4)
        self.assertTrue(all(len(row) == 4 for row in cm))
        self.assertEqual(sum(sum(row) for row in cm), provenance.get("test_size"))
        self.assertTrue(provenance.get("is_synthetic_benchmark"))
        self.assertIn("disclaimer", provenance)

    def test_02_calm_weather_prediction(self):
        calm_weather = {
            "temperature": 24.0,
            "humidity": 50.0,
            "wind_speed": 10.0,
            "cloud_cover": 25.0,
            "pressure": 1015.0,
            "aqi": 45.0,
        }
        res = predict_mod.predict_disaster_risk(calm_weather)
        self.assertTrue(res.get("success"))
        self.assertEqual(res.get("risk_level"), "LOW")
        self.assertGreaterEqual(res.get("confidence", 0), 0.5)
        self.assertIn("contributing_factors", res)
        self.assertIn("recommendations", res)
        self.assertIn("predicted_at", res)
        self.assertIn("disclaimer", res)

    def test_03_cyclone_weather_prediction(self):
        cyclone_weather = {
            "temperature": 28.0,
            "humidity": 98.0,
            "wind_speed": 120.0,
            "cloud_cover": 100.0,
            "pressure": 960.0,
            "aqi": 80.0,
        }
        res = predict_mod.predict_disaster_risk(cyclone_weather)
        self.assertTrue(res.get("success"))
        self.assertEqual(res.get("risk_level"), "CRITICAL")
        self.assertGreater(res.get("confidence", 0), 0.7)

    def test_04_wildfire_weather_prediction(self):
        wildfire_weather = {
            "temperature": 45.0,
            "humidity": 12.0,
            "wind_speed": 55.0,
            "cloud_cover": 10.0,
            "pressure": 1005.0,
            "aqi": 220.0,
        }
        res = predict_mod.predict_disaster_risk(wildfire_weather)
        self.assertTrue(res.get("success"))
        self.assertIn(res.get("risk_level"), ["HIGH", "CRITICAL"])

    def test_05_heuristic_fallback_when_artifact_missing(self):
        with patch.object(predict_mod, "_load_model", return_value=None):
            res = predict_mod.predict_disaster_risk({
                "temperature": 30.0,
                "humidity": 95.0,
                "wind_speed": 95.0,
                "cloud_cover": 100.0,
                "pressure": 975.0,
                "aqi": 90.0,
            })
            self.assertEqual(res.get("engine"), "Heuristic Fallback")
            self.assertEqual(res.get("risk_level"), "CRITICAL")
            self.assertIn("predicted_at", res)


if __name__ == "__main__":
    unittest.main()
