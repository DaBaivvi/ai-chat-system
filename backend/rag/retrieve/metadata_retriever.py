from __future__ import annotations

import re
from typing import Any

from backend.rag.retrieve.dense_retriever import load_chunks
from backend.rag.retrieve.query_parser import parse_query


EXCLUDED_SOURCE_TYPES = {"reference"}

SECTION_METHOD_KEYWORDS = {
    "method",
    "methods",
    "experimental",
    "experiment",
    "materials and methods",
}

SECTION_RESULT_KEYWORDS = {
    "result",
    "results",
    "discussion",
    "analysis",
}

CVD_METHOD_TERMS = {
    "cvd",
    "apcvd",
    "lpcvd",
    "pecvd",
    "chemical vapor deposition",
    "growth",
    "grown",
    "synthesis",
    "synthesized",
    "deposition",
}

RECIPE_PARAMETER_TERMS = {
    "temperature",
    "pressure",
    "substrate",
    "precursor",
    "catalyst",
    "flow rate",
    "sccm",
    "torr",
    "atm",
    "minute",
    "minutes",
    "hour",
    "hours",
}

NUMERIC_RECIPE_PATTERNS = [
    r"\b\d+\s*°c\b",
    r"\b\d+\s*(torr|atm|pa)\b",
    r"\b\d+\s*(min|mins|minute|minutes|h|hr|hrs|hour|hours)\b",
    r"\b\d+\s*sccm\b",
]


def _normalize_text(value: str | None) -> str:
    return (value or "").strip().lower()


def _section_type(section: str | None) -> str:
    text = _normalize_text(section)

    if any(keyword in text for keyword in SECTION_METHOD_KEYWORDS):
        return "methods"
    if any(keyword in text for keyword in SECTION_RESULT_KEYWORDS):
        return "results"
    if "abstract" in text:
        return "abstract"
    if "introduction" in text or "intro" in text:
        return "introduction"
    if "conclusion" in text:
        return "conclusion"
    return "other"


def _contains_any_term(text: str, terms: set[str]) -> bool:
    text_low = _normalize_text(text)
    return any(term in text_low for term in terms)


def _count_recipe_patterns(text: str) -> int:
    text_low = _normalize_text(text)
    count = 0
    for pattern in NUMERIC_RECIPE_PATTERNS:
        if re.search(pattern, text_low):
            count += 1
    return count


def _metadata_match_score(
    chunk: dict[str, Any],
    parsed_query,
) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []

    source_type = chunk.get("source_type") or "paragraph"
    if source_type in EXCLUDED_SOURCE_TYPES:
        return -999.0, ["excluded_source_type"]

    material_tags = set(chunk.get("material_tags") or [])
    parameter_tags = set(chunk.get("parameter_tags") or [])
    result_tags = set(chunk.get("result_tags") or [])

    query_materials = set(parsed_query.materials)
    query_parameters = set(parsed_query.parameters)
    query_outcomes = set(parsed_query.outcomes)

    material_overlap = material_tags & query_materials
    parameter_overlap = parameter_tags & query_parameters
    result_overlap = result_tags & query_outcomes

    if material_overlap:
        bonus = 3.0 * len(material_overlap)
        score += bonus
        reasons.append(f"material_overlap:+{bonus:.1f}")

    if parameter_overlap:
        bonus = 2.5 * len(parameter_overlap)
        score += bonus
        reasons.append(f"parameter_overlap:+{bonus:.1f}")

    if result_overlap:
        bonus = 2.5 * len(result_overlap)
        score += bonus
        reasons.append(f"result_overlap:+{bonus:.1f}")

    section = chunk.get("section")
    section_type = _section_type(section)

    text = chunk.get("text") or ""
    text_low = _normalize_text(text)

    query_mentions_cvd = (
        "cvd" in parsed_query.methods
        or any(
            term in parsed_query.normalized_query
            for term in ["cvd", "apcvd", "lpcvd", "pecvd"]
        )
    )

    chunk_has_cvd_signal = _contains_any_term(text_low, CVD_METHOD_TERMS)
    recipe_pattern_count = _count_recipe_patterns(text_low)

    if query_mentions_cvd:
        if chunk_has_cvd_signal:
            score += 2.0
            reasons.append("query_cvd_chunk_cvd_signal:+2.0")
        else:
            score -= 1.5
            reasons.append("query_cvd_no_chunk_cvd_signal:-1.5")

    if recipe_pattern_count >= 2:
        score += 1.5
        reasons.append(f"recipe_patterns:{recipe_pattern_count}:+1.5")
    elif recipe_pattern_count == 1:
        score += 0.7
        reasons.append("recipe_patterns:1:+0.7")

    if _contains_any_term(text_low, RECIPE_PARAMETER_TERMS):
        score += 0.8
        reasons.append("recipe_parameter_terms:+0.8")

    if parsed_query.question_type == "parameter":
        if section_type == "methods":
            score += 1.5
            reasons.append("parameter_query_methods:+1.5")
        elif section_type == "results":
            score += 1.0
            reasons.append("parameter_query_results:+1.0")
        elif section_type == "abstract":
            score -= 0.5
            reasons.append("parameter_query_abstract:-0.5")
        else:
            score -= 0.3
            reasons.append("parameter_query_non_method_section:-0.3")

        if not chunk_has_cvd_signal and recipe_pattern_count == 0:
            score -= 1.2
            reasons.append("parameter_query_no_recipe_signal:-1.2")

    if parsed_query.question_type == "fact":
        if section_type in {"methods", "results", "abstract"}:
            score += 0.8
            reasons.append("fact_query_informative_section:+0.8")

    if parsed_query.question_type == "evidence_locator":
        if chunk.get("page") is not None:
            score += 1.0
            reasons.append("locator_has_page:+1.0")
        if section:
            score += 0.5
            reasons.append("locator_has_section:+0.5")

    if parsed_query.page_location_requested and chunk.get("page") is not None:
        score += 0.6
        reasons.append("page_location_requested:+0.6")

    if source_type == "paragraph":
        score += 0.4
        reasons.append("paragraph:+0.4")
    elif source_type == "figure_caption":
        if parsed_query.figure_requested:
            score += 0.8
            reasons.append("figure_requested_caption:+0.8")
        else:
            score += 0.1
            reasons.append("caption:+0.1")

    return score, reasons


def search_metadata_candidates(
    query: str,
    top_k: int = 20,
) -> list[dict[str, Any]]:
    parsed_query = parse_query(query)
    chunks = load_chunks()

    scored = []
    for chunk in chunks:
        score, reasons = _metadata_match_score(chunk, parsed_query)

        if score <= 0:
            continue

        scored.append(
            {
                "chunk": chunk,
                "metadata_score": float(score),
                "metadata_reasons": reasons,
            }
        )

    scored.sort(
        key=lambda item: item["metadata_score"],
        reverse=True,
    )

    return scored[:top_k]