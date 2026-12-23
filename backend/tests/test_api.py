import time
from datetime import datetime, timedelta, timezone

import jwt
import pytest

import main
from config import settings
from conftest import STRONG, auth, login, make_user
from database import get_connection
from security import create_access_token, limiter

PROFILE = {
    "id": "usr-demo-01",
    "fullName": "Asha Rao",
    "email": "asha@example.com",
    "phone": "+91 98451 66789",
    "city": "Bengaluru, Karnataka",
    "emergencyNote": "Prefer main roads after 7:30 PM.",
    "preferredMode": "walking",
    "maxAdditionalMinutes": 15,
    "safetyPreferences": {"prioritizeWellLitRoads": True},
    "notificationPreferences": {"autoNotifyStart": False},
    "privacyPreferences": {"maskHomeAddressInLinks": True},
}
CONTACT = {
    "id": "contact-1",
    "name": "Kavya Nair",
    "relationship": "Sister",
    "phone": "+91 98450 11234",
    "email": "kavya@example.com",
    "notifyOnStart": True,
    "notifyOnDeviation": True,
    "emergencyPriority": "Primary",
}
JOURNEY = {
    "routeId": "route-safest",
    "routeName": "Safety Prioritized Route",
    "source": "Indiranagar Metro Station",
    "destination": "Koramangala 4th Block",
    "mode": "walking",
    "distanceKm": 5.0,
    "durationMin": 22,
    "estimatedSafetyScore": 85,
    "riskLevel": "Moderate",
}


# ---------------------------------------------------------------- registration
class TestRegister:
    def test_register_and_login(self, client):
        user = make_user(client)
        assert user["email"] == "asha@example.com"
        data = login(client)
        assert data["token_type"] == "bearer"
        assert data["user"]["id"] == user["id"]

    def test_email_is_case_insensitive(self, client):
        make_user(client, email="Asha@Example.com")
        data = login(client, email="ASHA@example.COM")
        assert data["user"]["email"] == "asha@example.com"

    def test_duplicate_email_conflicts(self, client):
        make_user(client)
        r = client.post(
            "/api/auth/register",
            json={"fullName": "Other", "email": "ASHA@example.com", "phone": "+91 98450 11234", "password": STRONG},
        )
        assert r.status_code == 409

    @pytest.mark.parametrize(
        "password",
        ["short1", "onlyletterss", "12345678901", "Password123", "asha-password1"],
    )
    def test_weak_passwords_rejected(self, client, password):
        r = client.post(
            "/api/auth/register",
            json={"fullName": "Asha Rao", "email": "asha@example.com", "phone": "+91 98450 11234", "password": password},
        )
        assert r.status_code == 422

    def test_validation_error_does_not_echo_password(self, client):
        r = client.post(
            "/api/auth/register",
            json={"fullName": "Asha Rao", "email": "asha@example.com", "phone": "+91 98450 11234", "password": "weakpass"},
        )
        assert r.status_code == 422
        assert "weakpass" not in r.text
        assert isinstance(r.json()["detail"], str)

    def test_unknown_fields_rejected(self, client):
        r = client.post(
            "/api/auth/register",
            json={"fullName": "Asha Rao", "email": "a@example.com", "phone": "+91 98450 11234",
                  "password": STRONG, "isAdmin": True},
        )
        assert r.status_code == 422

    @pytest.mark.parametrize("name", ["<script>alert(1)</script>", "A", "Bad\x00Name"])
    def test_bad_names_rejected(self, client, name):
        r = client.post(
            "/api/auth/register",
            json={"fullName": name, "email": "a@example.com", "phone": "+91 98450 11234", "password": STRONG},
        )
        assert r.status_code == 422

    def test_bad_phone_rejected(self, client):
        r = client.post(
            "/api/auth/register",
            json={"fullName": "Asha Rao", "email": "a@example.com", "phone": "abcdefghij", "password": STRONG},
        )
        assert r.status_code == 422

    def test_password_is_hashed_not_stored(self, client):
        make_user(client)
        conn = get_connection()
        try:
            stored = conn.execute("SELECT password_hash FROM users").fetchone()[0]
        finally:
            conn.close()
        assert STRONG not in stored
        assert stored.startswith("$argon2")

    def test_register_rate_limited(self, client):
        for i in range(5):
            make_user(client, email=f"user{i}@example.com")
        r = client.post(
            "/api/auth/register",
            json={"fullName": "Asha Rao", "email": "extra@example.com", "phone": "+91 98450 11234", "password": STRONG},
        )
        assert r.status_code == 429
        assert "retry-after" in r.headers


# ----------------------------------------------------------------------- login
class TestLogin:
    def test_wrong_password_and_unknown_email_look_identical(self, client):
        make_user(client)
        wrong = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "Wrong-pass-1"})
        unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "Wrong-pass-1"})
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json() == unknown.json()

    def test_account_locks_after_repeated_failures(self, client):
        make_user(client)
        for _ in range(settings.max_failed_logins):
            limiter.clear()  # keep the per-IP throttle out of the way; this tests the account lockout
            r = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "Wrong-pass-1"})
            assert r.status_code == 401
        limiter.clear()
        # Even the correct password is refused while locked.
        r = client.post("/api/auth/login", json={"email": "asha@example.com", "password": STRONG})
        assert r.status_code == 429
        assert int(r.headers["retry-after"]) > 0

    def test_lockout_expires(self, client):
        make_user(client)
        past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        conn = get_connection()
        try:
            conn.execute("UPDATE users SET locked_until = ?, failed_login_attempts = 0", (past,))
            conn.commit()
        finally:
            conn.close()
        assert login(client)["access_token"]

    def test_successful_login_resets_failure_counter(self, client):
        make_user(client)
        client.post("/api/auth/login", json={"email": "asha@example.com", "password": "Wrong-pass-1"})
        login(client)
        conn = get_connection()
        try:
            attempts = conn.execute("SELECT failed_login_attempts FROM users").fetchone()[0]
        finally:
            conn.close()
        assert attempts == 0

    def test_login_ip_email_throttle(self, client):
        for _ in range(10):
            client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "Wrong-pass-1"})
        r = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "Wrong-pass-1"})
        assert r.status_code == 429


# ----------------------------------------------------------------------- tokens
class TestTokens:
    def test_protected_routes_require_a_token(self, client):
        for method, path in [
            ("get", "/api/auth/me"),
            ("get", "/api/journeys"),
            ("get", "/api/user/profile"),
            ("post", "/api/routes/search"),
            ("post", "/api/journeys/start"),
        ]:
            r = getattr(client, method)(path)
            assert r.status_code == 401, (method, path, r.status_code)
            assert r.headers["www-authenticate"] == "Bearer"

    def test_garbage_and_tampered_tokens_rejected(self, client, user_token):
        assert client.get("/api/auth/me", headers=auth("not-a-jwt")).status_code == 401
        head, body, sig = user_token.split(".")
        tampered = f"{head}.{body}.{sig[:-2]}xx"
        assert client.get("/api/auth/me", headers=auth(tampered)).status_code == 401

    def test_token_signed_with_other_key_rejected(self, client, user_token):
        user_id = jwt.decode(user_token, options={"verify_signature": False})["sub"]
        forged = jwt.encode(
            {"sub": user_id, "ver": 0, "iat": int(time.time()), "exp": int(time.time()) + 600,
             "iss": settings.jwt_issuer, "aud": settings.jwt_audience},
            "x" * 40, algorithm="HS256",
        )
        assert client.get("/api/auth/me", headers=auth(forged)).status_code == 401

    def test_alg_none_token_rejected(self, client, user_token):
        user_id = jwt.decode(user_token, options={"verify_signature": False})["sub"]
        unsigned = jwt.encode(
            {"sub": user_id, "ver": 0, "exp": int(time.time()) + 600,
             "iss": settings.jwt_issuer, "aud": settings.jwt_audience},
            None, algorithm="none",
        )
        assert client.get("/api/auth/me", headers=auth(unsigned)).status_code == 401

    def test_expired_token_rejected(self, client, user_token):
        claims = jwt.decode(user_token, options={"verify_signature": False})
        expired = jwt.encode(
            {**claims, "iat": int(time.time()) - 7200, "exp": int(time.time()) - 3600},
            settings.secret_key, algorithm="HS256",
        )
        assert client.get("/api/auth/me", headers=auth(expired)).status_code == 401

    def test_wrong_audience_rejected(self, client, user_token):
        claims = jwt.decode(user_token, options={"verify_signature": False})
        bad = jwt.encode({**claims, "aud": "someone-else"}, settings.secret_key, algorithm="HS256")
        assert client.get("/api/auth/me", headers=auth(bad)).status_code == 401

    def test_logout_revokes_existing_tokens(self, client, user_token):
        assert client.get("/api/auth/me", headers=auth(user_token)).status_code == 200
        assert client.post("/api/auth/logout", headers=auth(user_token)).status_code == 200
        assert client.get("/api/auth/me", headers=auth(user_token)).status_code == 401

    def test_refresh_issues_working_token(self, client, user_token):
        r = client.post("/api/auth/refresh", headers=auth(user_token))
        assert r.status_code == 200
        assert client.get("/api/auth/me", headers=auth(r.json()["access_token"])).status_code == 200

    def test_refresh_refused_after_session_limit(self, client):
        user = make_user(client)
        old = datetime.now(timezone.utc) - timedelta(hours=settings.max_session_hours + 1)
        token = create_access_token(user["id"], 0, auth_time=old)
        assert client.post("/api/auth/refresh", headers=auth(token)).status_code == 401


# --------------------------------------------------------------- change password
class TestPasswordAndAccount:
    def test_change_password_flow(self, client, user_token):
        new = "Brand-new-pass-77"
        r = client.post(
            "/api/auth/change-password",
            headers=auth(user_token),
            json={"currentPassword": STRONG, "newPassword": new},
        )
        assert r.status_code == 200
        # old token is dead, the returned one works, old password no longer logs in
        assert client.get("/api/auth/me", headers=auth(user_token)).status_code == 401
        assert client.get("/api/auth/me", headers=auth(r.json()["access_token"])).status_code == 200
        assert client.post("/api/auth/login", json={"email": "asha@example.com", "password": STRONG}).status_code == 401
        assert login(client, password=new)["access_token"]

    def test_change_password_requires_current_password(self, client, user_token):
        r = client.post(
            "/api/auth/change-password",
            headers=auth(user_token),
            json={"currentPassword": "Not-my-password-1", "newPassword": "Brand-new-pass-77"},
        )
        assert r.status_code == 403

    def test_change_password_enforces_policy_and_difference(self, client, user_token):
        weak = client.post(
            "/api/auth/change-password", headers=auth(user_token),
            json={"currentPassword": STRONG, "newPassword": "weak"},
        )
        same = client.post(
            "/api/auth/change-password", headers=auth(user_token),
            json={"currentPassword": STRONG, "newPassword": STRONG},
        )
        assert weak.status_code == 422 and same.status_code == 422

    def test_delete_account_removes_everything(self, client, user_token):
        h = auth(user_token)
        client.put("/api/user/profile", headers=h, json={"profile": PROFILE, "contacts": [CONTACT]})
        jid = client.post("/api/journeys/start", headers=h, json=JOURNEY).json()["journey"]["id"]
        client.post(f"/api/journeys/{jid}/report", headers=h, json={"category": "Broken Streetlight"})

        wrong = client.request("DELETE", "/api/user/account", headers=h, json={"password": "Wrong-pass-1"})
        assert wrong.status_code == 403
        ok = client.request("DELETE", "/api/user/account", headers=h, json={"password": STRONG})
        assert ok.status_code == 200

        conn = get_connection()
        try:
            for table in ("users", "user_profile", "trusted_contacts", "journeys", "journey_reports"):
                assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table
        finally:
            conn.close()
        assert client.get("/api/auth/me", headers=h).status_code == 401


# ---------------------------------------------------------------------- journeys
class TestJourneys:
    def test_start_complete_list_get(self, client, user_token):
        h = auth(user_token)
        started = client.post("/api/journeys/start", headers=h, json=JOURNEY)
        assert started.status_code == 201
        journey = started.json()["journey"]
        assert journey["status"] == "In Progress"
        assert journey["modeLabel"] == "Walking"

        done = client.post("/api/journeys/complete", headers=h, json={"id": journey["id"]})
        assert done.status_code == 200 and done.json()["journey"]["status"] == "Completed"

        listed = client.get("/api/journeys", headers=h).json()
        assert listed["count"] == 1
        item = listed["journeys"][0]
        # camelCase fields the React history page reads
        for key in ("routeName", "dateTime", "distanceKm", "estimatedSafetyScore", "riskLevel", "modeLabel"):
            assert key in item
        assert client.get(f"/api/journeys/{journey['id']}", headers=h).status_code == 200

    def test_users_cannot_touch_each_others_journeys(self, client, user_token):
        make_user(client, email="mallory@example.com")
        mallory = login(client, email="mallory@example.com")["access_token"]
        jid = client.post("/api/journeys/start", headers=auth(user_token), json=JOURNEY).json()["journey"]["id"]

        assert client.post("/api/journeys/complete", headers=auth(mallory), json={"id": jid}).status_code == 404
        assert client.get(f"/api/journeys/{jid}", headers=auth(mallory)).status_code == 404
        assert client.post(f"/api/journeys/{jid}/report", headers=auth(mallory),
                           json={"category": "Other"}).status_code == 404
        assert client.get("/api/journeys", headers=auth(mallory)).json()["count"] == 0

    def test_unknown_fields_are_not_stored_or_echoed(self, client, user_token):
        body = {**JOURNEY, "user_id": "someone-else", "status": "Completed", "id": "chosen-by-client"}
        j = client.post("/api/journeys/start", headers=auth(user_token), json=body).json()["journey"]
        assert j["status"] == "In Progress"
        assert j["id"] != "chosen-by-client"
        assert "user_id" not in j

    @pytest.mark.parametrize(
        "patch",
        [
            {"mode": "teleport"},
            {"source": ""},
            {"source": "<img src=x onerror=alert(1)>"},
            {"estimatedSafetyScore": 500},
            {"distanceKm": -1},
            {"source": "x" * 500},
        ],
    )
    def test_invalid_journey_rejected(self, client, user_token, patch):
        r = client.post("/api/journeys/start", headers=auth(user_token), json={**JOURNEY, **patch})
        assert r.status_code == 422

    def test_journey_id_path_is_validated(self, client, user_token):
        r = client.get("/api/journeys/..%2F..%2Fetc", headers=auth(user_token))
        assert r.status_code in (404, 422)
        r = client.get("/api/journeys/" + "a" * 100, headers=auth(user_token))
        assert r.status_code == 422

    def test_sql_injection_is_inert(self, client, user_token):
        h = auth(user_token)
        payload = {**JOURNEY, "source": "x'); DROP TABLE users;--", "destination": "y' OR '1'='1"}
        assert client.post("/api/journeys/start", headers=h, json=payload).status_code == 201
        assert client.get("/api/auth/me", headers=h).status_code == 200
        assert client.post("/api/auth/login",
                           json={"email": "asha@example.com' OR '1'='1", "password": "x"}).status_code == 422

    def test_pagination_bounds(self, client, user_token):
        h = auth(user_token)
        assert client.get("/api/journeys?limit=0", headers=h).status_code == 422
        assert client.get("/api/journeys?limit=100000", headers=h).status_code == 422
        assert client.get("/api/journeys?limit=5&offset=0", headers=h).status_code == 200

    def test_report_is_saved(self, client, user_token):
        h = auth(user_token)
        jid = client.post("/api/journeys/start", headers=h, json=JOURNEY).json()["journey"]["id"]
        r = client.post(f"/api/journeys/{jid}/report", headers=h,
                        json={"category": "Broken Streetlight", "note": "Dark stretch", "coords": [12.97, 77.59]})
        assert r.status_code == 201
        bad = client.post(f"/api/journeys/{jid}/report", headers=h,
                          json={"category": "Other", "coords": [999, 0]})
        assert bad.status_code == 422


# ------------------------------------------------------------------ route search
class TestRoutes:
    def test_search_shape_matches_frontend(self, client, user_token):
        r = client.post(
            "/api/routes/search", headers=auth(user_token),
            json={"source": "A place", "destination": "B place", "mode": "cab",
                  "travelDateTime": "2026-11-25T20:30", "maxExtraMinutes": 15, "somethingElse": 1},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["modeLabel"] == "Cab / Taxi" and data["isDemo"] is True
        assert {route["type"] for route in data["routes"]} == {"fastest", "safest"}
        assert all(route["riskLevel"] in {"Low", "Moderate", "Elevated"} for route in data["routes"])

    def test_search_rejects_bad_mode(self, client, user_token):
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "A place", "destination": "B place", "mode": "rocket"})
        assert r.status_code == 422


# ----------------------------------------------------------------------- profile
class TestProfile:
    def test_default_profile_for_new_user(self, client, user_token):
        r = client.get("/api/user/profile", headers=auth(user_token)).json()
        assert r["profile"]["email"] == "asha@example.com" and r["contacts"] == []

    def test_roundtrip_with_contact_without_email(self, client, user_token):
        h = auth(user_token)
        no_email = {**CONTACT, "id": "contact-2", "name": "Rohan Sharma", "email": ""}
        r = client.put("/api/user/profile", headers=h, json={"profile": PROFILE, "contacts": [CONTACT, no_email]})
        assert r.status_code == 200, r.text
        got = client.get("/api/user/profile", headers=h).json()
        assert [c["id"] for c in got["contacts"]] == ["contact-1", "contact-2"]
        assert got["contacts"][1]["email"] == ""
        assert got["profile"]["city"] == "Bengaluru, Karnataka"

    def test_client_cannot_set_profile_id(self, client, user_token):
        h = auth(user_token)
        me = client.get("/api/auth/me", headers=h).json()["user"]["id"]
        client.put("/api/user/profile", headers=h, json={"profile": {**PROFILE, "id": "victim-id"}, "contacts": []})
        assert client.get("/api/user/profile", headers=h).json()["profile"]["id"] == me

    def test_same_contact_id_for_two_users_does_not_collide(self, client, user_token):
        make_user(client, email="second@example.com")
        second = login(client, email="second@example.com")["access_token"]
        for token in (user_token, second):
            r = client.put("/api/user/profile", headers=auth(token), json={"profile": PROFILE, "contacts": [CONTACT]})
            assert r.status_code == 200
        for token in (user_token, second):
            assert len(client.get("/api/user/profile", headers=auth(token)).json()["contacts"]) == 1

    @pytest.mark.parametrize(
        "mutation",
        [
            lambda p, c: (p.update({"preferredMode": "hoverboard"}), c)[1],
            lambda p, c: (p.update({"maxAdditionalMinutes": 9999}), c)[1],
            lambda p, c: (p.update({"safetyPreferences": {"bad key!": True}}), c)[1],
            lambda p, c: (p.update({"safetyPreferences": {"ok": "not-a-bool-object"}}), c)[1],
            lambda p, c: (p.update({"emergencyNote": "x" * 501}), c)[1],
            lambda p, c: [dict(CONTACT, id=f"c{i}") for i in range(11)],
            lambda p, c: [CONTACT, CONTACT],
            lambda p, c: [dict(CONTACT, emergencyPriority="Boss")],
            lambda p, c: [dict(CONTACT, phone="12")],
        ],
    )
    def test_profile_validation(self, client, user_token, mutation):
        profile, contacts = dict(PROFILE), [CONTACT]
        contacts = mutation(profile, contacts)
        r = client.put("/api/user/profile", headers=auth(user_token), json={"profile": profile, "contacts": contacts})
        assert r.status_code == 422


# ---------------------------------------------------------------- hardening bits
class TestHardening:
    def test_security_headers_present(self, client):
        r = client.get("/health")
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert "default-src 'none'" in r.headers["content-security-policy"]

    def test_api_responses_are_not_cacheable(self, client, user_token):
        r = client.get("/api/journeys", headers=auth(user_token))
        assert r.headers["cache-control"] == "no-store"

    def test_cors_only_for_allowed_origins(self, client):
        ok = client.options(
            "/api/auth/login",
            headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "content-type"},
        )
        assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
        bad = client.options(
            "/api/auth/login",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
        )
        assert "access-control-allow-origin" not in bad.headers
        assert "access-control-allow-credentials" not in ok.headers

    def test_untrusted_host_rejected(self, client):
        assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400

    def test_oversized_body_rejected(self, client):
        r = client.post("/api/auth/login", content=b"x" * 30000, headers={"Content-Type": "application/json"})
        assert r.status_code == 413

    def test_error_handler_returns_generic_500(self, client, user_token, monkeypatch):
        from fastapi.testclient import TestClient

        # A journey must exist, otherwise the serializer is never called.
        client.post("/api/journeys/start", headers=auth(user_token), json=JOURNEY)

        def boom(*a, **k):
            raise RuntimeError("secret internal detail")

        monkeypatch.setattr(main, "journey_to_api", boom)
        # raise_server_exceptions=False shows what a real client would receive.
        quiet = TestClient(main.app, raise_server_exceptions=False)
        r = quiet.get("/api/journeys", headers=auth(user_token))
        assert r.status_code == 500
        assert r.json() == {"detail": "Internal server error"}
        assert "secret" not in r.text

    def test_global_rate_limit(self, client):
        codes = [client.get("/health").status_code for _ in range(305)]
        assert 429 in codes


class TestConfig:
    def test_rejects_weak_or_leaked_keys(self, monkeypatch):
        import config

        monkeypatch.setenv("SECRET_KEY", "short")
        with pytest.raises(RuntimeError):
            config.load_settings()
        monkeypatch.setenv("SECRET_KEY", "8qlDxvsckLqtSkCYxlvb-0wO6H-2TlPMFcYVwNnmnjo")
        with pytest.raises(RuntimeError, match="exposed"):
            config.load_settings()
        monkeypatch.delenv("SECRET_KEY")
        with pytest.raises(RuntimeError, match="missing"):
            config.load_settings()

    def test_production_requires_explicit_hosts_and_origins(self, monkeypatch):
        import config

        monkeypatch.setenv("SECRET_KEY", "k" * 40)
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.delenv("CORS_ORIGINS", raising=False)
        monkeypatch.delenv("ALLOWED_HOSTS", raising=False)
        with pytest.raises(RuntimeError):
            config.load_settings()
        monkeypatch.setenv("CORS_ORIGINS", "*")
        with pytest.raises(RuntimeError):
            config.load_settings()
        monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com")
        monkeypatch.setenv("ALLOWED_HOSTS", "api.example.com")
        monkeypatch.delenv("FRONTEND_BASE_URL", raising=False)
        with pytest.raises(RuntimeError, match="FRONTEND_BASE_URL"):
            config.load_settings()
        monkeypatch.setenv("FRONTEND_BASE_URL", "https://app.example.com")
        s = config.load_settings()
        assert s.is_production and not s.docs_enabled
