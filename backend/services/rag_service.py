from typing import Any
import re

from backend.rag.retrieve.retriever import search_similar_chunks
from backend.rag.retrieve.recipe_loader import search_recipes, format_recipe_results
from backend.rag.retrieve.retriever import retrieve_evidence_bundle

DEFAULT_ALLOWED_COLLECTIONS = ["cvd_2d_core"]


def _normalize_query(query: str) -> str:
    return " ".join((query or "").lower().split())


def rewrite_query_for_retrieval(query: str) -> str:
    q = (query or "").strip()
    q_low = q.lower()

    parts: list[str] = []

    # keep original query
    if q:
        parts.append(q)

    # keyword enrichments for your domain
    if "graphene" in q_low:
        parts.append("graphene CVD growth")

    if "pressure" in q_low or "chamber pressure" in q_low:
        parts.append("chamber pressure CVD")

    if "precursor" in q_low:
        parts.append("precursor trend figure")

    if "figure" in q_low or "fig" in q_low:
        parts.append("figure caption")

    if "lu et al. 2026" in q_low or "lu 2026" in q_low:
        parts.append("Text Mining of CVD Synthesis Recipes for 2D Materials")

    if "2d materials" in q_low:
        parts.append("graphene CVD 2D materials")

    # light cleanup version
    cleaned = q
    cleaned = re.sub(r"\bwhat is the exact\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bwhat is\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bused in\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bshown in\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = " ".join(cleaned.split()).strip()
    if cleaned:
        parts.append(cleaned)

    # deduplicate while preserving order
    seen = set()
    final_parts = []
    for p in parts:
        norm = _normalize_query(p)
        if norm and norm not in seen:
            seen.add(norm)
            final_parts.append(p)

    return " | ".join(final_parts)


def _detect_query_intent(query: str) -> dict[str, bool]:
    query_low = _normalize_query(query)

    asks_why_or_mechanism = any(
        keyword in query_low
        for keyword in ["why", "reason", "because", "mechanism", "preferred", "advantage", "advantages"]
    )
    asks_figure_reference = any(
        keyword in query_low
        for keyword in ["which figure", "what figure", "which fig", "what fig", "shown in figure", "shown in fig", "figure"]
    )
    asks_growth_outcome = any(
        keyword in query_low
        for keyword in [
            "growth outcome", "growth outcomes", "outcome", "outcomes",
            "result", "results", "layer number", "monolayer",
            "bilayer", "multilayer", "few-layer", "few layer",
        ]
    )

    return {
        "asks_why_or_mechanism": asks_why_or_mechanism,
        "asks_figure_reference": asks_figure_reference,
        "asks_growth_outcome": asks_growth_outcome,
    }


def _has_causal_language(text: str) -> bool:
    text_low = (text or "").lower()
    causal_keywords = [
        "due to",
        "because",
        "prevent",
        "prevents",
        "preventing",
        "enable",
        "enables",
        "suppress",
        "suppresses",
        "suppressing",
        "therefore",
        "thus",
        "solubility",
    ]
    return any(keyword in text_low for keyword in causal_keywords)


def _sort_mechanism_paragraphs(items: list[dict]) -> list[dict]:
    return sorted(
        items,
        key=lambda item: (
            0 if _has_causal_language(item.get("text", "")) else 1,
            -(item.get("rerank_score") or 0.0),
        ),
    )


def _sort_outcome_results(items: list[dict]) -> list[dict]:
    return sorted(
        items,
        key=lambda item: (
            -len(item.get("result_tags") or []),
            len(item.get("parameter_tags") or []),
            -(item.get("rerank_score") or 0.0),
        ),
    )


def _extract_preferred_doc_ids(recipe_results: list[dict], max_docs: int = 2) -> list[str]:
    doc_ids: list[str] = []
    seen = set()

    for item in recipe_results:
        doc_id = item.get("doc_id")
        if not doc_id or doc_id in seen:
            continue
        seen.add(doc_id)
        doc_ids.append(doc_id)
        if len(doc_ids) >= max_docs:
            break

    return doc_ids


def _select_text_results_by_intent(results: list[dict], intent: dict[str, bool], top_k: int) -> list[dict]:
    if not results:
        return []

    figure_results = [item for item in results if item.get("source_type") == "figure_caption"]
    paragraph_results = [item for item in results if item.get("source_type") == "paragraph"]
    other_results = [
        item for item in results
        if item.get("source_type") not in {"figure_caption", "paragraph"}
    ]

    selected = []

    def extend_unique(items: list[dict], limit: int | None = None):
        count = 0
        for item in items:
            if item in selected:
                continue
            selected.append(item)
            count += 1
            if limit is not None and count >= limit:
                break

    if intent["asks_figure_reference"]:
        extend_unique(figure_results, limit=3)
        extend_unique(paragraph_results, limit=2)
        extend_unique(other_results)
    elif intent["asks_why_or_mechanism"]:
        mechanism_paragraphs = _sort_mechanism_paragraphs(paragraph_results)
        mechanism_figures = _sort_mechanism_paragraphs(figure_results)
        extend_unique(mechanism_figures, limit=2)
        extend_unique(mechanism_paragraphs, limit=2)
        extend_unique(other_results)
    elif intent["asks_growth_outcome"]:
        outcome_first = _sort_outcome_results([
            item for item in results
            if item.get("result_tags")
        ])
        outcome_paragraphs = _sort_outcome_results([
            item for item in paragraph_results
            if item.get("result_tags")
        ])
        extend_unique(outcome_first, limit=2)
        extend_unique(outcome_paragraphs, limit=2)
        extend_unique(figure_results, limit=1)
        extend_unique(other_results)
    else:
        extend_unique(results)

    return selected[:top_k]


def _deduplicate_text_results(results: list[dict], max_items: int = 6) -> list[dict]:
    selected = []
    seen_keys = set()

    for item in results:
        key = (
            item.get("doc_id"),
            item.get("page"),
            item.get("source_type"),
            item.get("figure_id"),
            (item.get("text", "")[:180]).strip(),
        )
        if key in seen_keys:
            continue

        seen_keys.add(key)
        selected.append(item)

        if len(selected) >= max_items:
            break

    return selected


def _deduplicate_recipe_results(results: list[dict], max_items: int = 3) -> list[dict]:
    selected = []
    seen = set()

    for item in results:
        key = (
            item.get("doc_id"),
            item.get("page"),
            item.get("material"),
            item.get("topic"),
            item.get("growth_outcome"),
            item.get("mechanism"),
        )
        if key in seen:
            continue

        seen.add(key)
        selected.append(item)

        if len(selected) >= max_items:
            break

    return selected


def _format_text_evidence(results: list[dict]) -> str:
    if not results:
        return ""

    parts = []
    for i, item in enumerate(results, start=1):
        source = item.get("source", "Unknown source")
        page = item.get("page")
        section = item.get("section")
        source_type = item.get("source_type")
        figure_id = item.get("figure_id")
        text = item.get("text", "").strip()

        meta = [source]
        if page is not None:
            meta.append(f"p.{page}")
        if section:
            meta.append(section)
        if source_type:
            meta.append(source_type)
        if figure_id:
            meta.append(figure_id)

        parts.append(
            f"Text Evidence {i}\n"
            f"({' | '.join(meta)})\n"
            f"{text}"
        )

    return "\n\n".join(parts)


def _format_recipe_evidence(results: list[dict]) -> str:
    return format_recipe_results(results)


def _filter_text_results_by_query_alignment(
    text_results: list[dict],
    parsed_query: dict[str, Any] | None,
) -> list[dict]:
    if not parsed_query:
        return text_results

    query_materials = set(parsed_query.get("materials") or [])
    query_parameters = set(parsed_query.get("parameters") or [])
    query_methods = set(parsed_query.get("methods") or [])

    if not query_materials and not query_parameters and not query_methods:
        return text_results

    strong = []
    weak = []

    for item in text_results:
        item_materials = set(item.get("material_tags") or [])
        item_parameters = set(item.get("parameter_tags") or [])
        text_low = (item.get("text") or "").lower()

        material_match = bool(query_materials & item_materials)
        parameter_match = bool(query_parameters & item_parameters)
        method_match = any(m in text_low for m in query_methods) if query_methods else False

        if query_materials:
            if material_match and (parameter_match or method_match):
                strong.append(item)
            elif material_match:
                weak.append(item)
        else:
            if parameter_match or method_match:
                strong.append(item)
            else:
                weak.append(item)

    if strong:
        return strong + weak

    return text_results


def build_rag_context(
    query: str,
    top_k: int = 4,
    allowed_collections: list[str] | None = None,
) -> dict[str, Any]:
    retrieval_query = rewrite_query_for_retrieval(query)
    active_collections = allowed_collections or DEFAULT_ALLOWED_COLLECTIONS

    print("ORIGINAL QUERY:", query)
    print("RETRIEVAL QUERY:", retrieval_query)

    bundle = retrieve_evidence_bundle(
        query=query,
        top_k=top_k,
        allowed_collections=active_collections,
        preferred_doc_ids=None,
    )

    parsed_query = bundle.get("parsed_query", {})
    text_results = bundle.get("chunk_results", [])
    recipe_results = bundle.get("recipe_results", [])

    question_type = parsed_query.get("question_type") or "general"

    intent = {
        "question_type": question_type,
        "asks_why_or_mechanism": bool(
            parsed_query.get("mechanism_requested")
            or question_type == "mechanism"
        ),
        "asks_figure_reference": bool(
            parsed_query.get("figure_requested")
            or question_type == "evidence_locator"
        ),
        "asks_growth_outcome": bool(
            parsed_query.get("outcomes")
            or question_type == "parameter"
        ),
        "page_location_requested": bool(parsed_query.get("page_location_requested")),
        "figure_requested": bool(parsed_query.get("figure_requested")),
        "comparison_requested": bool(parsed_query.get("comparison_requested")),
    }

    recipe_results = _deduplicate_recipe_results(recipe_results, max_items=4)
    text_results = _deduplicate_text_results(
        text_results,
        max_items=max(top_k + 6, 10),
    )

    text_results = _filter_text_results_by_query_alignment(
        text_results=text_results,
        parsed_query=parsed_query,
    )

    text_results = [
        item for item in text_results
        if item.get("source_type") != "reference"
    ]


    # -----------------------------
    # routing by question type
    # -----------------------------
    if question_type == "parameter":
        filtered = []
        for item in text_results:
            params = set(item.get("parameter_tags") or [])
            mats = set(item.get("material_tags") or [])

            if parsed_query.get("parameters"):
                if params & set(parsed_query["parameters"]):
                    filtered.append(item)
                    continue

            if parsed_query.get("materials"):
                if mats & set(parsed_query["materials"]):
                    filtered.append(item)
                    continue

        if filtered:
            text_results = filtered

        text_results.sort(
            key=lambda item: (
                -(item.get("metadata_score") or 0.0),
                -len(item.get("parameter_tags") or []),
                0 if item.get("source_type") == "figure_caption" else 1,
                -(item.get("hybrid_score_v2") or 0.0),
            )
        )

        text_results = text_results[: max(top_k, 3)]
        recipe_results = recipe_results[:3]

    elif question_type == "evidence_locator":
        text_results.sort(
            key=lambda item: (
                0 if item.get("source_type") == "figure_caption" else 1,
                0 if item.get("figure_id") else 1,
                item.get("page") or 999,
            )
        )
        text_results = text_results[: min(top_k, 3)]
        recipe_results = []

    elif question_type == "comparison":
        seen_docs = {}
        diversified = []

        for item in text_results:
            doc_id = item.get("doc_id")
            seen_docs.setdefault(doc_id, 0)

            if seen_docs[doc_id] >= 2:
                continue

            diversified.append(item)
            seen_docs[doc_id] += 1

            if len(diversified) >= max(top_k + 2, 6):
                break

        text_results = diversified

    else:
        text_results = _select_text_results_by_intent(
            text_results,
            intent=intent,
            top_k=top_k,
        )

    # -----------------------------
    # single-paper vs multi-paper
    # -----------------------------
    doc_counts = {}
    for item in text_results:
        doc_id = item.get("doc_id")
        if not doc_id:
            continue
        doc_counts[doc_id] = doc_counts.get(doc_id, 0) + 1

    if doc_counts:
        dominant_doc_count = max(doc_counts.values())
        dominant_doc_fraction = dominant_doc_count / max(len(text_results), 1)
    else:
        dominant_doc_fraction = 0.0

    answer_mode = (
        "single_paper"
        if dominant_doc_fraction >= 0.6
        else "multi_paper"
    )

    recipe_context = _format_recipe_evidence(recipe_results)
    text_context = _format_text_evidence(text_results)

    sections = []
    if recipe_context:
        sections.append("Structured recipe evidence:\n" + recipe_context)
    if text_context:
        sections.append("Retrieved text evidence:\n" + text_context)

    full_context = "\n\n".join(sections).strip()

    return {
        "query": query,
        "retrieval_query": retrieval_query,
        "context_text": full_context,
        "text_results": text_results,
        "recipe_results": recipe_results,
        "intent": intent,
        "parsed_query": parsed_query,
        "answer_mode": answer_mode,
        "dominant_doc_fraction": dominant_doc_fraction,
    }


def extract_citations(results: list[dict]) -> list[dict]:
    citations = []
    seen = set()

    for item in results:
        source = item.get("source") or "Unknown source"
        page = item.get("page")
        section = item.get("section")
        source_type = item.get("source_type")
        figure_id = item.get("figure_id")

        key = (source, page, section, source_type, figure_id)
        if key in seen:
            continue
        seen.add(key)

        citations.append({
            "source": source,
            "page": page,
            "section": section,
            "source_type": source_type,
            "figure_id": figure_id,
        })

    return citations