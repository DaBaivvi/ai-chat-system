"""Domain terminology normalization for 2D-material / CVD RAG."""

from __future__ import annotations

import re
from typing import Iterable


def _normalize_basic(text: str) -> str:
    """Lowercase, trim, collapse whitespace, normalize separators."""
    text = (text or "").strip().lower()
    text = text.replace("_", " ").replace("-", " ")
    text = re.sub(r"\s+", " ", text)
    return text


MATERIAL_SYNONYMS = {
    "graphene": {
        "graphene",
        "gr",
    },
    "hbn": {
        "hbn",
        "hexagonal boron nitride",
        "boron nitride",
        "hexagonal-boron-nitride",
    },
    "mos2": {
        "mos2",
        "mo s2",
        "molybdenum disulfide",
    },
    "mose2": {
        "mose2",
        "mo se2",
        "molybdenum diselenide",
    },
    "ws2": {
        "ws2",
        "w s2",
        "tungsten disulfide",
    },
    "wse2": {
        "wse2",
        "w se2",
        "tungsten diselenide",
    },
    "cnt": {
        "cnt",
        "carbon nanotube",
        "carbon nanotubes",
    },
    "2d materials": {
        "2d materials",
        "two dimensional materials",
        "two-dimensional materials",
    },
}

OUTCOME_SYNONYMS = {
    "monolayer": {
        "monolayer",
        "single layer",
        "single-layer",
        "1l",
    },
    "bilayer": {
        "bilayer",
        "double layer",
        "double-layer",
        "2l",
    },
    "multilayer": {
        "multilayer",
        "multi layer",
        "multi-layer",
        "few layer",
        "few-layer",
    },
    "plasma": {
        "plasma",
    },
}

PARAMETER_NAME_SYNONYMS = {
    "precursor": {
        "precursor",
        "precursors",
        "feed gas",
        "feed gases",
        "feedstock",
        "feedstocks",
    },
    "substrate": {
        "substrate",
        "substrates",
    },
    "catalyst": {
        "catalyst",
        "catalysts",
    },
    "temperature": {
        "temperature",
        "temperatures",
    },
    "pressure": {
        "pressure",
        "pressures",
    },
    "time": {
        "time",
        "growth time",
        "duration",
    },
    "flow_rate": {
        "flow rate",
        "flow rates",
        "gas flow",
        "gas flow rate",
    },
    "carrier_gas": {
        "carrier gas",
        "carrier gases",
    },
}

CHEMICAL_TERM_SYNONYMS = {
    "copper": {"cu", "copper"},
    "nickel": {"ni", "nickel"},
    "methane": {"methane", "ch4"},
    "acetylene": {"acetylene", "c2h2"},
    "ethylene": {"ethylene", "c2h4"},
    "methanol": {"methanol", "ch3oh"},
    "argon": {"argon", "ar"},
    "hydrogen": {"hydrogen", "h2"},
    "nitrogen": {"nitrogen", "n2"},
    "helium": {"helium", "he"},
}


def _lookup_canonical(value: str, mapping: dict[str, set[str]]) -> str | None:
    value_norm = _normalize_basic(value)
    if not value_norm:
        return None

    for canonical, variants in mapping.items():
        normalized_variants = {_normalize_basic(v) for v in variants}
        if value_norm == _normalize_basic(canonical) or value_norm in normalized_variants:
            return canonical
    return None


def normalize_material(value: str) -> str | None:
    return _lookup_canonical(value, MATERIAL_SYNONYMS)


def normalize_outcome(value: str) -> str | None:
    return _lookup_canonical(value, OUTCOME_SYNONYMS)


def normalize_parameter_name(value: str) -> str | None:
    return _lookup_canonical(value, PARAMETER_NAME_SYNONYMS)


def normalize_chemical_term(value: str) -> str | None:
    return _lookup_canonical(value, CHEMICAL_TERM_SYNONYMS)


def normalize_source_name(value: str) -> str:
    """Keep source names readable while removing excess whitespace."""
    value = (value or "").strip()
    value = re.sub(r"\s+", " ", value)
    return value


def normalize_text_list(
    values: Iterable[str],
    *,
    normalizer,
    drop_unknown: bool = False,
) -> list[str]:
    """Normalize a list of strings and deduplicate while preserving order."""
    seen = set()
    output: list[str] = []

    for raw in values or []:
        if raw is None:
            continue
        raw_str = str(raw).strip()
        if not raw_str:
            continue

        normalized = normalizer(raw_str)
        if normalized is None:
            if drop_unknown:
                continue
            normalized = _normalize_basic(raw_str)

        if normalized in seen:
            continue
        seen.add(normalized)
        output.append(normalized)

    return output


def normalize_precursor_list(values: Iterable[str]) -> list[str]:
    return normalize_text_list(values, normalizer=normalize_chemical_term, drop_unknown=False)


def normalize_material_list(values: Iterable[str]) -> list[str]:
    return normalize_text_list(values, normalizer=normalize_material, drop_unknown=False)


def normalize_outcome_list(values: Iterable[str]) -> list[str]:
    return normalize_text_list(values, normalizer=normalize_outcome, drop_unknown=False)