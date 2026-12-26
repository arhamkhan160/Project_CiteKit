"""Questions about full papers, and project reviews."""

from types import SimpleNamespace

import pytest

from app.agent import reader_agent as reader
from app.agent import reviewer_agent as reviewer
from app.services import pdf
from app.services.llm import LLMUnavailable
from app.services.rate_limit import AI_REQUESTS_PER_HOUR
from conftest import ALICE, ALICE_PROJECT, BOB

DOI = "10.1/a"
TEXT = "We trained the network on twelve thousand scans from three hospitals."


@pytest.fixture
def paper(db, monkeypatch):
    db.tables["reference"] = [{"doi": DOI, "title": "T", "abstract": "Short abstract.",
                               "download_url": None}]
    downloads = []

    def fetch(doi, link):
        downloads.append(doi)
        return [{"page": 4, "content": TEXT}]
    monkeypatch.setattr(reader, "fetch_passages", fetch)
    reader._read.cache_clear()
    # Store at once, so that tests do not depend on timing
    monkeypatch.setattr(reader, "_storing", SimpleNamespace(submit=lambda f, *a: f(*a)))
    monkeypatch.setattr(reader.vector_store, "similar_passages", lambda q, doi, n: [
        r for r in db.tables["paper_passages"] if r["doi"] == doi][:n])
    return downloads


def answers(monkeypatch, quotes, found=True):
    prompts = []

    def ask(system, user, schema, budget):
        prompts.append(user)
        return reader.ReaderAnswer(found=found, answer="A.", quotes=[
            {"passage": 1, "quote": q} for q in quotes])
    monkeypatch.setattr(reader, "ask", ask)
    return prompts


def test_answer_keeps_only_quotes_that_are_in_the_paper(as_user, paper, monkeypatch):
    prompts = answers(monkeypatch, [
        "twelve  thousand scans, from three HOSPITALS", "trained on a million scans", "We"])
    client = as_user(ALICE)
    body = {"doi": f"https://doi.org/{DOI}", "question": "How many?", "history": ["Data?"]}
    result = client.post("/papers/ask", json=body).json()
    assert result == {
        "answer": "A.", "found": True, "verified": True, "source": "full_text",
        "quotes": [{"quote": "twelve  thousand scans, from three HOSPITALS", "page": 4}]}
    assert "Data?" in prompts[0] and "page 4" in prompts[0]
    client.post("/papers/ask", json=body)
    assert paper == [DOI]  # the PDF is read once


def test_questions_work_without_the_passage_table(as_user, paper, monkeypatch):
    def missing(*args):
        raise RuntimeError("Could not find the table")
    monkeypatch.setattr(reader.vector_store, "has_passages", missing)
    answers(monkeypatch, ["twelve thousand scans from three hospitals"])
    for _ in range(2):
        response = as_user(ALICE).post("/papers/ask", json={"doi": DOI, "question": "q"})
        assert response.status_code == 200 and response.json()["source"] == "full_text"
    assert paper == [DOI]


def test_passages_are_found_by_rare_shared_words():
    texts = ["The study was about sleep.", "The participants were 40 adults.", "The end of the study."]
    passages = [{"page": i, "content": t} for i, t in enumerate(texts)]
    found = reader.best_by_words("How many participant were in the study?", passages, 2)
    assert found[0]["page"] == 1 and len(found) == 2
    assert len(reader.best_by_words("???", passages, 2)) == 2


def test_answer_without_a_real_quote_is_marked(as_user, paper, monkeypatch):
    answers(monkeypatch, ["this sentence was made up by the model"])
    result = as_user(ALICE).post("/papers/ask", json={"doi": DOI, "question": "q"}).json()
    assert result["verified"] is False and result["quotes"] == []


def test_paper_without_pdf_uses_the_abstract(as_user, db, paper, monkeypatch):
    def none(*args):
        raise pdf.PdfUnavailable
    monkeypatch.setattr(reader, "fetch_passages", none)
    prompts = answers(monkeypatch, [], found=False)
    ask = lambda: as_user(ALICE).post("/papers/ask", json={"doi": DOI, "question": "q"}).json()
    assert ask()["source"] == "abstract" and "Short abstract." in prompts[0]
    db.tables["reference"][0]["abstract"] = None
    assert ask()["found"] is False and len(prompts) == 1  # nothing to read, no model call


def test_ask_errors_and_limit(as_user, paper, monkeypatch):
    def busy(*args, **kwargs):
        raise LLMUnavailable
    monkeypatch.setattr(reader, "ask", busy)
    client = as_user(ALICE)
    post = lambda doi: client.post("/papers/ask", json={"doi": doi, "question": "q"}).status_code
    assert post("10.1/unknown") == 404
    assert post(DOI) == 503
    for _ in range(AI_REQUESTS_PER_HOUR - 2):
        post("10.1/unknown")
    assert post(DOI) == 429
    assert as_user(BOB).post(
        "/papers/ask", json={"doi": DOI, "question": "q"}).status_code == 503


# -------- PDF download -------- #

@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.0.0.5", "169.254.169.254", "192.168.1.1", "::1", "fd00::1"])
def test_pdf_links_cannot_reach_private_addresses(monkeypatch, address):
    monkeypatch.setattr(pdf.socket, "getaddrinfo",
                        lambda *a, **k: [(0, 0, 0, "", ("8.8.8.8", 0)), (0, 0, 0, "", (address, 0))])
    monkeypatch.setattr(pdf.requests, "get", lambda *a, **k: pytest.fail("requested"))
    with pytest.raises(pdf.PdfUnavailable):
        pdf.download_pdf("https://papers.example/a.pdf")


def test_redirect_to_a_private_address_is_refused(monkeypatch):
    class Redirect:
        is_redirect, headers = True, {"location": "http://localhost/admin"}
        __enter__ = lambda self: self
        __exit__ = lambda self, *a: None
    asked = []
    monkeypatch.setattr(pdf.requests, "get", lambda url, **k: asked.append(url) or Redirect())
    monkeypatch.setattr(pdf.socket, "getaddrinfo", lambda host, *a, **k: [
        (0, 0, 0, "", ("127.0.0.1" if host == "localhost" else "8.8.8.8", 0))])
    with pytest.raises(pdf.PdfUnavailable):
        pdf.download_pdf("https://papers.example/a.pdf")
    assert asked == ["https://papers.example/a.pdf"]


def test_bad_pdf_is_reported():
    with pytest.raises(pdf.PdfUnavailable):
        pdf.read_passages(b"%PDF-1.7 broken")


# -------- Project review -------- #

def test_review_drops_statements_without_support(as_user, db, monkeypatch):
    db.tables["project_reference"] = [
        {"project_id": ALICE_PROJECT, "add_time": "2026-01-01T00:00:00Z",
         "reference": {"doi": f"10.1/{n}", "title": n, "author": None,
                       "abstract": n and f"About {n}.", "year": 2020}} for n in ("a", "b")]
    draft = [("x", [1, 2]), ("invented source", [9]), ("too strong", [1])]

    def ask(system, user, schema, budget):
        if schema is reviewer.Draft:
            return reviewer.Draft(statements=[
                {"section": "Methods", "text": t, "papers": p} for t, p in draft])
        assert "invented source" not in user
        return reviewer.Checks(checks=[{"statement": 1, "supported": True},
                                       {"statement": 2, "supported": False}])
    monkeypatch.setattr(reviewer, "ask", ask)
    url = f"/projects/{ALICE_PROJECT}/review"
    result = as_user(ALICE).post(url).json()
    assert [s["text"] for s in result["statements"]] == ["x"] and result["checked"]

    def checker_down(system, user, schema, budget):
        if schema is reviewer.Checks:
            raise LLMUnavailable
        return ask(system, user, schema, budget)
    monkeypatch.setattr(reviewer, "ask", checker_down)
    result = as_user(ALICE).post(url).json()
    assert len(result["statements"]) == 2 and result["checked"] is False

    assert as_user(BOB).post(url).status_code == 404
    db.tables["project_reference"].pop()
    assert as_user(ALICE).post(url).status_code == 400
