import unittest

from tests.base_test import IsolatedAppTestCase


class TestUIRoutesAndSecurityHeaders(IsolatedAppTestCase):
    def test_01_index_landing_page_has_no_mock_risk(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("landing-active-incidents", html)
        self.assertIn("id=\"features\"", html)
        self.assertNotIn(">HIGH<", html)

    def test_02_dashboard_renders_all_operational_panels(self):
        res = self.client.get("/dashboard")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        required_ids = [
            "weather-section",
            "weather-forecast-strip",
            "sunset",
            "uv-index",
            "recommended-name",
            "risk",
            "inc-search-input",
            "inc-filter-severity",
            "inc-filter-status",
            "incident-detail-modal",
            "shelters-modal",
            "emergency-modal",
            "ai-copilot",
        ]
        for dom_id in required_ids:
            self.assertIn(dom_id, html, f"Missing expected DOM ID in dashboard.html: {dom_id}")

        # Verify security headers
        self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(res.headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(res.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")

    def test_03_auth_pages_and_custom_404(self):
        self.assertEqual(self.client.get("/login").status_code, 200)
        reg_res = self.client.get("/register")
        self.assertEqual(reg_res.status_code, 200)
        reg_html = reg_res.get_data(as_text=True)
        self.assertNotIn('value="ADMIN"', reg_html)

        missing_page = self.client.get("/does-not-exist-page")
        self.assertEqual(missing_page.status_code, 404)

        missing_api = self.client.get("/api/does-not-exist")
        self.assertEqual(missing_api.status_code, 404)
        self.assertEqual(missing_api.get_json().get("success"), False)


if __name__ == "__main__":
    unittest.main()
