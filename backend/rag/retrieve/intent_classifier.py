from __future__ import annotations


FACT_KEYWORDS = {
    "what",
    "which",
    "used",
    "common",
    "commonly",
    "typical",
    "report",
    "reported",
}

PARAMETER_KEYWORDS = {
    "temperature",
    "pressure",
    "time",
    "duration",
    "flow",
    "gas",
    "substrate",
    "precursor",
    "catalyst",
    "rate",
    "thickness",
    "size",
    "domain size",
    "mobility",
}

COMPARISON_KEYWORDS = {
    "compare",
    "comparison",
    "versus",
    "vs",
    "better",
    "more common",
    "less common",
    "difference",
    "different",
}

MECHANISM_KEYWORDS = {
    "why",
    "mechanism",
    "reason",
    "explain",
    "how does",
    "how do",
}

LOCATION_KEYWORDS = {
    "which page",
    "what page",
    "page mentions",
    "page discusses",
    "where in the paper",
    "which section",
    "what section",
    "where is",
    "where does",
    "mentioned",
    "stated",
    "reported in",
    "discussed in",
    "which figure",
    "what figure",
    "which fig",
    "what fig",
    "shown in figure",
    "shown in fig",
    "discussed in figure",
    "discussed in fig",
    "figure discusses",
    "fig discusses",
}

FIGURE_KEYWORDS = {
    "figure",
    "fig.",
    "fig ",
    "table",
    "scheme",
    "image",
    "diagram",
    "plot",
}


def _contains_any(text: str, keywords: set[str]) -> bool:
    return any(keyword in text for keyword in keywords)


def classify_question_type(query: str) -> str:
    text = query.strip().lower()

    # figure / page / section / where questions should be routed first
    if _contains_any(text, LOCATION_KEYWORDS):
        return "evidence_locator"

    if _contains_any(text, COMPARISON_KEYWORDS):
        return "comparison"

    if _contains_any(text, MECHANISM_KEYWORDS):
        return "mechanism"

    if _contains_any(text, PARAMETER_KEYWORDS):
        return "parameter"

    return "fact"


def detect_query_flags(query: str) -> dict:
    text = query.strip().lower()

    figure_requested = _contains_any(text, FIGURE_KEYWORDS)
    page_location_requested = _contains_any(text, LOCATION_KEYWORDS)

    return {
        "figure_requested": figure_requested,
        "comparison_requested": _contains_any(text, COMPARISON_KEYWORDS),
        "mechanism_requested": _contains_any(text, MECHANISM_KEYWORDS),
        "page_location_requested": page_location_requested,
    }