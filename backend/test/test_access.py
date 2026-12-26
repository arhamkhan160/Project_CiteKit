"""Who may do what: the checks that protect one user's data from another."""
import copy
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.auth import dependencies
from app.db.supabase import new_client
from app.main import app
from conftest import ALICE, ALICE_PROJECT, ALICE_THREAD, BOB

PROJECT = f"/projects/{ALICE_PROJECT}"
PAPER = {"doi": "10.1/x", "title": "X"}
PRIVATE = [
    ("GET", PROJECT, None),
    ("PATCH", PROJECT, {"title": "hacked"}),
    ("DELETE", PROJECT, None),
    ("GET", f"{PROJECT}/export", None),
    ("POST", f"{PROJECT}/references", PAPER),
    ("POST", f"{PROJECT}/add-reference/10.1/x", None),
    ("DELETE", f"{PROJECT}/references/10.1/x", None),
    ("GET", f"/threads/project/{ALICE_PROJECT}", None),
    ("POST", "/threads/", {"project_id": ALICE_PROJECT}),
    ("GET", f"/threads/{ALICE_THREAD}", None),
    ("PATCH", f"/threads/{ALICE_THREAD}", {"title": "hacked"}),
    ("DELETE", f"/threads/{ALICE_THREAD}", None),
    ("GET", f"/chat/{ALICE_THREAD}", None),
    ("GET", f"/chat/{ALICE_THREAD}/1", None),
    ("POST", "/chat/", {"thread_id": ALICE_THREAD, "query": "q"}),
]


@pytest.mark.parametrize("method,url,body", PRIVATE)
def test_other_users_get_404_and_change_nothing(as_user, db, method, url, body):
    before = copy.deepcopy(db.tables)
    assert as_user(BOB).request(method, url, json=body).status_code == 404
    assert {k: v for k, v in db.tables.items() if v} == before


@pytest.mark.parametrize("method,url,body", PRIVATE + [
    ("POST", "/research/", {"query": "q"}),
    ("POST", "/research/cross-ref", {"doi": "10.1/x"}),
    ("GET", "/research-network/by-doi?doi=10.1/x", None),
    ("POST", "/research-network/network", {"paper_ids": ["a"]}),
    ("GET", "/users/me", None),
    ("DELETE", "/users/me", None),
    ("POST", "/auth/logout", None),
])
def test_login_required(method, url, body):
    assert TestClient(app).request(method, url, json=body).status_code == 401


def test_owner_can_read(as_user):
    client = as_user(ALICE)
    assert client.get(PROJECT).status_code == 200
    assert client.get(f"/threads/{ALICE_THREAD}").status_code == 200


def test_each_client_acts_as_its_own_user():
    alice, bob = new_client("alice-token"), new_client("bob-token")
    assert alice.postgrest.session.headers["Authorization"] == "Bearer alice-token"
    assert bob.postgrest.session.headers["Authorization"] == "Bearer bob-token"


def test_token_verification(monkeypatch):
    key, other_key = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
    monkeypatch.setattr(
        dependencies.jwks_client, "get_signing_key_from_jwt",
        lambda token: SimpleNamespace(key=key.public_key()),
    )
    good = {"sub": ALICE, "aud": "authenticated", "exp": time.time() + 60}

    def verify(claims, signing_key=key):
        token = jwt.encode(claims, signing_key, algorithm="ES256")
        return dependencies.get_current_user(SimpleNamespace(credentials=token))

    assert verify(good)["id"] == ALICE
    no_expiry = {k: v for k, v in good.items() if k != "exp"}
    for claims, signing_key in [
        ({**good, "exp": time.time() - 60}, key),
        ({**good, "aud": "anon"}, key),
        (no_expiry, key),
        (good, other_key),
    ]:
        with pytest.raises(dependencies.HTTPException) as e:
            verify(claims, signing_key)
        assert e.value.status_code == 401


def test_unexpected_errors_are_hidden_but_readable_by_the_frontend(as_user, monkeypatch):
    def fail(*args):
        raise RuntimeError("secret detail")
    monkeypatch.setattr("app.projects.router._saved_references", fail)
    resp = as_user(ALICE).get(PROJECT, headers={"Origin": "http://localhost:5173"})
    assert resp.status_code == 500
    assert "secret" not in resp.text
    assert resp.headers["access-control-allow-origin"] == "http://localhost:5173"


@pytest.mark.parametrize("answer,expected", [
    (200, 200), (401, 401), (422, 422), (500, 503)])
def test_new_password_is_set_as_the_link_owner(as_user, monkeypatch, answer, expected):
    sent = {}

    def put(url, **kwargs):
        sent.update(kwargs, url=url)
        return SimpleNamespace(status_code=answer, ok=answer < 400,
                               json=lambda: {"msg": "Too weak"})

    monkeypatch.setattr("app.auth.router.requests.put", put)
    client = as_user(ALICE)
    resp = client.post("/auth/update-password", json={"password": "new-password"},
                       headers={"Authorization": "Bearer from-link"})
    assert resp.status_code == expected
    assert sent["headers"]["Authorization"] == "Bearer from-link"
    assert sent["url"].endswith("/auth/v1/user")
