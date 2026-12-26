from fastapi import APIRouter, Query
from .research_network_class import (
    NetworkRequest,
    NetworkResponse,
    SemanticScholarPaperResponse,
    ReferenceDetailsResponse
)
from .research_network_agent import (
    fetch_network,
    fetch_paper_by_doi,
    fetch_reference_details,
    format_network,
    format_paper_response,
    format_reference_response
)

router = APIRouter(prefix="/research-network", tags=["Semantic Scholar"])


@router.get("/by-doi", response_model=SemanticScholarPaperResponse)
def get_paper_by_doi(doi: str = Query(..., description="DOI of the paper, e.g. 10.1234/xyz")):
    """
    Fetch paper data from Semantic Scholar by DOI.
    Returns paper metadata along with citations and references.
    """
    api_result = fetch_paper_by_doi(doi)

    if not api_result["success"]:
        return SemanticScholarPaperResponse(
            success=False,
            doi=doi,
            error=api_result.get("error", "Failed to fetch paper from Semantic Scholar")
        )

    formatted_data = format_paper_response(api_result["data"])

    return SemanticScholarPaperResponse(
        success=True,
        **formatted_data
    )


@router.post("/network", response_model=NetworkResponse)
def get_network(body: NetworkRequest):
    """The citations between these papers, and the networks of papers they cite."""
    api_result = fetch_network(body.paper_ids)
    if not api_result["success"]:
        return NetworkResponse(success=False, error=api_result["error"])
    return NetworkResponse(success=True, **format_network(body.paper_ids, api_result["data"]))


@router.get("/reference-details", response_model=ReferenceDetailsResponse)
def get_reference_details(paper_id: str = Query(..., description="Semantic Scholar paper ID")):
    """
    Fetch detailed reference information from Semantic Scholar by paper ID.
    Returns metadata including citation counts and open access status.
    """
    api_result = fetch_reference_details(paper_id)

    if not api_result["success"]:
        return ReferenceDetailsResponse(
            success=False,
            error=api_result.get("error", "Failed to fetch reference from Semantic Scholar")
        )

    formatted_data = format_reference_response(api_result["data"])

    return ReferenceDetailsResponse(
        success=True,
        **formatted_data
    )
