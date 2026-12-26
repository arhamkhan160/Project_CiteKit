import os

# Set before the app is imported. These override .env, so tests can never
# reach a real database or spend real API quota.
os.environ.update(
    SUPABASE_URL="http://supabase.test",
    SUPABASE_KEY="anon-key",
    SUPABASE_SERVICE_ROLE_KEY="service-key",
    GROQ_API_KEY="groq-key",
    DEEPSEEK_API_KEY="",
    OPENALEX_API_KEY="",
    CORE_API_KEY="",
)

import copy
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.auth.dependencies import get_current_user
from app.db.supabase import get_supabase
from app.main import app
from app.services import embeddings, rate_limit

ALICE = "11111111-1111-1111-1111-111111111111"
BOB = "22222222-2222-2222-2222-222222222222"
ALICE_PROJECT = "aaaaaaaa-0000-0000-0000-000000000001"
ALICE_THREAD = "aaaaaaaa-0000-0000-0000-000000000002"
NOW = "2026-01-01T00:00:00+00:00"
KEYS = {"reference": ["doi"], "reference_metrics": ["doi"],
        "project_reference": ["project_id", "doi"],
        "paper_embeddings": ["doi"], "paper_passages": ["doi", "passage_no"]}


class FakeQuery:
    """The few supabase-py calls the app makes, over in-memory rows."""

    def __init__(self, db, table):
        self.rows = db.tables.setdefault(table, [])
        self.table, self.filters, self.action = table, [], None
        self.db = db

    def _chain(self, *args, **kwargs):
        return self

    select = order = range = limit = _chain

    def eq(self, column, value):
        def matches(row):
            for part in column.split("."):
                row = row[part]
            return str(row) == str(value)
        self.filters.append(matches)
        return self

    def gte(self, column, value):
        self.filters.append(lambda row: row[column] >= value)
        return self

    def insert(self, data):
        self.action = ("insert", data)
        return self

    def upsert(self, data, ignore_duplicates=False):
        self.action = ("ignore" if ignore_duplicates else "upsert", data)
        return self

    def update(self, data):
        self.action = ("update", data)
        return self

    def delete(self):
        self.action = ("delete", None)
        return self

    def execute(self):
        action, data = self.action or ("select", None)
        if action in ("insert", "upsert", "ignore"):
            result = [
                self._write(action, row)
                for row in (data if isinstance(data, list) else [data])
            ]
        else:
            result = [r for r in self.rows if all(f(r) for f in self.filters)]
            if action == "update":
                for row in result:
                    row.update(data)
            elif action == "delete":
                self.rows[:] = [r for r in self.rows if r not in result]
        return SimpleNamespace(data=copy.deepcopy(result), count=len(result))

    def _write(self, action, new):
        keys = KEYS.get(self.table, [])
        for row in self.rows if action != "insert" else []:
            if all(row[k] == new[k] for k in keys):
                if action == "upsert":
                    row.update(new)
                return row
        row = {"id": len(self.rows) + 1, "created_at": NOW, "updated_at": NOW, **new}
        self.rows.append(row)
        return row


class FakeSupabase:
    def __init__(self):
        self.tables = {
            "projects": [{
                "project_id": ALICE_PROJECT, "user_id": ALICE, "title": "Alice's",
                "description": None, "created_at": NOW, "updated_at": NOW,
            }],
            "thread": [{
                "thread_id": ALICE_THREAD, "project_id": ALICE_PROJECT,
                "title": "T", "summary": None, "created_at": NOW,
                "updated_at": NOW, "projects": {"user_id": ALICE},
            }],
        }

    def table(self, name):
        return FakeQuery(self, name)


@pytest.fixture(autouse=True)
def no_model_download(monkeypatch):
    """Vectors that only count letters: no 133 MB download, and still comparable."""
    def embed(texts):
        found = np.array([[t.lower().count(c) for c in "abcdefghijklmnopqrstuvwxyz"]
                          for t in texts], dtype=float) + 1e-6
        return found / np.linalg.norm(found, axis=1, keepdims=True)
    monkeypatch.setattr(embeddings, "_embed", embed)
    rate_limit._used.clear()


@pytest.fixture
def db(monkeypatch):
    fake = FakeSupabase()
    app.dependency_overrides[get_supabase] = lambda: fake
    for module in ("app.projects.router", "app.chat.router",
                   "app.services.vector_store"):
        monkeypatch.setattr(f"{module}.get_admin", lambda: fake)
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def as_user(db):
    def client_for(user_id):
        app.dependency_overrides[get_current_user] = lambda: {
            "id": user_id, "email": "user@example.com"
        }
        return TestClient(app)
    return client_for
