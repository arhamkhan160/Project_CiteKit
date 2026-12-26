"""Links and errors of the emails Supabase sends."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth.router import CONFIRMED_URL, RESET_URL
from app.main import app

EMAIL = {"email": "a@example.com"}


@pytest.mark.parametrize("path, extra, link", [
    ("signup", {"password": "secret1", "name": "A"}, CONFIRMED_URL),
    ("resend-confirmation", {}, CONFIRMED_URL),
    ("reset-password", {}, RESET_URL),
])
def test_email_links_lead_to_the_site(monkeypatch, path, extra, link):
    sent = []

    def answer(self, request, **kwargs):
        sent.append(request)
        return httpx.Response(429, request=request, json={
            "code": 429, "error_code": "over_email_send_rate_limit",
            "msg": "email rate limit exceeded"},
            headers={"x-supabase-api-version": "2024-01-01"})
    client = TestClient(app)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", answer)
    response = client.post(f"/auth/{path}", json={**EMAIL, **extra})
    assert sent[0].url.params["redirect_to"] == link
    assert response.status_code == 429 and "Try again in an hour" in response.json()["detail"]
