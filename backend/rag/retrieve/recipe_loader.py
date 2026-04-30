import json
import re
from typing import Any

from backend.rag.config import RECIPES_FILE
from backend.rag.corpus.document_registry import (
    get_document_by_doc_id,
    get_document_by_source,
    get_doc_ids_by_collection,
)
from backend.rag.preprocess.normalization import normalize_material, normalize_outcome
from backend.rag.preprocess.recipe_utils import normalize_recipe_records

SEARCHABLE_RECIPE_FIELDS = [
    "material",
    "topic",
    "growth_outcome",
    "precursors",
    "substrate",
    "catalyst",
    "comparison",
    "mechanism",
    "evidence_text",
    "source",
    "title",
    "figure_id",
    "section",
]


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    value = value.lower().strip()
    value = re.sub(r"[\s\-_]+", " ", value)
    return value


def _resolve_doc_meta(raw: dict[str, Any]):
    """
    Try multiple ways to map a recipe record onto the registered document metadata.
    """
    raw_doc_id = raw.get("doc_id")
    if raw_doc_id:
        doc_meta = get_document_by_doc_id(str(raw_doc_id))
        if doc_meta is not None:
            return doc_meta

    citation = raw.get("citation") or {}
    citation_source = citation.get("source")
    if citation_source:
        doc_meta = get_document_by_source(str(citation_source))
        if doc_meta is not None:
            return doc_meta

    source = raw.get("source")
    if source:
        doc_meta = get_document_by_source(str(source))
        if doc_meta is not None:
            return doc_meta

    return None


def load_recipes() -> list[dict]:
    if not RECIPES_FILE.exists():
        return []

    with open(RECIPES_FILE, "r", encoding="utf-8") as f:
        raw_records = json.load(f)

    normalized_records: list[dict[str, Any]] = []

    for raw in raw_records:
        doc_meta = _resolve_doc_meta(raw)

        records = normalize_recipe_records([raw], doc_meta=doc_meta)

        # Force metadata alignment with registry when matched
        if doc_meta is not None:
            for record in records:
                record["doc_id"] = doc_meta.get("doc_id")
                record["source"] = doc_meta.get("source") or record.get("source")
                record["title"] = doc_meta.get("title") or record.get("title")
                if record.get("page") is None:
                    record["page"] = raw.get("page")

        normalized_records.extend(records)

    normalized_records.sort(
        key=lambda item: item.get("record_id") or item.get("recipe_id") or ""
    )
    return normalized_records


def _stringify_field(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(str(v) for v in value if v is not None)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _build_recipe_search_blob(recipe: dict[str, Any]) -> str:
    parts = []
    for field in SEARCHABLE_RECIPE_FIELDS:
        parts.append(_stringify_field(recipe.get(field)))
    return " ".join(parts).lower()


def _extract_query_signals(query: str) -> dict[str, Any]:
    query_lower = query.lower().strip()
    query_words = re.findall(r"[a-z0-9\-\+\.]+", query_lower)

    normalized_materials = []
    normalized_outcomes = []

    for word in query_words:
        material = normalize_material(word)
        if material:
            normalized_materials.append(material)

        outcome = normalize_outcome(word)
        if outcome:
            normalized_outcomes.append(outcome)

    parameters = []
    methods = []

    parameter_terms = {
        "substrate",
        "precursor",
        "precursors",
        "catalyst",
        "temperature",
        "pressure",
        "time",
        "flow",
        "flow rate",
    }

    method_terms = {
        "cvd",
        "apcvd",
        "lpcvd",
        "pecvd",
        "growth",
        "synthesis",
        "deposition",
    }

    for term in parameter_terms:
        if term in query_lower:
            parameters.append(term)

    for term in method_terms:
        if term in query_lower:
            methods.append(term)

    return {
        "query_lower": query_lower,
        "query_words": query_words,
        "materials": list(dict.fromkeys(normalized_materials)),
        "outcomes": list(dict.fromkeys(normalized_outcomes)),
        "parameters": list(dict.fromkeys(parameters)),
        "methods": list(dict.fromkeys(methods)),
    }


def _score_recipe(recipe: dict[str, Any], query_signals: dict[str, Any]) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []

    recipe_blob = _build_recipe_search_blob(recipe)
    material = (recipe.get("material") or "").lower()
    growth_outcome = (recipe.get("growth_outcome") or "").lower()
    topic = (recipe.get("topic") or "").lower()
    mechanism = (recipe.get("mechanism") or "").lower()
    substrate = (recipe.get("substrate") or "").lower()
    catalyst = (recipe.get("catalyst") or "").lower()
    section = (recipe.get("section") or "").lower()
    evidence_text = (recipe.get("evidence_text") or "").lower()
    precursors = [str(v).lower() for v in (recipe.get("precursors") or [])]

    overlap = 0
    for word in query_signals["query_words"]:
        if word in recipe_blob:
            overlap += 1

    if overlap > 0:
        score += overlap * 0.15
        reasons.append(f"word_overlap:+{overlap * 0.15:.2f}")

    for normalized_material in query_signals["materials"]:
        if normalized_material and normalized_material == material:
            score += 0.60
            reasons.append("material_match:+0.60")

    for normalized_outcome in query_signals["outcomes"]:
        if normalized_outcome and normalized_outcome == growth_outcome:
            score += 0.40
            reasons.append("outcome_match:+0.40")

    query_lower = query_signals["query_lower"]
    parameters = set(query_signals.get("parameters") or [])
    methods = set(query_signals.get("methods") or [])

    if "substrate" in parameters and substrate:
        score += 0.45
        reasons.append("substrate_query:+0.45")

    if ("precursor" in parameters or "precursors" in parameters) and precursors:
        score += 0.45
        reasons.append("precursor_query:+0.45")

    if "catalyst" in parameters and catalyst:
        score += 0.35
        reasons.append("catalyst_query:+0.35")

    if "temperature" in parameters and (
        "temperature" in recipe_blob or "°c" in recipe_blob or "celsius" in recipe_blob
    ):
        score += 0.35
        reasons.append("temperature_query:+0.35")

    if "pressure" in parameters and (
        "pressure" in recipe_blob or "torr" in recipe_blob or "atm" in recipe_blob
    ):
        score += 0.35
        reasons.append("pressure_query:+0.35")

    if "time" in parameters and (
        "time" in recipe_blob or "minute" in recipe_blob or "hour" in recipe_blob
    ):
        score += 0.30
        reasons.append("time_query:+0.30")

    if methods:
        if any(term in recipe_blob for term in methods):
            score += 0.35
            reasons.append("method_match:+0.35")
        elif any(term in topic for term in methods):
            score += 0.20
            reasons.append("method_topic_match:+0.20")

    if any(term in query_lower for term in ["why", "reason", "mechanism", "preferred"]):
        if mechanism:
            score += 0.25
            reasons.append("mechanism_query:+0.25")

    if any(term in query_lower for term in ["trend", "trends", "common", "commonly", "typical"]):
        if "trend" in topic or "trend" in mechanism:
            score += 0.20
            reasons.append("trend_query:+0.20")

    if section:
        if "method" in section or "experimental" in section:
            score += 0.10
            reasons.append("methods_section:+0.10")

    if evidence_text:
        score += 0.05
        reasons.append("has_evidence_text:+0.05")

    return score, reasons


def search_recipes(
    query: str,
    allowed_collections: list[str] | None = None,
    preferred_doc_ids: list[str] | None = None,
    top_k: int = 3,
) -> list[dict]:
    recipes = load_recipes()
    if not recipes:
        return []

    allowed_doc_ids = set(get_doc_ids_by_collection(allowed_collections) or [])
    preferred_doc_id_set = set(preferred_doc_ids or [])
    query_signals = _extract_query_signals(query)

    scored_results = []

    for recipe in recipes:
        recipe_doc_id = recipe.get("doc_id")
        if not recipe_doc_id:
            continue

        if allowed_doc_ids and recipe_doc_id not in allowed_doc_ids:
            continue

        score, reasons = _score_recipe(recipe, query_signals)
        if score <= 0:
            continue

        if preferred_doc_id_set and recipe_doc_id in preferred_doc_id_set:
            score += 0.30
            reasons.append("preferred_doc:+0.30")

        enriched = dict(recipe)
        enriched["recipe_score"] = score
        enriched["recipe_score_reasons"] = reasons
        scored_results.append(enriched)

    scored_results.sort(
        key=lambda item: item.get("recipe_score", 0.0),
        reverse=True,
    )
    return scored_results[:top_k]


def format_recipe_results(recipes: list[dict]) -> str:
    if not recipes:
        return ""

    blocks = []

    for i, recipe in enumerate(recipes, start=1):
        source = recipe.get("source", "Unknown source")
        title = recipe.get("title", "Untitled")
        page = recipe.get("page")
        material = recipe.get("material")
        growth_outcome = recipe.get("growth_outcome")
        topic = recipe.get("topic")
        precursors = recipe.get("precursors") or []
        substrate = recipe.get("substrate")
        catalyst = recipe.get("catalyst")
        comparison = recipe.get("comparison")
        mechanism = recipe.get("mechanism")
        figure_id = recipe.get("figure_id")
        section = recipe.get("section")

        meta_parts = [source]
        if page is not None:
            meta_parts.append(f"p.{page}")
        if figure_id:
            meta_parts.append(figure_id)
        if section:
            meta_parts.append(section)

        fields = []
        if material:
            fields.append(f"material={material}")
        if topic:
            fields.append(f"topic={topic}")
        if growth_outcome:
            fields.append(f"growth_outcome={growth_outcome}")
        if precursors:
            fields.append(f"precursors={', '.join(precursors)}")
        if substrate:
            fields.append(f"substrate={substrate}")
        if catalyst:
            fields.append(f"catalyst={catalyst}")
        if comparison:
            fields.append(f"comparison={comparison}")
        if mechanism:
            fields.append(f"mechanism={mechanism}")

        blocks.append(
            f"[Structured Recipe {i}]\n"
            f"Title: {title}\n"
            f"({' | '.join(meta_parts)})\n"
            f"{'; '.join(fields)}"
        )

    return "\n\n".join(blocks)