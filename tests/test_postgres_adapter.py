import io
import logging
import os
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

from app import SecretRedactionFilter, app
from config import Config
from database.init_db import (
    CompatRow,
    _translate_placeholders,
    get_backend_name,
    is_postgres,
    redact_db_url,
)
from database.migrate_sqlite_to_postgres import inspect_sqlite_source
from services import uv_service
from services.image_processor import validate_image


class TestPostgresAdapterAndMigrationPrep(unittest.TestCase):
    def test_01_translate_placeholders_preserves_literals_and_escapes_percent(self):
        sql = "SELECT * FROM incidents WHERE description LIKE '%flood?%' AND type = ? AND severity = ? AND note = 'it''s ok?'"
        translated = _translate_placeholders(sql)
        self.assertEqual(
            translated,
            "SELECT * FROM incidents WHERE description LIKE '%flood?%' AND type = %s AND severity = %s AND note = 'it''s ok?'",
        )
        self.assertEqual(_translate_placeholders("SELECT a % b FROM t WHERE id = ?"), "SELECT a %% b FROM t WHERE id = %s")

    def test_02_compat_row_supports_index_key_and_dict(self):
        row = CompatRow(["id", "name", "capacity"], [7, "Civic Hub", 250])
        self.assertEqual(row[0], 7)
        self.assertEqual(row[1], "Civic Hub")
        self.assertEqual(row["name"], "Civic Hub")
        self.assertEqual(dict(row), {"id": 7, "name": "Civic Hub", "capacity": 250})

    def test_03_database_url_redaction_and_log_filter(self):
        raw = "postgresql://postgres.abc:SuperSecretPass99!@aws-1-eu-west-1.pooler.supabase.com:5432/postgres?sslmode=require"
        redacted = redact_db_url(raw)
        self.assertNotIn("SuperSecretPass99!", redacted)
        self.assertIn(":***@", redacted)

        flt = SecretRedactionFilter()
        rec = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg=f"Connection failed: {raw}",
            args=(),
            exc_info=None,
        )
        flt.filter(rec)
        self.assertNotIn("SuperSecretPass99!", rec.getMessage())

    def test_04_backend_resolution_overrides_in_app_context(self):
        prev_cfg = Config.DATABASE_URL
        prev_app = app.config.get("DATABASE_URL")
        try:
            Config.DATABASE_URL = "postgresql://user:pass@localhost:5432/resq"
            app.config["DATABASE_URL"] = ""
            with app.app_context():
                self.assertFalse(is_postgres())
                self.assertEqual(get_backend_name(), "sqlite")

            app.config["DATABASE_URL"] = "postgresql://user:pass@localhost:5432/resq"
            with app.app_context():
                self.assertTrue(is_postgres())
                self.assertEqual(get_backend_name(), "postgresql")

            self.assertFalse(is_postgres("database/resq.db"))
        finally:
            Config.DATABASE_URL = prev_cfg
            if prev_app is None:
                app.config.pop("DATABASE_URL", None)
            else:
                app.config["DATABASE_URL"] = prev_app

    def test_05_migration_dry_run_validates_source_sqlite(self):
        real_db = os.path.join(Config.BASE_DIR, "database", "resq.db")
        if not os.path.exists(real_db):
            self.skipTest("database/resq.db not present")
        report = inspect_sqlite_source(real_db)
        self.assertEqual(report["integrity"], "ok")
        self.assertEqual(report["orphan_events"], 0)
        self.assertEqual(report["tables"]["incidents"]["rows"], 35)
        self.assertEqual(report["tables"]["incident_events"]["rows"], 49)
        self.assertEqual(report["tables"]["incident_archive"]["rows"], 1)
        self.assertEqual(report["tables"]["shelters"]["rows"], 5)
        self.assertEqual(report["tables"]["chat_sessions"]["rows"], 5)
        self.assertEqual(report["tables"]["users"]["rows"], 0)

    @patch("requests.get")
    def test_06_uv_401_negative_cache_prevents_repeated_calls(self, mock_get):
        uv_service.clear_uv_cache()
        resp = MagicMock()
        resp.status_code = 401
        mock_get.return_value = resp

        prev_key = Config.OPENWEATHER_API_KEY
        Config.OPENWEATHER_API_KEY = "test-owm-key"
        try:
            r1 = uv_service.get_uv_index(19.87, 75.34)
            r2 = uv_service.get_uv_index(19.87, 75.34)
            self.assertFalse(r1["available"])
            self.assertFalse(r2["available"])
            self.assertEqual(mock_get.call_count, 1)
        finally:
            Config.OPENWEATHER_API_KEY = prev_key
            uv_service.clear_uv_cache()

    def test_07_image_processor_downscales_large_png_for_low_bandwidth(self):
        buf = io.BytesIO()
        Image.new("RGB", (2000, 1200), color=(210, 80, 30)).save(buf, format="PNG")
        buf.seek(0)
        ok, img = validate_image(buf)
        self.assertTrue(ok)
        self.assertLessEqual(max(img.size), 1024)
        self.assertEqual(img.format, "JPEG")


if __name__ == "__main__":
    unittest.main()
