import unittest

from app import app
from tests.base_test import IsolatedAppTestCase


class TestIncidentsAPI(IsolatedAppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dispatcher_user = cls().create_user_account("inc_dispatcher", "DispPass123!", role="DISPATCHER")
        cls.public_user = cls().create_user_account("inc_public", "PubPass123!", role="PUBLIC_USER")

    def test_01_create_incident_valid(self):
        payload = {
            "type": "FLOOD",
            "severity": "HIGH",
            "description": "Flash flooding near river banks.",
            "latitude": 19.8762,
            "longitude": 75.3433,
        }
        res = self.client.post("/api/incidents", json=payload)
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertEqual(data["incident"]["type"], "FLOOD")
        TestIncidentsAPI.created_id = data["incident"]["id"]

    def test_02_create_incident_invalid_coords(self):
        res = self.client.post("/api/incidents", json={
            "type": "FIRE",
            "severity": "LOW",
            "description": "Null island test",
            "latitude": 0.0,
            "longitude": 0.0,
        })
        self.assertEqual(res.status_code, 400)

        res_lat = self.client.post("/api/incidents", json={
            "type": "FIRE",
            "severity": "LOW",
            "description": "Out of bounds",
            "latitude": 120.0,
            "longitude": 45.0,
        })
        self.assertEqual(res_lat.status_code, 400)

    def test_03_get_incidents_and_search(self):
        res = self.client.get("/api/incidents")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        incidents = data if isinstance(data, list) else data.get("incidents", [])
        self.assertGreaterEqual(len(incidents), 1)

        search_res = self.client.get("/api/incidents/search?severity=HIGH&keyword=flooding")
        self.assertEqual(search_res.status_code, 200)
        search_data = search_res.get_json()
        self.assertTrue(search_data.get("success"))
        self.assertGreaterEqual(search_data.get("count", 0), 1)

    def test_04_get_incident_detail_summary_and_timeline(self):
        inc_id = TestIncidentsAPI.created_id
        res = self.client.get(f"/api/incidents/{inc_id}")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json().get("success"))

        tl_res = self.client.get(f"/api/incidents/{inc_id}/timeline")
        self.assertEqual(tl_res.status_code, 200)
        tl_json = tl_res.get_json()
        self.assertTrue(tl_json.get("success"))

        sum_res = self.client.get(f"/api/incidents/{inc_id}/summary")
        self.assertEqual(sum_res.status_code, 200)
        self.assertIn("summary", sum_res.get_json())

    def test_05_incident_rbac_blocks_unauth_and_public_user(self):
        inc_id = TestIncidentsAPI.created_id

        # Anonymous cannot update status or delete
        unauth_put = self.client.put(f"/api/incidents/{inc_id}/status", json={"status": "IN_PROGRESS"})
        self.assertEqual(unauth_put.status_code, 401)
        unauth_del = self.client.delete(f"/api/incidents/{inc_id}")
        self.assertEqual(unauth_del.status_code, 401)

        # Public user gets 403 Forbidden
        pub_client = app.test_client()
        self.login_client(pub_client, "inc_public", "PubPass123!")
        pub_put = pub_client.put(f"/api/incidents/{inc_id}/status", json={"status": "IN_PROGRESS"})
        self.assertEqual(pub_put.status_code, 403)
        pub_del = pub_client.delete(f"/api/incidents/{inc_id}")
        self.assertEqual(pub_del.status_code, 403)

    def test_06_dispatcher_can_update_and_delete_incident(self):
        inc_id = TestIncidentsAPI.created_id
        disp_client = app.test_client()
        login_res = self.login_client(disp_client, "inc_dispatcher", "DispPass123!")
        self.assertEqual(login_res.status_code, 200)

        # Valid status transition
        res_ok = disp_client.put(
            f"/api/incidents/{inc_id}/status",
            json={"status": "IN_PROGRESS", "note": "Field unit dispatched"},
        )
        self.assertEqual(res_ok.status_code, 200)
        self.assertTrue(res_ok.get_json().get("success"))

        # Invalid status rejected with 400
        res_bad = disp_client.put(f"/api/incidents/{inc_id}/status", json={"status": "INVALID_STATUS"})
        self.assertEqual(res_bad.status_code, 400)

        # Details update & coordinate guard
        res_edit = disp_client.put(f"/api/incidents/{inc_id}", json={"severity": "CRITICAL"})
        self.assertEqual(res_edit.status_code, 200)
        res_bad_coords = disp_client.put(f"/api/incidents/{inc_id}", json={"latitude": 0.0, "longitude": 0.0})
        self.assertEqual(res_bad_coords.status_code, 400)

        # Analytics endpoint
        res_ana = disp_client.get("/api/incidents/analytics")
        self.assertEqual(res_ana.status_code, 200)
        self.assertIn("analytics", res_ana.get_json())

        # Clean deletion by dispatcher
        res_del = disp_client.delete(f"/api/incidents/{inc_id}")
        self.assertEqual(res_del.status_code, 200)

    def test_07_nonexistent_incident_returns_404(self):
        res = self.client.get("/api/incidents/999999")
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
