import re


def normalize_doi(doi: str | None) -> str:
    """Bare lowercase DOI: 'https://doi.org/10.1/ABC' -> '10.1/abc'."""
    return re.sub(
        r"^(https?://)?(dx\.)?doi\.org/|^doi:\s*", "", (doi or "").strip().lower()
    )
