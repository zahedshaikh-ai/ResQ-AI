import unittest

from app import app
from tests.base_test import IsolatedAppTestCase


class TestSheltersAPI(IsolatedAppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        helper = cls()
        helper.seed_shelter("Alpha Relief Shelter", 19.8762, 75.3433, capacity=200, occupied=50, medical=1, status="OPEN")
        helper.seed_shelter("Bravo Full Shelter", 19.9000, 75.3600, capacity=100, occupied=100, medical=0, status="FULL")
        helper.create_user_account("shelter_dispatcher", "ShelterPass123!", role="DISPATCHER")
        helper.create_user_account("shelter_public", "PubPass123!", role="PUBLIC_USER")

    def test_01_get_shelters_and_nearest(self):
        res = self.client.get("/api/shelters")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertEqual(len(data["shelters"]), 2)

        nearest_res = self.client.get("/api/shelters/nearest?lat=19.8762&lon=75.3433")
        self.assertEqual(nearest_res.status_code, 200)
        nearest_data = nearest_res.get_json()
        self.assertTrue(nearest_data.get("success"))
        self.assertEqual(nearest_data["nearest_shelter"]["name"], "Alpha Relief Shelter")

    def test_02_shelter_statistics(self):
        res = self.client.get("/api/shelters/statistics")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        stats = data["statistics"]
        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["open"], 1)
        self.assertGreaterEqual(stats["available_beds"], 150)

    def test_03_shelter_rbac_enforced(self):
        payload = {
            "name": "Unauthorized Shelter",
            "latitude": 19.9100,
            "longitude": 75.3700,
            "capacity": 120,
            "occupied": 0,
        }
        self.assertEqual(self.client.post("/api/shelters", json=payload).status_code, 401)

        pub_client = app.test_client()
        self.login_client(pub_client, "shelter_public", "PubPass123!")
        self.assertEqual(pub_client.post("/api/shelters", json=payload).status_code, 403)
        self.assertEqual(pub_client.put("/api/shelters/1/capacity", json={"occupied": 60}).status_code, 403)
        self.assertEqual(pub_client.delete("/api/shelters/1").status_code, 403)

    def test_04_dispatcher_create_capacity_overflow_and_delete(self):
        disp_client = app.test_client()
        self.login_client(disp_client, "shelter_dispatcher", "ShelterPass123!")

        new_shelter = {
            "name": "Test Civic Relief Center",
            "latitude": 19.9000,
            "longitude": 75.3500,
            "address": "Sector 4 Relief Zone",
            "capacity": 250,
            "occupied": 50,
            "medical": 1,
            "food": 1,
            "water": 1,
            "electricity": 1,
            "internet": 1,
            "status": "OPEN",
            "phone": "+91-9876543210",
        }
        res_create = disp_client.post("/api/shelters", json=new_shelter)
        self.assertEqual(res_create.status_code, 201)
        created_shelter = res_create.get_json()["shelter"]
        shelter_id = created_shelter["id"]
        self.assertTrue(created_shelter["phone_is_demo"])
        self.assertFalse(created_shelter["contact_verified"])
        self.assertIn("112", created_shelter["contact_note"])

        # Valid occupancy update
        res_cap = disp_client.put(f"/api/shelters/{shelter_id}/capacity", json={"occupied": 80})
        self.assertEqual(res_cap.status_code, 200)
        self.assertEqual(res_cap.get_json()["shelter"]["occupied"], 80)

        # Overflow occupancy (> capacity) rejected
        res_overflow = disp_client.put(f"/api/shelters/{shelter_id}/capacity", json={"occupied": 9999})
        self.assertEqual(res_overflow.status_code, 400)

        # Negative occupancy rejected
        res_neg = disp_client.put(f"/api/shelters/{shelter_id}/capacity", json={"occupied": -5})
        self.assertEqual(res_neg.status_code, 400)

        # Delete shelter
        res_del = disp_client.delete(f"/api/shelters/{shelter_id}")
        self.assertEqual(res_del.status_code, 200)


if __name__ == "__main__":
    unittest.main()
