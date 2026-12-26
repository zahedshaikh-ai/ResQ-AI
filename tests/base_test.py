"""
tests/base_test.py
------------------
Shared unittest base fixture isolating every test class against its own
temporary SQLite database so live `database/resq.db` is never modified.
"""

import os
import tempfile
import unittest

from config import Config
from app import app
from database.init_db import init_database
from models.user import create_user
from services.rate_limiter import reset_rate_limits
from services.shelter_service import create_shelter


class IsolatedAppTestCase(unittest.TestCase):
    """Base TestCase providing an isolated SQLite database and helper utilities."""

    _orig_config_db_path = None
    _orig_config_db_url = None
    _orig_app_db_path = None
    _orig_app_db_url = None
    _orig_testing = None
    _orig_csrf = None
    _orig_ratelimit = None
    _temp_db_path = None

    @classmethod
    def setUpClass(cls):
        cls._orig_config_db_path = Config.DB_PATH
        cls._orig_config_db_url = Config.DATABASE_URL
        cls._orig_app_db_path = app.config.get("DB_PATH")
        cls._orig_app_db_url = app.config.get("DATABASE_URL")
        cls._orig_testing = app.config.get("TESTING")
        cls._orig_csrf = app.config.get("CSRF_ENABLED", True)
        cls._orig_ratelimit = app.config.get("RATELIMIT_ENABLED", True)

        tmp = tempfile.NamedTemporaryFile(prefix="resq_test_", suffix=".db", delete=False)
        cls._temp_db_path = tmp.name
        tmp.close()

        # Force isolated local SQLite during unit tests so live Supabase PostgreSQL is never modified
        Config.DATABASE_URL = ""
        app.config["DATABASE_URL"] = ""
        Config.DB_PATH = cls._temp_db_path
        app.config["DB_PATH"] = cls._temp_db_path
        app.config["TESTING"] = True
        app.config["CSRF_ENABLED"] = False
        app.config["RATELIMIT_ENABLED"] = False

        init_database(cls._temp_db_path)
        reset_rate_limits()
        cls.client = app.test_client()

    @classmethod
    def tearDownClass(cls):
        Config.DB_PATH = cls._orig_config_db_path
        Config.DATABASE_URL = cls._orig_config_db_url
        if cls._orig_app_db_path is None:
            app.config.pop("DB_PATH", None)
        else:
            app.config["DB_PATH"] = cls._orig_app_db_path

        if cls._orig_app_db_url is None:
            app.config.pop("DATABASE_URL", None)
        else:
            app.config["DATABASE_URL"] = cls._orig_app_db_url

        if cls._orig_testing is None:
            app.config.pop("TESTING", None)
        else:
            app.config["TESTING"] = cls._orig_testing

        app.config["CSRF_ENABLED"] = cls._orig_csrf
        app.config["RATELIMIT_ENABLED"] = cls._orig_ratelimit
        reset_rate_limits()

        if cls._temp_db_path:
            for suffix in ("", "-wal", "-shm"):
                p = f"{cls._temp_db_path}{suffix}"
                if os.path.exists(p):
                    try:
                        os.unlink(p)
                    except OSError:
                        pass

    def create_user_account(self, username: str, password: str, role: str = "PUBLIC_USER"):
        """Directly creates a user with requested role for RBAC test setup."""
        email = f"{username}@test.resq.local"
        return create_user(
            username=username,
            email=email,
            password=password,
            role=role,
            allow_elevated_role=True,
        )

    def login_client(self, client, username: str, password: str):
        """Authenticates a Flask test client via POST /login."""
        return client.post("/login", json={"username": username, "password": password})

    def seed_shelter(
        self,
        name: str = "Test Central Relief Hub",
        lat: float = 19.8762,
        lon: float = 75.3433,
        capacity: int = 200,
        occupied: int = 50,
        medical: int = 1,
        status: str = "OPEN",
    ):
        """Inserts a test shelter into the isolated database."""
        return create_shelter({
            "name": name,
            "latitude": lat,
            "longitude": lon,
            "address": "Sector 1 Test Relief Corridor",
            "capacity": capacity,
            "occupied": occupied,
            "medical": medical,
            "food": 1,
            "water": 1,
            "electricity": 1,
            "internet": 1,
            "status": status,
            "phone": "+91-9000000001",
        })
