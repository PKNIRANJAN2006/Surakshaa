"""Phase 2: maps, contact verification, SMS alerts, live tracking, SOS."""
import json
import re

import httpx
import pytest

import alerts
import geo
import maps
from scoring import score_route
import sms
from conftest import auth
from database import get_connection
from phones import to_e164

PROFILE = {
    "id": "x", "fullName": "Asha Rao", "email": "asha@example.com", "phone": "+91 98451 66789",
    "city": "Bengaluru", "emergencyNote": "", "preferredMode": "walking", "maxAdditionalMinutes": 15,
    "safetyPreferences": {}, "notificationPreferences": {}, "privacyPreferences": {"maskHomeAddressInLinks": False},
}
KAVYA = {"id": "c1", "name": "Kavya Nair", "relationship": "Sister", "phone": "+91 98450 11234",
         "email": "", "notifyOnStart": True, "notifyOnDeviation": True, "emergencyPriority": "Primary"}
ROHAN = {**KAVYA, "id": "c2", "name": "Rohan", "phone": "+91 98450 22222", "emergencyPriority": "Secondary"}

# A straight route running north-east, ~20 points.
ROUTE = [[12.9700 + i * 0.001, 77.5900 + i * 0.001] for i in range(20)]
DEST_NAME = "Koramangala 4th Block"


@pytest.fixture()
def setting():
    """Override a field of the frozen Settings object for one test."""
    from config import settings

    def _set(name, value):
        old = getattr(settings, name)
        object.__setattr__(settings, name, value)
        _restore.append((name, old))
    _restore = []
    yield _set
    for name, old in _restore:
        object.__setattr__(settings, name, old)


def start_body(**extra):
    return {"source": "Indiranagar", "destination": DEST_NAME, "mode": "walking", "routeId": "r1",
            "routeName": "Safest", "waypoints": ROUTE, **extra}


def setup_contacts(client, token, contacts=(KAVYA,), profile=PROFILE):
    r = client.put("/api/user/profile", headers=auth(token), json={"profile": profile, "contacts": list(contacts)})
    assert r.status_code == 200, r.text


def verify(client, token, contact_id):
    before = len(client.sms.outbox)
    r = client.post(f"/api/contacts/{contact_id}/verification", headers=auth(token))
    assert r.status_code == 200, r.text
    code = re.search(r"\b(\d{6})\b", client.sms.outbox[before][1]).group(1)
    r = client.post(f"/api/contacts/{contact_id}/verification/confirm", headers=auth(token), json={"code": code})
    assert r.status_code == 200, r.text


def start(client, token, **extra):
    r = client.post("/api/journeys/start", headers=auth(token), json=start_body(**extra))
    assert r.status_code == 201, r.text
    return r.json()


def token_of(url):
    return url.rsplit("/", 1)[1]


# ------------------------------------------------------------------ helpers
class TestHelpers:
    def test_phone_normalisation(self):
        assert to_e164("98450 11234") == "+919845011234"
        assert to_e164("098450 11234") == "+919845011234"
        assert to_e164("0091 98450 11234") == "+919845011234"
        assert to_e164("12345") is None and to_e164("abc") is None

    def test_sms_text_is_sanitised(self):
        out = sms.sms_safe_text("Block 4 http://evil.com call 9876543210 now")
        assert "evil" not in out and "9876543210" not in out and "Block 4" in out

    def test_geo(self):
        assert geo.distance_to_polyline_m((12.97, 77.59), ROUTE) < 1
        assert geo.distance_to_polyline_m((12.99, 77.59), ROUTE) > 1000
        assert 100 < geo.haversine_m((12.97, 77.59), (12.971, 77.59)) < 120


# ------------------------------------------------------------------ verification
class TestVerification:
    def test_unverified_contact_gets_no_alerts(self, client, user_token):
        setup_contacts(client, user_token)
        r = start(client, user_token)
        assert r["contactsVerified"] == 0 and r["contactsUnverified"] == 1
        assert client.sms.outbox == []

    def test_verify_flow_then_start_sms_with_link(self, client, user_token):
        setup_contacts(client, user_token)
        verify(client, user_token, "c1")
        assert client.get("/api/user/profile", headers=auth(user_token)).json()["contacts"][0]["verified"] is True
        r = start(client, user_token)
        to, body = client.sms.outbox[-1]
        assert to == "+919845011234"
        assert r["journey"]["trackingUrl"] in body
        assert DEST_NAME in body

    def test_wrong_code_and_attempt_limit(self, client, user_token):
        setup_contacts(client, user_token)
        client.post("/api/contacts/c1/verification", headers=auth(user_token))
        for _ in range(5):
            r = client.post("/api/contacts/c1/verification/confirm", headers=auth(user_token), json={"code": "000000"})
            assert r.status_code == 400
        r = client.post("/api/contacts/c1/verification/confirm", headers=auth(user_token), json={"code": "000000"})
        assert r.status_code == 429

    def test_client_cannot_self_verify(self, client, user_token):
        setup_contacts(client, user_token, contacts=[{**KAVYA, "verified": True}])
        assert client.get("/api/user/profile", headers=auth(user_token)).json()["contacts"][0]["verified"] is False

    def test_verification_survives_resave_but_not_number_change(self, client, user_token):
        setup_contacts(client, user_token)
        verify(client, user_token, "c1")
        setup_contacts(client, user_token)
        assert client.get("/api/user/profile", headers=auth(user_token)).json()["contacts"][0]["verified"]
        setup_contacts(client, user_token, contacts=[{**KAVYA, "phone": "+91 98450 99999"}])
        assert not client.get("/api/user/profile", headers=auth(user_token)).json()["contacts"][0]["verified"]

    def test_cannot_verify_someone_elses_contact(self, client, user_token):
        setup_contacts(client, user_token)
        client.post("/api/auth/register", json={"fullName": "Bob Lee", "email": "bob@example.com",
                                                "phone": "+91 98450 33333", "password": "Correct-horse-42"})
        bob = client.post("/api/auth/login", json={"email": "bob@example.com", "password": "Correct-horse-42"}).json()["access_token"]
        assert client.post("/api/contacts/c1/verification", headers=auth(bob)).status_code == 404

    def test_failed_send_reports_error(self, client, user_token):
        setup_contacts(client, user_token)

        class Down:
            def send(self, to, body):
                return sms.SmsResult(ok=False, error="down")
        sms.set_provider(Down())
        assert client.post("/api/contacts/c1/verification", headers=auth(user_token)).status_code == 502

    def test_phone_must_be_full_number(self, client, user_token):
        r = client.put("/api/user/profile", headers=auth(user_token),
                       json={"profile": PROFILE, "contacts": [{**KAVYA, "phone": "12345"}]})
        assert r.status_code == 422


# ------------------------------------------------------------------ events
class TestEvents:
    def test_arrival_only_to_contacts_told_at_start_and_once(self, client, user_token):
        setup_contacts(client, user_token, contacts=[KAVYA, ROHAN])
        verify(client, user_token, "c1")
        verify(client, user_token, "c2")
        j = start(client, user_token)["journey"]
        n = len(client.sms.outbox)
        r = client.post("/api/journeys/complete", headers=auth(user_token), json={"id": j["id"]})
        assert r.status_code == 200
        assert len(client.sms.outbox) == n + 2
        client.post("/api/journeys/complete", headers=auth(user_token), json={"id": j["id"]})
        assert len(client.sms.outbox) == n + 2  # idempotent

    def test_notify_on_start_flag_respected(self, client, user_token):
        setup_contacts(client, user_token, contacts=[{**KAVYA, "notifyOnStart": False}])
        verify(client, user_token, "c1")
        n = len(client.sms.outbox)
        start(client, user_token)
        assert len(client.sms.outbox) == n

    def test_notify_contacts_false_sends_nothing(self, client, user_token):
        setup_contacts(client, user_token)
        verify(client, user_token, "c1")
        n = len(client.sms.outbox)
        start(client, user_token, notifyContacts=False)
        assert len(client.sms.outbox) == n

    def test_masked_destination_not_in_sms(self, client, user_token):
        setup_contacts(client, user_token, profile={**PROFILE, "privacyPreferences": {"maskHomeAddressInLinks": True}})
        verify(client, user_token, "c1")
        start(client, user_token)
        assert DEST_NAME not in client.sms.outbox[-1][1]

    def test_daily_cap(self, client, user_token, setting):
        setup_contacts(client, user_token)
        verify(client, user_token, "c1")
        setting("sms_daily_limit_per_user", 1)
        n = len(client.sms.outbox)
        start(client, user_token)
        assert len(client.sms.outbox) == n  # verification already used the cap

    def test_sos_reaches_all_verified_even_over_cap(self, client, user_token, setting):
        setup_contacts(client, user_token, contacts=[KAVYA, ROHAN])
        verify(client, user_token, "c1")
        j = start(client, user_token)["journey"]
        setting("sms_daily_limit_per_user", 0)
        n = len(client.sms.outbox)
        r = client.post(f"/api/journeys/{j['id']}/sos", headers=auth(user_token), json={"lat": 12.98, "lon": 77.6})
        assert r.status_code == 200
        body = r.json()
        assert body["alerting"] == 1 and body["unverifiedContacts"] == 1 and body["emergencyNumber"] == "112"
        assert len(client.sms.outbox) == n + 1
        assert "112" in client.sms.outbox[-1][1] or "SOS" in client.sms.outbox[-1][1].upper()

    def test_sos_on_other_users_journey_404(self, client, user_token):
        setup_contacts(client, user_token)
        j = start(client, user_token)["journey"]
        client.post("/api/auth/register", json={"fullName": "Bob Lee", "email": "bob@example.com",
                                                "phone": "+91 98450 33333", "password": "Correct-horse-42"})
        bob = client.post("/api/auth/login", json={"email": "bob@example.com", "password": "Correct-horse-42"}).json()["access_token"]
        assert client.post(f"/api/journeys/{j['id']}/sos", headers=auth(bob), json={}).status_code == 404


# ------------------------------------------------------------------ live tracking
class TestTracking:
    def test_public_tracking_view(self, client, user_token):
        setup_contacts(client, user_token)
        r = start(client, user_token)
        j = r["journey"]
        client.post(f"/api/journeys/{j['id']}/location", headers=auth(user_token),
                    json={"lat": 12.9705, "lon": 77.5905, "accuracy": 10})
        t = client.get(f"/api/track/{token_of(j['trackingUrl'])}")  # no auth header
        assert t.status_code == 200
        d = t.json()
        assert d["traveller"] == "Asha" and d["destination"] == DEST_NAME
        assert d["lastLocation"]["lat"] == 12.9705 and not d["ended"]
        assert "email" not in str(d) and "phone" not in str(d).lower().replace("phone number", "")

    def test_masked_privacy_hides_destination_and_route(self, client, user_token):
        setup_contacts(client, user_token, profile={**PROFILE, "privacyPreferences": {"maskHomeAddressInLinks": True}})
        j = start(client, user_token)["journey"]
        d = client.get(f"/api/track/{token_of(j['trackingUrl'])}").json()
        assert d["destination"] is None and d["route"] is None

    def test_invalid_and_unknown_tokens_are_404(self, client, user_token):
        assert client.get("/api/track/" + "a" * 43).status_code == 404
        assert client.get("/api/track/short").status_code == 422 or client.get("/api/track/short").status_code == 404

    def test_link_dies_when_journey_ends_after_grace(self, client, user_token):
        setup_contacts(client, user_token)
        j = start(client, user_token)["journey"]
        tok = token_of(j["trackingUrl"])
        client.post("/api/journeys/complete", headers=auth(user_token), json={"id": j["id"]})
        d = client.get(f"/api/track/{tok}").json()
        assert d["ended"] and d["status"] == "Completed"
        conn = get_connection()
        conn.execute("UPDATE journey_shares SET expires_at = '2000-01-01T00:00:00'")
        conn.commit(); conn.close()
        assert client.get(f"/api/track/{tok}").status_code == 404

    def test_stop_sharing_revokes_and_share_can_restart_with_new_link(self, client, user_token):
        setup_contacts(client, user_token)
        j = start(client, user_token)["journey"]
        old = token_of(j["trackingUrl"])
        assert client.delete(f"/api/journeys/{j['id']}/share", headers=auth(user_token)).status_code == 200
        assert client.get(f"/api/track/{old}").status_code == 404
        new = client.post(f"/api/journeys/{j['id']}/share", headers=auth(user_token)).json()["trackingUrl"]
        assert token_of(new) != old
        assert client.get(f"/api/track/{token_of(new)}").status_code == 200
        assert client.get(f"/api/track/{old}").status_code == 404

    def test_owner_sees_link_via_get_journey(self, client, user_token):
        setup_contacts(client, user_token)
        j = start(client, user_token)["journey"]
        got = client.get(f"/api/journeys/{j['id']}", headers=auth(user_token)).json()["journey"]
        assert got["trackingUrl"] == j["trackingUrl"]

    def test_location_validation_ownership_and_state(self, client, user_token):
        setup_contacts(client, user_token)
        j = start(client, user_token)["journey"]
        url = f"/api/journeys/{j['id']}/location"
        assert client.post(url, json={"lat": 1, "lon": 1}).status_code == 401
        assert client.post(url, headers=auth(user_token), json={"lat": 120, "lon": 1}).status_code == 422
        assert client.post(url, headers=auth(user_token), json={"lat": "x", "lon": 1}).status_code == 422
        client.post("/api/journeys/complete", headers=auth(user_token), json={"id": j["id"]})
        assert client.post(url, headers=auth(user_token), json={"lat": 12.97, "lon": 77.59}).status_code == 409

    def test_location_rate_limited(self, client, user_token):
        setup_contacts(client, user_token)
        j = start(client, user_token)["journey"]
        codes = [client.post(f"/api/journeys/{j['id']}/location", headers=auth(user_token),
                             json={"lat": 12.97, "lon": 77.59}).status_code for _ in range(32)]
        assert codes[0] == 200 and codes[-1] == 429


class TestDeviation:
    def _drift(self, client, token, jid, n, lat=13.1, lon=77.59, accuracy=10):
        return [client.post(f"/api/journeys/{jid}/location", headers=auth(token),
                            json={"lat": lat, "lon": lon, "accuracy": accuracy}).json() for _ in range(n)]

    def test_alert_after_three_off_route_fixes_only_once(self, client, user_token):
        setup_contacts(client, user_token)
        verify(client, user_token, "c1")
        j = start(client, user_token)["journey"]
        n = len(client.sms.outbox)
        res = self._drift(client, user_token, j["id"], 6)
        assert [r["deviationAlertSent"] for r in res] == [False, False, True, False, False, False]
        assert len(client.sms.outbox) == n + 1

    def test_on_route_never_alerts_and_resets_counter(self, client, user_token):
        setup_contacts(client, user_token)
        verify(client, user_token, "c1")
        j = start(client, user_token)["journey"]
        n = len(client.sms.outbox)
        self._drift(client, user_token, j["id"], 2)
        self._drift(client, user_token, j["id"], 1, lat=12.9705, lon=77.5905)
        self._drift(client, user_token, j["id"], 2)
        assert len(client.sms.outbox) == n

    def test_poor_accuracy_fixes_do_not_count(self, client, user_token):
        setup_contacts(client, user_token)
        verify(client, user_token, "c1")
        j = start(client, user_token)["journey"]
        n = len(client.sms.outbox)
        self._drift(client, user_token, j["id"], 6, accuracy=900)
        assert len(client.sms.outbox) == n


# ------------------------------------------------------------------ maps (mocked ORS)
def ors_transport(calls):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert "evil" not in str(request.url)
        if request.url.path.endswith("/geocode/search"):
            return httpx.Response(200, json={"features": [
                {"geometry": {"coordinates": [77.6245, 12.9352]}, "properties": {"label": "Koramangala, Bengaluru, India"}}]})
        if "/v2/directions/" in request.url.path:
            def feat(offset, dur, kind):
                return {"geometry": {"coordinates": [[p[1] + offset, p[0]] for p in ROUTE]},
                        "properties": {"summary": {"distance": 3000 + offset * 1e5, "duration": dur},
                                       "extras": {"waytype": {"values": [[0, 19, kind]]}}}}
            return httpx.Response(200, json={"features": [feat(0, 600, 4), feat(0.001, 700, 3)]})
        return httpx.Response(404)
    return handler


class TestMaps:
    def test_demo_when_no_key(self, client, user_token):
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "A place", "destination": "B place", "mode": "walking"}).json()
        assert r["isDemo"] is True

    def test_real_routes_via_mock(self, client, user_token):
        calls = []
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(ors_transport(calls))))
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["isDemo"] is False and len(d["routes"]) == 2
        assert all(rt["scoreBasis"] == "heuristic" and len(rt["waypoints"]) >= 2 for rt in d["routes"])
        assert {rt["type"] for rt in d["routes"]} == {"fastest", "safest"}
        assert any("estimate" in n for n in d["routes"][0]["cautionNotes"])

    def test_ors_error_mapped_and_key_not_leaked(self, client, user_token):
        def handler(request):
            return httpx.Response(403, json={"error": "bad key"})
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking"})
        assert r.status_code == 502 and "key" not in r.text.lower()

    def test_no_route_is_422(self, client, user_token):
        def handler(request):
            if request.url.path.endswith("/geocode/search"):
                return httpx.Response(200, json={"features": [{"geometry": {"coordinates": [77.6, 12.9]}, "properties": {"label": "X"}}]})
            return httpx.Response(404, json={"error": {"code": 2010}})
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking"})
        assert r.status_code == 422

    def test_long_trip_retries_without_alternatives(self, client, user_token):
        """ORS refuses 'alternative routes' above 100 km (code 2004); a single route must still work."""
        inner = ors_transport([])
        bodies = []

        def handler(request):
            if "/v2/directions/" in request.url.path:
                body = json.loads(request.content)
                bodies.append(body)
                if "alternative_routes" in body:
                    return httpx.Response(400, json={"error": {"code": 2004, "message": "limit"}})
            return inner(request)

        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking"})
        assert r.status_code == 200, r.text
        # The single-route retry has no alternatives; later calls only ask for other route styles.
        assert "alternative_routes" in bodies[0] and all("alternative_routes" not in b for b in bodies[1:])

    def test_too_far_even_for_one_route_is_422(self, client, user_token):
        inner = ors_transport([])

        def handler(request):
            if "/v2/directions/" in request.url.path:
                return httpx.Response(400, json={"error": {"code": 2004, "message": "limit"}})
            return inner(request)

        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking"})
        assert r.status_code == 422 and "too far" in r.text

    def test_three_alternatives_give_a_balanced_option(self, client, user_token):
        inner = ors_transport([])

        def handler(request):
            if "/v2/directions/" in request.url.path:
                def feat(offset, dur, kind):
                    return {"geometry": {"coordinates": [[p[1] + offset, p[0]] for p in ROUTE]},
                            "properties": {"summary": {"distance": 3000 + offset * 1e5, "duration": dur},
                                           "extras": {"waytype": {"values": [[0, 19, kind]]}}}}
                return httpx.Response(200, json={"features": [feat(0, 600, 4), feat(0.001, 900, 1), feat(0.002, 700, 3)]})
            return inner(request)

        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        d = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking"}).json()
        types = [r["type"] for r in d["routes"]]
        assert types.count("fastest") == 1 and types.count("balanced") == 1 and len(set(r["id"] for r in d["routes"])) == len(d["routes"])
        assert sum(r["isRecommended"] for r in d["routes"]) == 1

    def test_place_lookup_prefers_nearby(self, client, user_token):
        calls = []
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(ors_transport(calls))))
        client.get("/api/places/search?q=Koramangala&lat=12.97&lon=77.64", headers=auth(user_token))
        geo = [c for c in calls if c.url.path.endswith("/search")][-1]
        assert geo.url.params["focus.point.lat"] == "12.97" and geo.url.params["focus.point.lon"] == "77.64"
        # A typed destination is NOT pulled towards the start: that moved names to the wrong city.
        calls.clear()
        client.post("/api/routes/search", headers=auth(user_token),
                    json={"source": "Home", "destination": "Koramangala", "mode": "walking",
                          "sourceCoords": [12.9784, 77.6408]})
        geo = [c for c in calls if c.url.path.endswith("/search")][-1]
        assert "focus.point.lat" not in geo.url.params

    def test_unknown_place_is_422(self, client, user_token):
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"features": []}))))
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Nowhereville", "destination": "Koramangala", "mode": "walking"})
        assert r.status_code == 422

    def test_place_search(self, client, user_token):
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(ors_transport([]))))
        r = client.get("/api/places/search?q=Koramangala", headers=auth(user_token)).json()
        assert r["enabled"] and r["places"][0]["label"].startswith("Koramangala")
        assert client.get("/api/places/search?q=K", headers=auth(user_token)).status_code == 422
        assert client.get("/api/places/search?q=abc").status_code == 401

    def test_safety_heuristic_bounds_and_night(self):
        day = score_route(main=1.0, isolated=0.0, dark=0.0)["score"]
        night = score_route(main=1.0, isolated=0.0, dark=1.0)["score"]
        assert night < day and 20 <= night <= 97 and 20 <= day <= 97


# ------------------------------------------------------------------ twilio provider
class TestTwilio:
    def test_request_shape_and_failure(self, setting):
        seen = {}

        def handler(request):
            seen["url"] = str(request.url)
            seen["auth"] = request.headers.get("authorization", "")
            seen["body"] = request.content.decode()
            return httpx.Response(201, json={"sid": "SM123"})
        setting("twilio_account_sid", "AC123")
        setting("twilio_auth_token", "tok")
        setting("twilio_from_number", "+15550001111")
        setting("twilio_messaging_service_sid", "")
        p = sms.TwilioProvider(transport=httpx.MockTransport(handler))
        res = p.send("+919845011234", "hello")
        assert res.ok and res.provider_id == "SM123"
        assert "/Accounts/AC123/Messages.json" in seen["url"] and seen["auth"].startswith("Basic ")
        assert "To=%2B919845011234" in seen["body"]

        bad = sms.TwilioProvider(transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"message": "bad"})))
        assert not bad.send("+919845011234", "x").ok


# ------------------------------------------------------------------ map-data safety score
import safety_data  # noqa: E402


def overpass_handler(elements, status=200):
    def handler(request: httpx.Request) -> httpx.Response:
        assert "data=" in request.content.decode()
        return httpx.Response(status, json={"elements": elements})
    return handler


def lamps(n):
    return [{"type": "node", "id": i, "tags": {"highway": "street_lamp"}} for i in range(n)]


def ways(lit, unlit):
    return ([{"type": "way", "id": 100 + i, "tags": {"highway": "residential", "lit": "yes"}} for i in range(lit)]
            + [{"type": "way", "id": 200 + i, "tags": {"highway": "path", "lit": "no"}} for i in range(unlit)])


def ctx_for(elements):
    c = safety_data.SafetyDataClient(transport=httpx.MockTransport(overpass_handler(elements)))
    return c.route_context(ROUTE)


def total(ctx, dark=True, **kw):
    """The 0-100 safety score for a route with ordinary roads, in this map-data context."""
    return score_route(main=0.7, isolated=0.1, ctx=ctx, dark=float(dark), **kw)["score"]


def dims(ctx, dark=True, **kw):
    return {d["key"]: d for d in score_route(main=0.7, isolated=0.1, ctx=ctx, dark=float(dark), **kw)["dimensions"]}


class TestSafetyData:
    def test_sun_position(self):
        assert safety_data.is_dark("2026-12-13T21:00", 12.97, 77.59)
        assert not safety_data.is_dark("2026-12-13T12:00", 12.97, 77.59)

    def test_well_lit_route_beats_unlit_route_at_night(self):
        good = ctx_for(lamps(40) + ways(8, 0))
        bad = ctx_for(ways(1, 8))
        assert total(good) > total(bad)

    def test_lighting_matters_less_in_daylight(self):
        bad = ctx_for(ways(0, 8))
        assert total(bad, dark=False) > total(bad, dark=True)

    def test_suspicious_surroundings_reduce_points(self):
        calm = ctx_for(lamps(30))
        risky = ctx_for(lamps(30) + [
            {"type": "node", "id": 900, "tags": {"amenity": "bar"}},
            {"type": "way", "id": 901, "tags": {"abandoned": "yes", "building": "yes"}},
            {"type": "way", "id": 902, "tags": {"landuse": "construction"}},
        ])
        assert total(risky) < total(calm)
        detail = dims(risky)["surroundings"]["detail"]
        assert "abandoned or construction" in detail and "bar or alcohol" in detail

    def test_police_nearby_adds_points(self):
        assert total(ctx_for([{"type": "node", "id": 5, "tags": {"amenity": "police"}}])) > total(ctx_for([]))

    def test_missing_map_data_is_not_punished(self):
        # Without map data only road type and daylight are rated; nothing is guessed about the rest.
        result = score_route(main=0.7, isolated=0.1, ctx=None, dark=1.0)
        assert {d["key"] for d in result["dimensions"]} == {"roads", "lighting"}

    def test_overpass_failure_falls_back_with_note(self):
        c = safety_data.SafetyDataClient(transport=httpx.MockTransport(overpass_handler([], status=504)))
        ctx = c.route_context(ROUTE)
        assert not ctx.available and any("could not be loaded" in n for n in ctx.notes)
        assert total(ctx, dark=False) == score_route(main=0.7, isolated=0.1, ctx=None, dark=0.0)["score"]

    def test_user_reports_near_route_reduce_points(self, client, user_token):
        setup_contacts(client, user_token)
        j = start(client, user_token)["journey"]
        client.post(f"/api/journeys/{j['id']}/report", headers=auth(user_token),
                    json={"category": "Broken Streetlight", "note": "dark", "coords": [12.9705, 77.5905]})
        ctx = ctx_for([])
        assert ctx.reports
        assert total(ctx) < total(dataclasses.replace(ctx, reports=[]))

    def test_api_route_carries_factors_and_real_lighting(self, client, user_token, setting):
        setting("safety_data_enabled", True)
        safety_data.set_client(safety_data.SafetyDataClient(
            transport=httpx.MockTransport(overpass_handler(lamps(40) + ways(8, 0)))))
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(ors_transport([]))))
        d = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking",
                              "travelDateTime": "2026-12-13T21:30"}).json()
        route = d["routes"][0]
        assert route["scoreBasis"] == "map-data" and route["lightingCoveragePct"] == 100
        assert any(f["label"] == "Daylight and lighting" for f in route["safetyFactors"])
        assert {d["key"] for d in route["dimensions"]} >= {"roads", "lighting", "people", "signal"}


class TestSilentWatchdog:
    def _age(self, minutes):
        from datetime import timedelta
        from common import utcnow
        old = (utcnow() - timedelta(minutes=minutes)).isoformat()
        conn = get_connection()
        conn.execute("UPDATE journeys SET last_location_at = ?, started_at = ?", (old, old))
        conn.commit(); conn.close()

    def test_silent_journey_texts_contacts_once_and_resets_on_new_fix(self, client, user_token):
        import live
        setup_contacts(client, user_token)
        verify(client, user_token, "c1")
        j = start(client, user_token)["journey"]
        url = f"/api/journeys/{j['id']}/location"
        client.post(url, headers=auth(user_token), json={"lat": 12.9705, "lon": 77.5905, "accuracy": 8})
        assert live.check_silent_journeys() == 0           # fresh fix: nothing to report
        self._age(15)
        n = len(client.sms.outbox)
        assert live.check_silent_journeys() == 1
        assert len(client.sms.outbox) == n + 1 and "no location update" in client.sms.outbox[-1][1]
        assert live.check_silent_journeys() == 0           # only once
        client.post(url, headers=auth(user_token), json={"lat": 12.9706, "lon": 77.5906, "accuracy": 8})
        self._age(15)
        assert live.check_silent_journeys() == 1           # alert re-arms after contact is restored

    def test_completed_journeys_are_ignored(self, client, user_token):
        import live
        setup_contacts(client, user_token)
        j = start(client, user_token)["journey"]
        client.post(f"/api/journeys/{j['id']}/location", headers=auth(user_token), json={"lat": 12.97, "lon": 77.59})
        client.post("/api/journeys/complete", headers=auth(user_token), json={"id": j["id"]})
        self._age(30)
        assert live.check_silent_journeys() == 0


class TestSegmentsAndFacilities:
    LONG = [[12.9700 + i * 0.0005, 77.5900 + i * 0.0005] for i in range(40)]   # ~3 km

    def _ctx(self, elements):
        c = safety_data.SafetyDataClient(transport=httpx.MockTransport(overpass_handler(elements)))
        return c.route_context(self.LONG)

    def test_facilities_are_listed_with_position_and_type(self):
        els = [
            {"type": "node", "id": 1, "lat": 12.9800, "lon": 77.6000, "tags": {"amenity": "police", "name": "Indiranagar PS"}},
            {"type": "way", "id": 2, "center": {"lat": 12.9810, "lon": 77.6010}, "tags": {"amenity": "hospital"}},
            {"type": "node", "id": 3, "lat": 12.9790, "lon": 77.5990, "tags": {"highway": "bus_stop"}},
        ]
        f = safety_data.facilities_for(self.LONG, self._ctx(els))
        assert {x["type"] for x in f[:2]} == {"police", "hospital"} and f[2]["type"] == "transit"
        police = next(x for x in f if x["type"] == "police")
        assert police["name"] == "Indiranagar PS" and len(police["coords"]) == 2 and "m from the route" in police["distanceText"]
        assert safety_data.facilities_for(self.LONG, None) == []

    def test_segments_cover_route_and_differ_by_local_data(self):
        # Streetlights only in the first third; an abandoned site only in the last third.
        els = [{"type": "node", "id": i, "lat": 12.9700 + i * 0.0003, "lon": 77.5900 + i * 0.0003,
                "tags": {"highway": "street_lamp"}} for i in range(12)]
        els.append({"type": "node", "id": 900, "lat": 12.9895, "lon": 77.6095, "tags": {"abandoned": "yes"}})
        segs = safety_data.build_segments(self.LONG, [[0, 39, 3]], self._ctx(els), dark=True)
        assert 3 <= len(segs) <= 8
        assert abs(sum(s["lengthKm"] for s in segs) - 3.0) < 0.5
        assert segs[0]["score"] > segs[-1]["score"]
        assert any("abandoned" in n for n in segs[-1]["notes"])
        assert all(len(s["path"]) >= 2 and s["risk"] in {"Low", "Moderate", "Elevated"} for s in segs)

    def test_segments_without_map_data_are_unknown_not_bad(self):
        segs = safety_data.build_segments(self.LONG, [[0, 39, 3]], None, dark=False)
        assert segs and all(s["lighting"] == "Unknown" for s in segs)

    def test_api_returns_segments_and_facilities(self, client, user_token, setting):
        setting("safety_data_enabled", True)
        els = lamps(5) + [{"type": "node", "id": 77, "lat": 12.9705, "lon": 77.5905, "tags": {"amenity": "police"}}]
        safety_data.set_client(safety_data.SafetyDataClient(transport=httpx.MockTransport(overpass_handler(els))))
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(ors_transport([]))))
        d = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking"}).json()
        r = d["routes"][0]
        assert r["segments"] and r["safetyFacilities"][0]["type"] == "police"


# ------------------------------------------------------------------ many options, darkness, weather
import weather as weather_mod  # noqa: E402
import dataclasses  # noqa: E402
from datetime import datetime, timezone  # noqa: E402


def variant_transport(offsets):
    """ORS mock for a long trip: alternatives refused, each route style follows different roads."""
    inner = ors_transport([])
    seen = []

    def handler(request):
        if "/v2/directions/" in request.url.path:
            body = json.loads(request.content)
            seen.append(body)
            if "alternative_routes" in body:
                return httpx.Response(400, json={"error": {"code": 2004, "message": "limit"}})
            key = body.get("preference", "fastest")
            if body.get("options"):
                key = "avoid-" + body["options"]["avoid_features"][0]
            off = offsets.get(key, 0)
            return httpx.Response(200, json={"features": [{
                "geometry": {"coordinates": [[p[1] + off, p[0]] for p in ROUTE]},
                "properties": {"summary": {"distance": 3000 + off * 1e5, "duration": 600 + off * 1e4},
                               "extras": {"waytype": {"values": [[0, 19, 4 if key == "fastest" else 3]]}}}}]})
        return inner(request)
    return handler, seen


class TestManyOptions:
    def test_long_trip_still_gets_several_distinct_routes(self, client, user_token):
        handler, seen = variant_transport({"shortest": 0.02, "recommended": 0.04, "avoid-highways": 0.06})
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "cab"})
        assert r.status_code == 200, r.text
        routes = r.json()["routes"]
        assert len(routes) == 4
        assert len({rt["id"] for rt in routes}) == 4
        assert sum(rt["isRecommended"] for rt in routes) == 1
        assert {"fastest", "safest", "balanced"} <= {rt["type"] for rt in routes}
        assert len(seen) <= 2 + maps.MAX_EXTRA_REQUESTS  # alternatives try, plain route, then the extra styles

    def test_duplicate_routes_are_dropped(self, client, user_token):
        handler, _ = variant_transport({})  # every style returns the same roads
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        r = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "cab"})
        assert r.status_code == 200 and len(r.json()["routes"]) == 1

    def test_cards_carry_comparison_values(self, client, user_token):
        handler, _ = variant_transport({"shortest": 0.02})
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        card = client.post("/api/routes/search", headers=auth(user_token),
                           json={"source": "Indiranagar", "destination": "Koramangala", "mode": "cab",
                                 "travelDateTime": "2026-12-13T22:00"}).json()["routes"][0]
        for key in ("darkSharePct", "mainRoadPct", "isolatedPct", "scorePointsGained", "scorePointsLost",
                    "reportCount", "worstSegment", "arrivesAt", "weather"):
            assert key in card
        assert card["darkSharePct"] == 100 and re.fullmatch(r"\d\d:\d\d", card["arrivesAt"]) and card["safetyRank"] == 1


class TestDarknessAlongTheTrip:
    def test_trip_that_ends_after_sunset_is_partly_dark(self):
        # Bengaluru sunset is about 18:05 local. Leaving 17:30 for a 90 min trip crosses dusk.
        pts = [[12.97 + i * 0.01, 77.59] for i in range(30)]
        profile = safety_data.darkness_profile(pts, "2026-12-13T17:30", 90 * 60)
        share = safety_data.dark_share(profile)
        assert profile[0] is False and profile[-1] is True and 0 < share < 1

    def test_midday_and_midnight_trips(self):
        pts = [[12.97, 77.59], [13.0, 77.6]]
        assert safety_data.dark_share(safety_data.darkness_profile(pts, "2026-12-13T12:00", 1800)) == 0
        assert safety_data.dark_share(safety_data.darkness_profile(pts, "2026-12-13T23:30", 1800)) == 1

    def test_penalty_grows_with_dark_share(self):
        ctx = ctx_for(lamps(20) + ways(1, 6))
        scores = [total(ctx, dark=d) for d in (0.0, 0.5, 1.0)]
        assert scores[0] > scores[1] > scores[2]
        assert total(ctx, dark=True) == total(ctx, dark=1.0)

    def test_segments_follow_the_dark_profile(self):
        long_route = [[12.97 + i * 0.002, 77.59] for i in range(40)]
        segs = safety_data.build_segments(long_route, [[0, 39, 3]], None, 0.5, dark_profile=[False] * 6 + [True] * 6)
        assert segs[0]["dark"] is False and segs[-1]["dark"] is True and segs[0]["score"] > segs[-1]["score"]


class TestLongRouteSampling:
    LONG = [[12.0 + i * 0.05, 76.5 + i * 0.01] for i in range(40)]  # ~215 km

    def test_long_trip_is_sampled_not_skipped(self):
        queries = []

        def handler(request):
            queries.append(request.content.decode())
            return httpx.Response(200, json={"elements": lamps(30) + ways(8, 2)})
        c = safety_data.SafetyDataClient(transport=httpx.MockTransport(handler))
        ctx = c.route_context(self.LONG)
        assert ctx.available and ctx.sampled_km and ctx.sampled_km < ctx.total_km
        assert len(queries) == 1  # one combined request, not one per stretch
        assert any("sample stretches" in n for n in ctx.notes)

    def test_windows_are_spread_along_the_route(self):
        windows, km = safety_data.sample_windows(self.LONG)
        assert len(windows) == safety_data.SAMPLE_WINDOWS and km > 5
        assert windows[0][0][0] < windows[-1][0][0]


class TestWeather:
    @staticmethod
    def forecast(code=0, rain=0.0, vis=20000, gust=10.0, when=None):
        when = when or datetime.now(timezone.utc)
        hour = when.strftime("%Y-%m-%dT%H:00")

        def handler(request):
            n = len(request.url.params["latitude"].split(","))
            one = {"hourly": {"time": [hour], "precipitation": [rain], "weather_code": [code],
                              "visibility": [vis], "wind_gusts_10m": [gust]}}
            return httpx.Response(200, json=[one] * n if n > 1 else one)
        return handler

    def samples(self, **kw):
        now = datetime.now(timezone.utc)
        c = weather_mod.WeatherClient(transport=httpx.MockTransport(self.forecast(when=now, **kw)))
        return c.along_route(ROUTE, now, 0)

    def test_clear_weather_changes_nothing(self):
        r = weather_mod.assess(self.samples(), "walking")
        assert r["available"] and r["reasons"] == [] and r["penalty"] == 0 and r["severity"] == 0

    def test_heavy_rain_hurts_walkers_more_than_cab_riders(self):
        walk = weather_mod.assess(self.samples(code=65, rain=9.0), "walking")["penalty"]
        cab = weather_mod.assess(self.samples(code=65, rain=9.0), "cab")["penalty"]
        assert walk > cab > 0

    def test_storm_fog_and_wind_are_listed(self):
        r = weather_mod.assess(self.samples(code=95, rain=12, vis=300, gust=80), "scooter")
        text = " ".join(r["reasons"])
        assert "thunderstorm" in text and "Fog" in text and "gusts" in text and r["penalty"] <= 70

    def test_rain_with_no_shelter_scores_lower_than_rain_with_shelter(self):
        wx = weather_mod.assess(self.samples(code=65, rain=9.0), "walking")
        bare = ctx_for(lamps(10))
        sheltered = ctx_for(lamps(10) + [node(i, highway="bus_stop") for i in range(12)]
                            + [node(20 + i, shop="convenience") for i in range(8)])
        assert dims(sheltered, wx=wx)["shelter"]["score"] > dims(bare, wx=wx)["shelter"]["score"]
        assert total(sheltered, wx=wx) > total(bare, wx=wx)
        assert "shelter" not in dims(bare)          # dry weather: shelter is not part of the score

    def test_unavailable_forecast_is_not_an_error(self):
        c = weather_mod.WeatherClient(transport=httpx.MockTransport(lambda req: httpx.Response(500)))
        r = weather_mod.assess(c.along_route(ROUTE, datetime.now(timezone.utc), 600), "walking")
        assert r["available"] is False and r["note"]

    def test_dates_outside_the_forecast_window_are_skipped(self):
        c = weather_mod.WeatherClient(transport=httpx.MockTransport(self.forecast()))
        far = datetime(2031, 1, 1, tzinfo=timezone.utc)
        assert c.along_route(ROUTE, far, 600) is None

    def test_weather_lowers_the_card_score(self):
        opt = [{"points": ROUTE, "distance_m": 3000, "duration_s": 600, "waytypes": [[0, 19, 3]]}]
        wx = weather_mod.assess(self.samples(code=65, rain=9.0), "walking")
        dry = maps.build_route_response(opt, "walking", "Walking", False)[0]
        wet = maps.build_route_response(opt, "walking", "Walking", False, weather=[wx])[0]
        assert wet["estimatedSafetyScore"] < dry["estimatedSafetyScore"]
        assert wet["weather"]["label"] == "Heavy rain" and wet["weather"]["impactPoints"] < 0


# ------------------------------------------------------------------ places around the route
def node(i, **tags):
    return {"type": "node", "id": 900 + i, "lat": 12.975, "lon": 77.595, "tags": tags}


class TestSurroundings:
    def test_busy_surroundings_score_higher_than_empty_ones(self):
        busy = ctx_for(lamps(12) + [node(i, shop="convenience") for i in range(6)]
                       + [node(10 + i, amenity="cafe") for i in range(4)])
        bare = ctx_for(lamps(12))
        assert total(busy) > total(bare)
        assert dims(busy)["people"]["score"] > dims(bare)["people"]["score"]

    def test_open_24_7_places_and_cameras_are_counted(self):
        ctx = ctx_for(lamps(12) + [node(1, amenity="pharmacy", opening_hours="24/7"),
                                   node(2, man_made="surveillance")])
        detail = dims(ctx)["people"]["detail"]
        assert "24/7" in detail and "camera" in detail

    def test_farmland_lowers_and_housing_raises(self):
        homes = ctx_for(lamps(12) + [node(i, landuse="residential") for i in range(4)])
        fields = ctx_for(lamps(12) + [node(i, landuse="farmland") for i in range(4)])
        assert dims(homes)["surroundings"]["score"] > dims(fields)["surroundings"]["score"]
        assert total(homes) > total(fields)

    def test_sparse_area_has_weaker_signal_estimate(self):
        town = ctx_for(lamps(30) + [node(i, shop="convenience") for i in range(10)])
        empty = ctx_for([])
        assert dims(town)["signal"]["score"] > dims(empty)["signal"]["score"]
        assert "not from a coverage map" in dims(empty)["signal"]["detail"]

    def test_one_very_weak_side_pulls_the_score_down(self):
        ctx = ctx_for(lamps(20) + ways(4, 4))
        day = score_route(main=0.5, isolated=0.2, ctx=ctx, dark=0.0)
        night = score_route(main=0.5, isolated=0.2, ctx=ctx, dark=1.0)
        assert night["score"] < day["score"]
        assert any(f["label"].startswith("Weakest link") for f in night["factors"] + day["factors"])

    def test_facilities_mark_24_7_only_when_tagged(self):
        ctx = ctx_for([node(1, amenity="fuel", name="Night Pump", opening_hours="24/7"),
                       node(2, amenity="fuel", name="Day Pump", opening_hours="Mo-Su 06:00-22:00"),
                       node(3, railway="station", name="City Junction"),
                       node(4, amenity="police")])
        by_name = {f["name"]: f for f in safety_data.facilities_for(ROUTE, ctx)}
        assert by_name["Night Pump"]["open24"] is True and by_name["Day Pump"]["open24"] is False
        assert by_name["City Junction"]["type"] == "transit" and by_name["City Junction"]["typeLabel"] == "Railway station"
        assert by_name["Police station"]["hours"] == "Hours not mapped"

    def test_next_overpass_server_is_tried_when_one_fails(self, setting):
        setting("overpass_url", "https://one.test/api,https://two.test/api")
        hosts = []

        def handler(request):
            hosts.append(request.url.host)
            return httpx.Response(504) if request.url.host == "one.test" else httpx.Response(200, json={"elements": lamps(5)})
        c = safety_data.SafetyDataClient(transport=httpx.MockTransport(handler))
        ctx = c.route_context(ROUTE)
        assert ctx.available and hosts == ["one.test", "two.test"]


class TestSurfaceAndDifference:
    def test_unpaved_share_lowers_score(self):
        opt = {"points": ROUTE, "distance_m": 3000, "duration_s": 600, "waytypes": [[0, 19, 3]]}
        paved = maps.build_route_response([{**opt, "surface": [[0, 19, 1]]}], "walking", "Walking", False)[0]
        dirt = maps.build_route_response([{**opt, "surface": [[0, 19, 11]]}], "walking", "Walking", False)[0]
        assert dirt["estimatedSafetyScore"] < paved["estimatedSafetyScore"] and dirt["unpavedPct"] == 100

    def test_cards_say_how_different_each_route_is(self, client, user_token):
        handler, _ = variant_transport({"shortest": 0.02})
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        routes = client.post("/api/routes/search", headers=auth(user_token),
                             json={"source": "Indiranagar", "destination": "Koramangala", "mode": "cab"}).json()["routes"]
        by_type = {r["type"]: r["differsFromFastestPct"] for r in routes}
        assert by_type["fastest"] == 0 and max(by_type.values()) > 50


class TestRankingAndCandidates:
    def test_cards_are_listed_safest_first_with_ranks(self, client, user_token):
        handler, _ = variant_transport({"shortest": 0.02, "recommended": 0.04})
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        routes = client.post("/api/routes/search", headers=auth(user_token),
                             json={"source": "Indiranagar", "destination": "Koramangala", "mode": "cab"}).json()["routes"]
        assert [r["safetyRank"] for r in routes] == sorted(r["safetyRank"] for r in routes)
        assert routes[0]["type"] == "safest" and routes[0]["isRecommended"]
        scores = [r["estimatedSafetyScore"] for r in routes]
        assert scores == sorted(scores, reverse=True)
        assert sum(r["isFastest"] for r in routes) == 1

    def test_side_routes_are_requested_through_a_point_beside_the_line(self):
        a, b = maps.Place("A", 12.90, 77.50), maps.Place("B", 12.90, 77.70)
        left, right = maps._side_point(a, b, 1), maps._side_point(a, b, -1)
        assert left[0] > 12.90 > right[0] and abs(left[0] - 12.90) > 0.01
        assert abs(left[1] - 77.60) < 0.01  # beside the middle of the line, not towards either end

    def test_detours_through_a_side_point_are_asked_for(self, client, user_token):
        handler, seen = variant_transport({})
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(handler)))
        client.post("/api/routes/search", headers=auth(user_token),
                    json={"source": "Indiranagar", "destination": "Koramangala", "mode": "cab"})
        assert any(len(b["coordinates"]) == 3 for b in seen)


class TestScoresSpreadOut:
    def _score(self, elements, way):
        opt = {"points": TestSegmentsAndFacilities.LONG, "distance_m": 3000, "duration_s": 900,
               "waytypes": [way], "surface": []}
        ctx = safety_data.SafetyDataClient(
            transport=httpx.MockTransport(overpass_handler(elements))).route_context(TestSegmentsAndFacilities.LONG)
        return maps.build_route_response([opt], "walking", "Walking", True, [ctx])[0]["estimatedSafetyScore"]

    def test_routes_with_very_different_surroundings_are_clearly_apart(self):
        good = self._score(lamps(40) + [node(i, shop="convenience") for i in range(12)], [0, 39, 3])
        middle = self._score(lamps(10) + [node(i, shop="convenience") for i in range(3)], [0, 39, 3])
        track = self._score([], [0, 39, 4])
        assert good - middle >= 8 and middle - track >= 8

    def test_a_route_with_one_bad_stretch_loses_to_an_even_one(self):
        els = lamps(12)                      # lamps along the first third only
        even = self._score(lamps(40), [0, 39, 3])
        lopsided = self._score(els, [0, 39, 3])
        assert even > lopsided


class TestPinsShowWhereTheyAre:
    def test_typed_places_report_the_address_they_were_matched_to(self, client, user_token):
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(ors_transport([]))))
        d = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking"}).json()
        assert d["source"]["matched"] is True and d["destination"]["matched"] is True
        assert d["source"]["area"] and d["source"]["label"] == "Indiranagar"

    def test_picked_places_are_not_flagged(self, client, user_token):
        maps.set_client(maps.MapsClient(transport=httpx.MockTransport(ors_transport([]))))
        d = client.post("/api/routes/search", headers=auth(user_token),
                        json={"source": "Indiranagar", "destination": "Koramangala", "mode": "walking",
                              "sourceCoords": [12.97, 77.59], "destinationCoords": [12.93, 77.62]}).json()
        assert d["source"]["matched"] is False and d["destination"]["matched"] is False


class TestActiveJourney:
    def test_none_when_nothing_is_running(self, client, user_token):
        r = client.get("/api/journeys/active", headers=auth(user_token))
        assert r.status_code == 200 and r.json() == {"journey": None}

    def test_running_journey_comes_back_with_its_route(self, client, user_token):
        j = start(client, user_token)["journey"]
        for _ in range(2):   # asking again, as a page refresh does, gives the same journey
            got = client.get("/api/journeys/active", headers=auth(user_token)).json()["journey"]
            assert got["id"] == j["id"] and got["status"] == "In Progress"
            assert got["waypoints"] == ROUTE and got["trackingUrl"]

    def test_completed_journey_is_no_longer_active(self, client, user_token):
        j = start(client, user_token)["journey"]
        client.post("/api/journeys/complete", headers=auth(user_token), json={"id": j["id"]})
        assert client.get("/api/journeys/active", headers=auth(user_token)).json() == {"journey": None}

    def test_abandoned_journey_is_not_active(self, client, user_token):
        j = start(client, user_token)["journey"]
        conn = get_connection()
        conn.execute("UPDATE journeys SET started_at = '2020-01-01T00:00:00+00:00' WHERE id = ?", (j["id"],))
        conn.commit(); conn.close()
        assert client.get("/api/journeys/active", headers=auth(user_token)).json() == {"journey": None}

    def test_needs_sign_in(self, client):
        assert client.get("/api/journeys/active").status_code == 401