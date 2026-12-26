from types import SimpleNamespace

from app.research_network import research_network_agent as agent
from app.research_network.research_network_agent import PAPERS_PER_NETWORK, format_network


def ref(paper_id, cited=0):
    return {"paperId": paper_id, "title": paper_id.upper(), "year": 2020, "citationCount": cited}


def test_network_joins_papers_and_keeps_the_most_cited():
    own = [ref(f"own{i}", cited=i) for i in range(PAPERS_PER_NETWORK + 3)]
    response = [
        {"references": [ref("b"), ref("a"), ref("shared"), ref("shared"), {"paperId": None}, *own]},
        {"references": [ref("shared")]},
        None,  # Semantic Scholar does not know this one
    ]
    network = format_network(["a", "b", "c"], response)
    ids = [p["paper_id"] for p in network["papers"]]

    assert ["a", "b"] in network["links"]  # between the given papers
    assert ["a", "a"] not in network["links"]
    assert network["links"].count(["a", "shared"]) == 1
    assert ["b", "shared"] in network["links"]
    assert ids[0] == "shared"
    assert len(ids) == 1 + PAPERS_PER_NETWORK
    assert "own0" not in ids and f"own{PAPERS_PER_NETWORK + 2}" in ids


def test_retries_when_rate_limited_then_remembers(monkeypatch):
    replies = [
        SimpleNamespace(status_code=404),
        SimpleNamespace(status_code=429),
        SimpleNamespace(status_code=200, json=lambda: []),
    ]
    monkeypatch.setattr(agent.requests, "post", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(agent.time, "sleep", lambda s: None)
    assert agent.fetch_network(["a"])["error"] == "Paper not found"  # failures are not kept
    assert agent.fetch_network(["a"])["success"]
    assert agent.fetch_network(["a"])["success"]  # no reply is left, so this one was kept
