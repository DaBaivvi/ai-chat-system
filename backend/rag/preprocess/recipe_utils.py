"""Utilities for constructing and normalizing structured recipe records."""

from __future__ import annotations

from typing import Any

from backend.models.recipe_schema import CitationRecord, RecipeRecord
from .normalization import (
    normalize_chemical_term,
    normalize_material,
    normalize_outcome,
    normalize_precursor_list,
    normalize_source_name,
)


def make_recipe_id(doc_id: str, index: int) -> str:
    return f"{doc_id}_r{index + 1:03d}"


def _normalize_string(value: Any) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _normalize_page(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_material_field(value: Any) -> str | None:
    text = _normalize_string(value)
    if not text:
        return None
    return normalize_material(text) or text.lower()


def _normalize_outcome_field(value: Any) -> str | None:
    text = _normalize_string(value)
    if not text:
        return None
    return normalize_outcome(text) or text.lower()


def _normalize_precursors_field(value: Any) -> list[str]:
    if value is None:
        return []

    if isinstance(value, list):
        raw_values = [str(v) for v in value if v is not None]
    else:
        raw_values = [part.strip() for part in str(value).split(",") if part.strip()]

    return normalize_precursor_list(raw_values)


def _normalize_chemical_field(value: Any) -> str | None:
    text = _normalize_string(value)
    if not text:
        return None
    return normalize_chemical_term(text) or text.lower()


def normalize_recipe_record(
    raw: dict[str, Any],
    doc_meta: dict[str, Any] | None = None,
    index: int = 0,
) -> dict[str, Any]:
    """
    Normalize a loose recipe dict into a stable RecipeRecord-shaped dict.
    """
    raw = raw or {}
    doc_meta = doc_meta or {}

    doc_id = _normalize_string(raw.get("doc_id")) or _normalize_string(doc_meta.get("doc_id")) or "unknown_doc"
    source = normalize_source_name(
        _normalize_string(raw.get("source"))
        or _normalize_string((raw.get("citation") or {}).get("source"))
        or _normalize_string(doc_meta.get("source"))
        or "Unknown source"
    )
    title = (
        _normalize_string(raw.get("title"))
        or _normalize_string(doc_meta.get("title"))
        or "Untitled"
    )

    page = _normalize_page(raw.get("page"))
    if page is None:
        page = _normalize_page((raw.get("citation") or {}).get("page"))

    citation = CitationRecord(
        source=source,
        page=page,
        section=_normalize_string(raw.get("section")),
        figure_id=_normalize_string(raw.get("figure_id")),
    )

    record = RecipeRecord(
        recipe_id=_normalize_string(raw.get("recipe_id")) or make_recipe_id(doc_id, index),
        doc_id=doc_id,
        source=source,
        title=title,
        material=_normalize_material_field(raw.get("material")),
        topic=_normalize_string(raw.get("topic")),
        growth_outcome=_normalize_outcome_field(raw.get("growth_outcome")),
        precursors=_normalize_precursors_field(raw.get("precursors")),
        substrate=_normalize_chemical_field(raw.get("substrate")),
        catalyst=_normalize_chemical_field(raw.get("catalyst")),
        comparison=_normalize_string(raw.get("comparison")),
        mechanism=_normalize_string(raw.get("mechanism")),
        evidence_text=_normalize_string(raw.get("evidence_text")) or "",
        page=page,
        figure_id=_normalize_string(raw.get("figure_id")),
        section=_normalize_string(raw.get("section")),
        citation=citation,
    )

    return record.to_dict()


def normalize_recipe_records(
    records: list[dict[str, Any]],
    doc_meta: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    normalized = []
    for idx, raw in enumerate(records or []):
        normalized.append(
            normalize_recipe_record(
                raw=raw,
                doc_meta=doc_meta,
                index=idx,
            )
        )
    return normalized