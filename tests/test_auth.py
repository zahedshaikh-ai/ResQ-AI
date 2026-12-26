import re
import unittest

from app import app
from services.rate_limiter import reset_rate_limits
from tests.base_test import IsolatedAppTestCase


class TestAuthSecurityAPI(IsolatedAppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.helper = cls()
        cls.admin = cls.helper.create_user_account("root_admin", "AdminPass123!", role="ADMIN")

    def test_01_register_prevents_role_escalation(self):
        # Attempting to self-register as ADMIN or RESPONDER must still force PUBLIC_USER
        res = self.client.post("/register", json={
            "username": "new_public_op",
            "email": "new_public_op@resq.ai",
            "password": "Password123!",
            "role": "ADMIN",
        })
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertEqual(data["user"]["role"], "PUBLIC_USER")

    def test_02_register_duplicate_username_rejected(self):
        res = self.client.post("/register", json={
            "username": "new_public_op",
            "email": "different@resq.ai",
            "password": "Password123!",
        })
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.get_json().get("success"))

    def test_03_login_validation_and_session(self):
        bad_res = self.client.post("/login", json={"username": "nonexistent", "password": "WrongPassword"})
        self.assertEqual(bad_res.status_code, 401)

        good_res = self.login_client(self.client, "new_public_op", "Password123!")
        self.assertEqual(good_res.status_code, 200)
        self.assertTrue(good_res.get_json().get("success"))

        me_res = self.client.get("/api/auth/me")
        self.assertEqual(me_res.status_code, 200)
        me_data = me_res.get_json()
        self.assertTrue(me_data.get("authenticated"))
        self.assertEqual(me_data["user"]["role"], "PUBLIC_USER")

        logout_res = self.client.get("/logout")
        self.assertIn(logout_res.status_code, [200, 302])

    def test_04_admin_user_listing_and_role_promotion(self):
        # Unauthenticated cannot list users
        anon_client = app.test_client()
        self.assertEqual(anon_client.get("/api/auth/users").status_code, 401)

        # Public user cannot list users or promote roles
        pub_client = app.test_client()
        self.login_client(pub_client, "new_public_op", "Password123!")
        self.assertEqual(pub_client.get("/api/auth/users").status_code, 403)

        # Admin can list users and promote user role
        admin_client = app.test_client()
        self.login_client(admin_client, "root_admin", "AdminPass123!")
        users_res = admin_client.get("/api/auth/users")
        self.assertEqual(users_res.status_code, 200)
        users = users_res.get_json().get("users", [])
        target = next((u for u in users if u["username"] == "new_public_op"), None)
        self.assertIsNotNone(target)

        promo_res = admin_client.put(f"/api/auth/users/{target['id']}/role", json={"role": "DISPATCHER"})
        self.assertEqual(promo_res.status_code, 200)
        self.assertEqual(promo_res.get_json()["user"]["role"], "DISPATCHER")

    def test_05_csrf_protection_enforced_for_browser_sessions(self):
        prev_csrf = app.config.get("CSRF_ENABLED", True)
        app.config["CSRF_ENABLED"] = True
        try:
            browser = app.test_client()
            # Fetching dashboard injects csrf_token into session + meta tag
            dash_res = browser.get("/dashboard")
            self.assertEqual(dash_res.status_code, 200)
            html = dash_res.get_data(as_text=True)
            match = re.search(r'<meta name="csrf-token" content="([^"]+)"', html)
            self.assertIsNotNone(match, "Expected csrf-token meta tag in dashboard HTML")
            csrf_val = match.group(1)

            # Mutating request without X-CSRFToken must fail with 403
            blocked = browser.post("/api/chat/reset", json={})
            self.assertEqual(blocked.status_code, 403)

            # Mutating request with matching X-CSRFToken must succeed
            allowed = browser.post("/api/chat/reset", json={}, headers={"X-CSRFToken": csrf_val})
            self.assertEqual(allowed.status_code, 200)
        finally:
            app.config["CSRF_ENABLED"] = prev_csrf

    def test_06_rate_limiter_returns_429_and_retry_after(self):
        prev_rl = app.config.get("RATELIMIT_ENABLED", False)
        app.config["RATELIMIT_ENABLED"] = True
        reset_rate_limits()
        try:
            # /login allows 15 requests per 60s window
            got_429 = False
            retry_after = None
            for _ in range(18):
                res = self.client.post("/login", json={"username": "nobody", "password": "bad"})
                if res.status_code == 429:
                    got_429 = True
                    retry_after = res.headers.get("Retry-After")
                    break
            self.assertTrue(got_429, "Expected HTTP 429 after exceeding login rate limit")
            self.assertIsNotNone(retry_after)
        finally:
            reset_rate_limits()
            app.config["RATELIMIT_ENABLED"] = prev_rl


if __name__ == "__main__":
    unittest.main()
