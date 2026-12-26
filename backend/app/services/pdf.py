"""Find, download and split the PDF of an open-access paper."""
import ipaddress
import logging
import re
import socket
import threading
import time
from urllib.parse import quote, urljoin, urlsplit

import pypdfium2
import requests

from app.config import get_settings

logger = logging.getLogger(__name__)

MAX_BYTES = 25_000_000
MAX_PAGES = 80
DOWNLOAD_SECONDS = 20
READ_SECONDS = 30
PASSAGE_WORDS = 220
OVERLAP_WORDS = 40
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; CiteKit)", "Accept": "application/pdf,*/*"}

_pdfium = threading.Lock()  # PDFium allows one thread at a time


class PdfUnavailable(Exception):
    """No readable open-access PDF."""


# -------- Download -------- #

def _check_public(url: str) -> None:
    """
    Links come from other services, so never let one reach this server's network.
    ponytail: the name is looked up again when connecting, so DNS that changes in
    between gets through; send downloads through a proxy if that matters.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise PdfUnavailable("Not a web address")
    if parts.port not in (None, 80, 443):
        raise PdfUnavailable("Unusual port")
    try:
        found = socket.getaddrinfo(parts.hostname, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise PdfUnavailable("Unknown host")
    if not all(ipaddress.ip_address(item[4][0]).is_global for item in found):
        raise PdfUnavailable("Not a public address")


def download_pdf(url: str) -> bytes:
    deadline = time.monotonic() + DOWNLOAD_SECONDS
    for _ in range(6):  # the first address and up to 5 redirects
        _check_public(url)
        with requests.get(
            url, headers=HEADERS, timeout=10, stream=True, allow_redirects=False
        ) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers["location"])
                continue
            response.raise_for_status()
            data = bytearray()
            for block in response.iter_content(65536):
                data += block
                if b"%PDF-" not in data[:1024]:
                    raise PdfUnavailable("Not a PDF")
                if len(data) > MAX_BYTES or time.monotonic() > deadline:
                    raise PdfUnavailable("Too large or too slow")
            return bytes(data)
    raise PdfUnavailable("Too many redirects")


def pdf_links(doi: str, saved_link: str | None) -> list[str]:
    """Places that may have the PDF, most reliable first."""
    links = []
    if match := re.fullmatch(r"10\.48550/arxiv\.(.+)", doi, re.IGNORECASE):
        links.append(f"https://arxiv.org/pdf/{match[1]}")
    params = {"select": "best_oa_location,locations"}
    if key := get_settings().openalex_api_key:
        params["api_key"] = key
    try:
        response = requests.get(
            f"https://api.openalex.org/works/doi:{quote(doi, safe='/')}",
            params=params, timeout=10,
        )
        response.raise_for_status()
        work = response.json()
        for place in [work.get("best_oa_location"), *(work.get("locations") or [])]:
            if not place or not place.get("is_oa"):
                continue
            if place.get("pdf_url"):
                links.append(place["pdf_url"])
            # PubMed Central turns programs away; Europe PMC has the same papers
            page = f"{place.get('landing_page_url')} {place.get('pdf_url')}"
            if match := re.search(r"/pmc/articles/(?:PMC)?(\d+)", page):
                links.append(f"https://europepmc.org/articles/PMC{match[1]}?pdf=render")
    except (requests.RequestException, ValueError) as e:
        # Not the exception text: its URL contains the API key
        logger.warning("OpenAlex PDF lookup failed: %s", type(e).__name__)
    if saved_link:
        links.append(saved_link)
    return list(dict.fromkeys(links))[:5]


# -------- Text -------- #

def read_passages(data: bytes) -> list[dict]:
    """Overlapping passages with the page each one starts on."""
    started = time.monotonic()
    words: list[tuple[str, int]] = []
    try:
        with _pdfium, pypdfium2.PdfDocument(data) as document:
            for number in range(min(len(document), MAX_PAGES)):
                if time.monotonic() - started > READ_SECONDS:
                    break
                text = document[number].get_textpage().get_text_range()
                # PDFium marks a word split at a line end with U+FFFE or U+0002
                text = re.sub(r"[\ufffe\x02]\s*|(?<=\w)-\r?\n(?=\w)", "", text)
                # NUL cannot be stored in Postgres
                words += [(w, number + 1) for w in text.replace("\x00", "").split()]
    except pypdfium2.PdfiumError as e:
        raise PdfUnavailable(f"Unreadable PDF: {type(e).__name__}")
    if len(words) < 200:
        raise PdfUnavailable("No text in the PDF, probably a scan")
    step = PASSAGE_WORDS - OVERLAP_WORDS
    return [
        {
            "page": words[start][1],
            "content": " ".join(w for w, _ in words[start:start + PASSAGE_WORDS])
            .encode("utf-8", "ignore").decode(),
        }
        for start in range(0, max(len(words) - OVERLAP_WORDS, 1), step)
    ]


def fetch_passages(doi: str, saved_link: str | None) -> list[dict]:
    """Passages from the first link that works."""
    for link in pdf_links(doi, saved_link):
        try:
            return read_passages(download_pdf(link))
        except (PdfUnavailable, requests.RequestException) as e:
            logger.info("PDF link on %s failed: %s", urlsplit(link).hostname,
                        e if isinstance(e, PdfUnavailable) else type(e).__name__)
    raise PdfUnavailable("No open-access PDF could be read")
