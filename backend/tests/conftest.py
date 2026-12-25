import os
import sys
import tempfile
from pathlib import Path

# Settings are read when the app is imported, so configure the environment first.
_TMP = tempfile.mkdtemp(prefix="suraksha-test-")
os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-0123456789"
os.environ["DATABASE_PATH"] = str(Path(_TMP) / "test.db")
os.environ["CORS_ORIGINS"] = "http://localhost:3000"
os.environ["ALLOWED_HOSTS"] = "testserver,localhost"
os.environ["MAX_BODY_BYTES"] = "20000"
os.environ["SMS_PROVIDER"] = "log"
os.environ["SAFETY_DATA_ENABLED"] = "false"
os.environ["WEATHER_ENABLED"] = "false"
os.environ["FRONTEND_BASE_URL"] = "https://app.test"
os.environ["ORS_API_KEY"] = ""
# Pin the map URLs so the mocked transports in the tests do not depend on production defaults.
os.environ["ORS_BASE_URL"] = "https://ors.test/openrouteservice"
os.environ["ORS_GEOCODE_URL"] = "https://ors.test/geocode"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from database import get_connection  # noqa: E402
from security import limiter  # noqa: E402
import sms  # noqa: E402
import maps  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        conn = get_connection()
        try:
            for table in ("sms_log", "journey_shares", "journey_locations", "contact_verifications",
                          "journey_reports", "journeys", "trusted_contacts", "user_profile", "users"):
                conn.execute(f"DELETE FROM {table}")
            conn.commit()
        finally:
            conn.close()
        limiter.clear()
        provider = sms.LogProvider()
        sms.set_provider(provider)
        maps.set_client(None)
        import safety_data
        safety_data.set_client(None)
        import weather
        weather.set_client(None)
        c.sms = provider
        yield c


STRONG = "Correct-horse-42"


def make_user(client, email="asha@example.com", password=STRONG, name="Asha Rao", phone="+91 98450 11234"):
    r = client.post(
        "/api/auth/register",
        json={"fullName": name, "email": email, "phone": phone, "password": password},
    )
    assert r.status_code == 201, r.text
    return r.json()["user"]


def login(client, email="asha@example.com", password=STRONG):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def user_token(client):
    make_user(client)
    return login(client)["access_token"]