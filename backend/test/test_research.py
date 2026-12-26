"""Search pipeline, saved results, and saved papers."""
import json
from types import SimpleNamespace

import pytest
import requests
from pydantic import BaseModel

from app.agent import Librarian_agent as librarian
from app.agent import Secretary_agent as secretary
from app.agent import critic_agent as critic
from app.agent.critic_class import CriticResponse, PaperGrade
from app.services import bibtex, llm
from app.services.doi import normalize_doi
from app.services.llm import LLMUnavailable
from conftest import ALICE, ALICE_PROJECT, ALICE_THREAD

DOI = "10.1000/abc/def"  # DOIs may contain several slashes


def paper(doi, cited=0, **fields):
    return {"doi": doi, "title": doi, "abstract": "a", "author": "A One",
            "year": 2020, "cited_by_count": cited, **fields}


@pytest.fixture
def critic_says(monkeypatch):
    def setup(answer):
        def ask(*args, **kwargs):
            if isinstance(answer, Exception):
                raise answer
            return CriticResponse(papers=[
                PaperGrade(paper=n, grade=g, reason="r") for n, g in answer
            ])
        monkeypatch.setattr(critic, "ask", ask)
    return setup


def rank(papers):
    return critic.critique_results({"topic": "q", "results": papers})["results"]


def test_critic_sorts_by_grade_then_search_order_and_hides_unrelated_papers(critic_says):
    # Paper 5 is skipped by the model; 9 does not exist; grade 7 is off the scale
    critic_says([(1, 0), (2, 2), (3, 3), (4, 2), (9, 3), (6, 7)])
    ranked = rank([paper(d) for d in "abcdef"])
    assert [(p["doi"], p["score"]) for p in ranked] == [("c", 100), ("b", 67), ("d", 67)]


def test_critic_can_reject_everything(critic_says):
    critic_says([(1, 0), (2, 0)])
    assert rank([paper("a"), paper("b")]) == []


@pytest.mark.parametrize("answer", [LLMUnavailable("secret"), []])
def test_critic_failure_keeps_search_order_and_hides_error(critic_says, answer):
    critic_says(answer)
    ranked = rank([paper(str(n)) for n in range(7)])
    assert [p["doi"] for p in ranked] == ["0", "1", "2", "3", "4"]
    assert ranked[0]["score"] is None
    assert "secret" not in ranked[0]["critic_reasoning"]


def test_no_results_never_calls_the_critic():
    assert rank([]) == []


def test_merge_joins_versions_of_a_paper_and_rewards_agreement_and_citations():
    preprint = paper("10.48550/x", title="Deep Nets", abstract=None, cited=50)
    published = paper("10.1/x", title="Deep nets.", author="B One, C Two", cited=5)
    other = paper("10.1/other", title="Deep nets", author="D Else")
    merged = librarian.merge_searches([[preprint, other], [published]])
    assert [p["doi"] for p in merged] == ["10.1/x", "10.1/other"]

    merged = librarian.merge_searches([[paper("low", 1), paper("high", 900)]] * 2)
    assert {p["doi"] for p in merged} == {"low", "high"}


def test_search_uses_the_topic_and_survives_one_failure(monkeypatch):
    calls = []

    def search(query, years, semantic):
        if semantic:
            raise requests.ConnectionError
        calls.append((query, years))
        if query in ("down", "also down"):
            raise requests.ConnectionError
        return {"topic": [paper("a"), paper("b")], "two": [paper("b")]}[query]
    monkeypatch.setattr(librarian, "search_openalex", search)
    monkeypatch.setattr(librarian, "_search_saved", lambda *a: [])
    state = {"topic": "topic", "years": "2024-", "expanded_queries": ["down", "two"]}
    found = librarian.search_and_rank(state)["results"]
    assert [p["doi"] for p in found] == ["b", "a"]
    assert sorted(calls) == [("down", "2024-"), ("topic", "2024-"), ("two", "2024-")]

    with pytest.raises(librarian.SearchUnavailable):
        librarian.search_and_rank({**state, "topic": "down", "expanded_queries": ["also down"]})


def test_search_adds_similar_saved_papers_and_survives_without_them(monkeypatch):
    asked = []

    def similar(query, count, year_from, year_to):
        asked.append((year_from, year_to))
        return [paper("near", similarity=0.9), paper("far", similarity=0.5)]
    monkeypatch.setattr(librarian, "search_openalex", lambda *a: [])
    monkeypatch.setattr(librarian.vector_store, "similar_papers", similar)
    state = {"topic": "t", "expanded_queries": []}
    for years, bounds in [("2020-2024", (2020, 2024)), ("-2015", (None, 2015)),
                          ("2020-", (2020, None)), (None, (None, None))]:
        found = librarian.search_and_rank({**state, "years": years})["results"]
        assert [p["doi"] for p in found] == ["near"]
        assert asked.pop() == bounds

    def broken(*args):
        raise RuntimeError
    monkeypatch.setattr(librarian.vector_store, "similar_papers", broken)
    assert librarian.search_and_rank({**state, "years": None})["results"] == []


def test_semantic_searches_are_spaced_and_use_allowed_filters(monkeypatch):
    sent, slept = [], []
    monkeypatch.setattr(librarian.time, "sleep", slept.append)
    response = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"results": []})
    monkeypatch.setattr(librarian.requests, "get",
                        lambda url, params, timeout: sent.append(params) or response)
    for _ in range(2):
        librarian.search_openalex("why?", "2020-", semantic=True)
    assert sent[0]["search.semantic"] == "why?" and "search" not in sent[0]
    assert sent[0]["filter"] == "is_retracted:false,publication_year:2020-"
    assert slept[1] > 1


@pytest.mark.parametrize("years, expected", [
    ((None, None), None), ((2024, None), "2024-"), ((None, 2015), "-2015"),
    ((2020, 2022), "2020-2022"), ((2022, 2020), "2020-2022"),
])
def test_year_range(years, expected):
    assert librarian._year_range(*years) == expected


def test_failed_expansion_searches_the_original_query(monkeypatch):
    def fail(*args):
        raise LLMUnavailable
    seen = {}
    monkeypatch.setattr(librarian, "expand_query", fail)
    monkeypatch.setattr(librarian, "agent", SimpleNamespace(
        invoke=lambda state: seen.update(state) or state))
    librarian.find_papers("my query", [])
    assert (seen["topic"], seen["expanded_queries"], seen["years"]) == ("my query", [], None)


def test_old_metrics_are_refreshed_and_kept_if_that_fails(monkeypatch):
    fetched = []
    monkeypatch.setattr(librarian, "fetch_core_data", lambda s: fetched.append(s["doi"]))
    monkeypatch.setattr(librarian, "fetch_dimensions_metrics",
                        lambda s: s.update(dimensions_metrics={"times_cited": 9}))
    old = {"fresh": False, "download_url": "u", "dimensions_metrics": {"times_cited": 1}}
    assert librarian._details("a", {**old, "fresh": True})["dimensions_metrics"] == {"times_cited": 1}
    assert fetched == []
    assert librarian._details("b", old) == {
        "download_url": "u", "dimensions_metrics": {"times_cited": 9}}
    assert librarian._details("c", None)["download_url"] is None


# -------- Language model fallback -------- #

class Answer(BaseModel):
    ok: bool


def reply(status=200, content='{"ok": true}', retry_after="1"):
    response = requests.Response()
    response.status_code = status
    response.headers["retry-after"] = retry_after
    response._content = json.dumps(
        {"choices": [{"message": {"content": content}}]}).encode()
    return response


@pytest.fixture
def llm_replies(monkeypatch):
    """Each model gives its listed replies in turn; returns the models called."""
    def setup(**replies):
        called = []

        def post(url, headers, json, timeout):
            called.append(json["model"])
            answer = replies[json["model"]].pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setattr(llm.requests, "post", post)
        monkeypatch.setattr(llm.time, "sleep", lambda s: called.append(f"wait {s}"))
        monkeypatch.setattr(llm, "get_settings", lambda: SimpleNamespace(
            deepseek_api_key="k", deepseek_model="ds", groq_api_key="k",
            groq_model="big", groq_fallback_model="small"))
        return called
    return setup


@pytest.mark.parametrize("bad", [
    reply(429), reply(500), reply(content="   "), reply(content='{"no": 1}'),
    requests.Timeout(),
])
def test_next_model_is_used_when_one_fails(llm_replies, bad):
    called = llm_replies(ds=[bad], big=[reply()])
    assert llm.ask("s", "u", Answer, budget=10).ok
    assert called == ["ds", "big"]


def test_waits_only_when_every_model_is_limited_and_time_allows(llm_replies):
    called = llm_replies(ds=[reply(500)], big=[reply(429, retry_after="4"), reply(429)],
                         small=[reply(429, retry_after="2"), reply()])
    assert llm.ask("s", "u", Answer, budget=10).ok
    assert called == ["ds", "big", "small", "wait 2.0", "big", "small"]

    called = llm_replies(ds=[reply(500)], big=[reply(429, retry_after="60")],
                         small=[reply(429, retry_after="60")])
    with pytest.raises(LLMUnavailable):
        llm.ask("s", "u", Answer, budget=10)
    assert called == ["ds", "big", "small"]


# -------- Saved results -------- #

def found_paper(doi, rank_score):
    return {**paper(doi), "score": 80, "rank_score": rank_score,
            "critic_reasoning": "r", "download_url": "https://core/x",
            "dimensions_metrics": {"times_cited": 3}}


def test_chat_saves_results(as_user, db, monkeypatch):
    contexts = []

    def find(query, previous):
        contexts.append(previous)
        return {"search_terms": "t",
                "results": [found_paper("10.1/a", 9), found_paper("10.1/b", 5)]}
    monkeypatch.setattr("app.chat.router.find_papers", find)
    db.tables["chat"] = []
    client = as_user(ALICE)
    resp = client.post("/chat/", json={"thread_id": ALICE_THREAD, "query": "q"})
    assert resp.status_code == 200, resp.text
    assert [(r["id"], r["doi"]) for r in resp.json()["results"]] == [
        (1, "10.1/a"), (2, "10.1/b")]
    assert db.tables["reference"][0]["download_url"] == "https://core/x"
    assert db.tables["reference_metrics"][0]["times_cited"] == 3
    assert db.tables["thread"][0]["updated_at"] > "2026-01-01T00:00:00+00:00"
    db.tables["chat"].clear()  # the fake database cannot run the hourly-limit join
    db.tables["chat"].append({
        "thread_id": ALICE_THREAD, "query": "q", "created_at": "2026-01-01",
        "thread": {"projects": {"user_id": ALICE}}})
    client.post("/chat/", json={"thread_id": ALICE_THREAD, "query": "newer ones"})
    assert contexts == [[], ["q"]]


def test_chat_with_no_papers(as_user, db, monkeypatch):
    monkeypatch.setattr("app.chat.router.find_papers",
                        lambda *a: {"search_terms": "t", "results": []})
    resp = as_user(ALICE).post("/chat/", json={"thread_id": ALICE_THREAD, "query": "q"})
    assert resp.status_code == 200 and resp.json()["results"] == []


def test_search_outage_and_limits(as_user, db, monkeypatch):
    def down(*args):
        raise librarian.SearchUnavailable
    monkeypatch.setattr("app.chat.router.find_papers", down)
    client, body = as_user(ALICE), {"thread_id": ALICE_THREAD, "query": "q"}
    assert client.post("/chat/", json=body).status_code == 502
    assert client.post("/chat/", json={**body, "query": "q" * 1001}).status_code == 422
    db.tables["chat"] = [
        {"created_at": "2999", "thread": {"projects": {"user_id": ALICE}}}] * 30
    assert client.post("/chat/", json=body).status_code == 429


def test_history_is_sorted_and_flattened(as_user, db):
    def row(id, rank_score):
        return {"id": id, "doi": f"10.1/{id}", "score": 1, "rank_score": rank_score,
                "critic_reasoning": "r", "reference": {
                    "title": "T", "author": None, "abstract": None, "year": 2020,
                    "download_url": "u", "reference_metrics": {"times_cited": 3}}}
    db.tables["chat"] = [{
        "id": 1, "thread_id": ALICE_THREAD, "query": "q", "search_terms": None,
        "created_at": "2026-01-01T00:00:00Z",
        "chat_results": [row(1, None), row(2, 5), row(3, 9)]}]
    results = as_user(ALICE).get(f"/chat/{ALICE_THREAD}").json()[0]["results"]
    assert [r["id"] for r in results] == [3, 2, 1]
    assert results[0]["dimensions_metrics"] == {"times_cited": 3}
    assert results[0]["download_url"] == "u"


def test_save_and_remove_paper(as_user, db):
    client, url = as_user(ALICE), f"/projects/{ALICE_PROJECT}/references"
    first = {"doi": f"https://doi.org/{DOI.upper()}", "title": "Real title"}
    for title in ("Real title", "Tampered"):  # saving twice is fine
        resp = client.post(url, json={**first, "title": title})
        assert resp.status_code == 200 and resp.json()["doi"] == DOI
    assert [r["title"] for r in db.tables["reference"]] == ["Real title"]
    assert len(db.tables["project_reference"]) == 1

    assert client.delete(f"{url}/{DOI}").status_code == 200
    assert db.tables["project_reference"] == []
    assert client.post(url, json={"doi": "nonsense", "title": "T"}).status_code == 422


@pytest.mark.parametrize("raw", [
    "10.1/AbC", " https://doi.org/10.1/abc", "http://dx.doi.org/10.1/abc",
    "doi:10.1/abc", "DOI: 10.1/abc", "doi.org/10.1/abc"])
def test_normalize_doi(raw):
    assert normalize_doi(raw) == "10.1/abc"


def test_bibtex_keys_are_unique_and_fallback_is_valid():
    entries = ["@article{Lee_2020, title={A}}", "@article{Lee_2020, title={B}}"]
    assert bibtex._unique_keys(entries)[1].startswith("@article{Lee_2020_2,")
    entry = bibtex._fallback_entry(
        {"doi": "10.1/a", "title": "T}", "author": "A One, B Two", "year": None})
    assert entry == ("@article{10_1_a,\n  title={T},\n"
                     "  author={A One and B Two},\n  DOI={10.1/a}\n}")


@pytest.mark.parametrize("body,success", [
    ({"successful": {"0": {"key": "K"}}, "failed": {}}, True),
    ({"successful": {}, "failed": {"0": {"code": 400, "message": "bad"}}}, False)])
def test_zotero_reads_the_result_of_the_item(monkeypatch, body, success):
    monkeypatch.setattr(secretary.requests, "post", lambda *a, **k: SimpleNamespace(
        ok=True, status_code=200, json=lambda: body))
    result = secretary.push_to_zotero({
        "title": "T", "doi": "10.1/a", "zotero_api_token": "t", "user_zotero_id": "1"})
    assert result["success"] is success
