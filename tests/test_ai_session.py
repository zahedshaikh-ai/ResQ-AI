import io
import json
import unittest
from unittest.mock import MagicMock, patch
from PIL import Image

from app import app
from services.conversation_memory import (
    get_state,
    reset_state,
    update_state,
    get_history,
    append_history,
    clear_history,
)
from services.incident_transition import handle_incident_transition
from tests.base_test import IsolatedAppTestCase


def _make_test_png_bytes() -> io.BytesIO:
    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), color=(180, 40, 20))
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


class TestAISessionAndVision(IsolatedAppTestCase):
    def test_01_conversation_memory_and_transition_isolation(self):
        session_a = "test-session-alpha"
        session_b = "test-session-beta"

        reset_state(session_id=session_a)
        clear_history(session_id=session_a)
        reset_state(session_id=session_b)
        clear_history(session_id=session_b)

        update_state(session_id=session_a, incident_id=101, disaster="Flood")
        append_history("user", "Where is the flood shelter?", session_id=session_a)

        update_state(session_id=session_b, incident_id=202, disaster="Fire")
        append_history("user", "Is the fire contained?", session_id=session_b)

        # Trigger transition in Session A only; verify Session B stays intact
        handle_incident_transition("Now there is a severe earthquake in another zone!", session_id=session_a)

        state_a = get_state(session_id=session_a)
        state_b = get_state(session_id=session_b)
        self.assertTrue(state_a.get("transition_happened"))
        self.assertFalse(state_b.get("transition_happened"))
        self.assertEqual(state_b.get("disaster"), "Fire")
        self.assertEqual(state_b.get("incident_id"), 202)
        self.assertIn("fire contained", get_history(session_id=session_b)[0][1])

        reset_state(session_id=session_a)
        clear_history(session_id=session_a)
        reset_state(session_id=session_b)
        clear_history(session_id=session_b)

    @patch("services.ai_service.client")
    def test_02_chat_endpoint_session_isolation_and_reset(self, mock_gemini_client):
        mock_resp = MagicMock()
        mock_resp.text = "Follow evacuation signage toward elevated ground."
        mock_gemini_client.models.generate_content.return_value = mock_resp

        client_a = app.test_client()
        client_b = app.test_client()

        res_a = client_a.post("/api/chat", json={"message": "What should I do in a flash flood?"})
        self.assertEqual(res_a.status_code, 200)
        data_a = res_a.get_json()
        self.assertTrue(data_a.get("success"))
        sid_a = data_a.get("session_id")
        self.assertTrue(sid_a)

        res_b = client_b.post("/api/chat", json={"message": "Safety steps for structural fire?"})
        self.assertEqual(res_b.status_code, 200)
        sid_b = res_b.get_json().get("session_id")
        self.assertNotEqual(sid_a, sid_b)

        self.assertGreaterEqual(len(get_history(session_id=sid_a)), 1)
        self.assertGreaterEqual(len(get_history(session_id=sid_b)), 1)

        # Reset Session A via API; verify Session A cleared while Session B unaffected
        reset_res = client_a.post("/api/chat/reset", json={"session_id": sid_a})
        self.assertEqual(reset_res.status_code, 200)
        self.assertEqual(len(get_history(session_id=sid_a)), 0)
        self.assertGreaterEqual(len(get_history(session_id=sid_b)), 1)

    @patch("services.ai_service.client")
    @patch("services.vision_service.client")
    def test_03_vision_analysis_pydantic_validation(self, mock_vision_client, mock_gemini_client):
        structured_payload = {
            "disaster": "FLOOD",
            "scene": "Inundated residential intersection",
            "severity": "HIGH",
            "victims": "Stranded motorists visible on rooftop",
            "damage": "Knee-to-waist water submerging vehicles",
            "hazards": ["Downed utility pole", "Fast-moving runoff"],
            "confidence": 91,
            "actions": ["Avoid downed power line", "Deploy swift-water rescue boat"],
        }
        mock_vision_resp = MagicMock()
        mock_vision_resp.text = json.dumps(structured_payload)
        mock_vision_client.models.generate_content.return_value = mock_vision_resp

        mock_text_resp = MagicMock()
        mock_text_resp.text = "Immediate swift-water rescue response recommended."
        mock_gemini_client.models.generate_content.return_value = mock_text_resp

        res = self.client.post(
            "/api/chat",
            data={
                "message": "Analyze this flood image",
                "image": (_make_test_png_bytes(), "flood_scene.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        va = data.get("vision_analysis")
        self.assertIsNotNone(va)
        self.assertEqual(va["disaster"], "FLOOD")
        self.assertEqual(va["severity"], "HIGH")
        self.assertEqual(va["confidence"], 91)
        self.assertEqual(len(va["actions"]), 2)


if __name__ == "__main__":
    unittest.main()
