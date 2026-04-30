from __future__ import annotations

import re

from backend.rag.schema.query import ParsedQuery
from backend.rag.retrieve.intent_classifier import (
    classify_question_type,
    detect_query_flags,
)


MATERIAL_KEYWORDS = {
    "graphene",
    "mos2",
    "ws2",
    "wse2",
    "mose2",
    "hbn",
    "bn",
    "tmd",
}

METHOD_KEYWORDS = {
    "cvd",
    "apcvd",
    "lpcvd",
    "pecvd",
    "growth",
    "synthesis",
    "deposition",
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
    "thickness",
    "domain size",
    "mobility",
}

OUTCOME_KEYWORDS = {
    "monolayer",
    "bilayer",
    "multilayer",
    "uniform",
    "continuous",
    "large area",
    "single crystal",
    "domain size",
    "high mobility",
}


def normalize_query(query: str) -> str:
    text = query.strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


def extract_keyword_matches(text: str, keyword_set: set[str]) -> list[str]:
    matches = [keyword for keyword in keyword_set if keyword in text]
    return sorted(set(matches))


def parse_query(query: str) -> ParsedQuery:
    normalized = normalize_query(query)
    question_type = classify_question_type(normalized)
    flags = detect_query_flags(normalized)

    materials = extract_keyword_matches(normalized, MATERIAL_KEYWORDS)
    methods = extract_keyword_matches(normalized, METHOD_KEYWORDS)
    parameters = extract_keyword_matches(normalized, PARAMETER_KEYWORDS)
    outcomes = extract_keyword_matches(normalized, OUTCOME_KEYWORDS)

    return ParsedQuery(
        raw_query=query,
        normalized_query=normalized,
        question_type=question_type,
        materials=materials,
        methods=methods,
        parameters=parameters,
        outcomes=outcomes,
        figure_requested=flags["figure_requested"],
        comparison_requested=flags["comparison_requested"],
        mechanism_requested=flags["mechanism_requested"],
        page_location_requested=flags["page_location_requested"],
    )
