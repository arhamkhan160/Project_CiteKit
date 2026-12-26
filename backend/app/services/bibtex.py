import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import requests


def _fallback_entry(ref: dict) -> str:
    """Minimal entry from our own data, for DOIs that doi.org cannot format."""
    fields = {
        "title": ref.get("title"),
        # We store "A One, B Two"; BibTeX wants "A One and B Two"
        "author": (ref.get("author") or "").replace(", ", " and "),
        "year": ref.get("year"),
        "DOI": ref["doi"],
    }
    key = re.sub(r"[^a-z0-9]+", "_", ref["doi"])
    body = ",\n".join(
        f"  {name}={{{re.sub(r'[{}]', '', str(value))}}}"
        for name, value in fields.items()
        if value
    )
    return f"@article{{{key},\n{body}\n}}"


def _fetch_entry(ref: dict) -> str:
    try:
        resp = requests.get(
            f"https://doi.org/{quote(ref['doi'], safe='/')}",
            headers={"Accept": "application/x-bibtex"},
            timeout=15,
        )
        is_bibtex = resp.headers.get("Content-Type", "").startswith(
            "application/x-bibtex"
        )
        if resp.ok and is_bibtex:
            # doi.org leaves "&amp;" in journal names; BibTeX needs "\\&"
            entry = resp.content.decode("utf-8", "replace").strip()
            return entry.replace("&amp;", r"\&")
    except requests.RequestException:
        pass
    return _fallback_entry(ref)


def _unique_keys(entries: list[str]) -> list[str]:
    """Two papers by one author in one year share a key; suffix the repeats."""
    used: set[str] = set()
    result = []
    for entry in entries:
        match = re.match(r"@\w+\{([^,\s]+),", entry)
        if match:
            key, n = match[1], 2
            while key in used:
                key = f"{match[1]}_{n}"
                n += 1
            used.add(key)
            entry = entry[: match.start(1)] + key + entry[match.end(1):]
        result.append(entry)
    return result


def to_bibtex(references: list[dict]) -> str:
    # ponytail: fetched on every export; store the entries if that gets slow
    with ThreadPoolExecutor(max_workers=8) as executor:
        entries = list(executor.map(_fetch_entry, references))
    return "\n\n".join(_unique_keys(entries)) + "\n"
