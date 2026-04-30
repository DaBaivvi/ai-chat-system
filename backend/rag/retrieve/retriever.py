import json
import re
from typing import Any


from backend.rag.corpus.document_registry import (
    get_doc_ids_by_collection,
    get_document_by_doc_id,
    get_canonical_doc_id,
)
from backend.rag.config import (
    TOP_K,
)
from backend.rag.retrieve.query_parser import parse_query
from backend.rag.retrieve.dense_retriever import search_dense_candidates
from backend.rag.retrieve.bm25_retriever import search_bm25_candidates
from backend.rag.retrieve.metadata_retriever import search_metadata_candidates

from backend.rag.retrieve.recipe_loader import (
    search_recipes,
    format_recipe_results,
)

from backend.rag.retrieve.dense_retriever import load_chunks



EXCLUDED_SOURCE_TYPES = {"reference"}

CAUSAL_TEXT_KEYWORDS = [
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
]

def _base_similarity_score(distance: float) -> float:
    return 1.0 / (1.0 + max(distance, 0.0))


def _looks_like_reference_noise(text: str) -> bool:
    text_low = text.lower()

    reference_signals = 0
    if "et al." in text_low:
        reference_signals += 1
    if re.search(r"\b(19|20)\d{2}\b", text_low):
        reference_signals += 1
    if "doi.org" in text_low or "doi:" in text_low:
        reference_signals += 1
    if "proceedings of" in text_low:
        reference_signals += 1
    if re.search(r"\b\d+\s*\(\d{4}\)\s*:\s*\d+", text_low):
        reference_signals += 1

    return reference_signals >= 3


def _looks_like_footer_noise(text: str) -> bool:
    text_low = text.lower()
    noise_patterns = [
        "downloaded from",
        "wiley online library",
        "terms and conditions",
        "creative commons",
        "oa articles are governed",
        "provided the original work is properly cited",
    ]
    return any(pattern in text_low for pattern in noise_patterns)


def _has_causal_language(text: str) -> bool:
    text_low = text.lower()
    return any(keyword in text_low for keyword in CAUSAL_TEXT_KEYWORDS)


def _canonical_doc_id_from_doc_id(doc_id: str | None) -> str | None:
    if not doc_id:
        return None

    doc = get_document_by_doc_id(doc_id)
    if not doc:
        return doc_id

    return get_canonical_doc_id(doc) or doc_id




def _chunk_canonical_doc_id(chunk: dict[str, Any]) -> str | None:
    return _canonical_doc_id_from_doc_id(chunk.get("doc_id"))


def _build_query_signals(query: str) -> dict[str, Any]:
    parsed_query = parse_query(query)
    question_type = parsed_query.question_type

    return {
        "parsed_query": parsed_query,
        "question_type": question_type,
        "material_tags": set(parsed_query.materials),
        "parameter_tags": set(parsed_query.parameters),
        "result_tags": set(parsed_query.outcomes),
        "wants_figure": parsed_query.figure_requested,
        "asks_why_or_mechanism": (
            parsed_query.mechanism_requested or question_type == "mechanism"
        ),
        "asks_figure_reference": (
            parsed_query.figure_requested and question_type == "evidence_locator"
        ),
        "asks_growth_outcome": (
            bool(parsed_query.outcomes) or question_type in {"fact", "parameter", "comparison"}
        ),
        "page_location_requested": parsed_query.page_location_requested,
    }


def _score_chunk(
    chunk: dict[str, Any],
    distance: float,
    query_signals: dict[str, Any],
) -> tuple[float, list[str]]:
    score = _base_similarity_score(distance)
    reasons = [f"base={score:.4f}"]

    source_type = chunk.get("source_type") or "paragraph"
    if source_type == "figure_caption":
        score += 0.10
        reasons.append("figure_caption:+0.10")
    elif source_type == "paragraph":
        score += 0.05
        reasons.append("paragraph:+0.05")
    elif source_type == "reference":
        score -= 0.35
        reasons.append("reference:-0.35")

    material_tags = set(chunk.get("material_tags") or [])
    parameter_tags = set(chunk.get("parameter_tags") or [])
    result_tags = set(chunk.get("result_tags") or [])

    query_material_tags = set(query_signals["material_tags"])
    query_parameter_tags = set(query_signals["parameter_tags"])
    query_result_tags = set(query_signals["result_tags"])

    material_overlap = material_tags & query_material_tags
    parameter_overlap = parameter_tags & query_parameter_tags
    result_overlap = result_tags & query_result_tags

    if material_overlap:
        bonus = 0.15 * len(material_overlap)
        score += bonus
        reasons.append(f"material_match:+{bonus:.2f}")

    if parameter_overlap:
        bonus = 0.12 * len(parameter_overlap)
        score += bonus
        reasons.append(f"parameter_match:+{bonus:.2f}")

    if result_overlap:
        bonus = 0.12 * len(result_overlap)
        score += bonus
        reasons.append(f"result_match:+{bonus:.2f}")

    text = chunk.get("text", "")

    if query_signals["wants_figure"] and source_type == "figure_caption":
        score += 0.20
        reasons.append("figure_query:+0.20")

    if query_signals["asks_figure_reference"]:
        if source_type == "figure_caption":
            score += 0.18
            reasons.append("figure_reference_query:+0.18")
        if chunk.get("figure_id"):
            score += 0.08
            reasons.append("has_figure_id:+0.08")

    if query_signals["asks_why_or_mechanism"]:
        if source_type == "paragraph":
            score += 0.10
            reasons.append("mechanism_query_paragraph:+0.10")
            if not _has_causal_language(text):
                score -= 0.08
                reasons.append("mechanism_paragraph_without_causal_language:-0.08")
        if _has_causal_language(text):
            score += 0.12
            reasons.append("causal_language:+0.12")

    if query_signals["asks_growth_outcome"]:
        if result_tags:
            bonus = 0.12 * len(result_tags)
            score += bonus
            reasons.append(f"outcome_tag_bonus:+{bonus:.2f}")
        if parameter_overlap and not result_overlap:
            score -= 0.08
            reasons.append("outcome_query_parameter_only:-0.08")

    if query_signals["page_location_requested"]:
        if chunk.get("page") is not None:
            score += 0.08
            reasons.append("page_locator_has_page:+0.08")
        if chunk.get("section"):
            score += 0.04
            reasons.append("page_locator_has_section:+0.04")

    if _looks_like_footer_noise(text):
        score -= 0.25
        reasons.append("footer_noise:-0.25")

    if _looks_like_reference_noise(text) and source_type != "reference":
        score -= 0.20
        reasons.append("reference_like_noise:-0.20")

    if len(text.strip()) < 80:
        score -= 0.05
        reasons.append("short_text:-0.05")

    return score, reasons


def _build_result(
    chunk: dict[str, Any],
    distance: float,
    rerank_score: float,
    rerank_reasons: list[str],
    initial_rank: int,
) -> dict[str, Any]:
    doc_id = chunk.get("doc_id")
    canonical_doc_id = _chunk_canonical_doc_id(chunk)

    return {
        "rank": initial_rank,
        "score": float(distance),
        "rerank_score": float(rerank_score),
        "rerank_reasons": rerank_reasons,
        "chunk_id": chunk["chunk_id"],
        "doc_id": doc_id,
        "canonical_doc_id": canonical_doc_id,
        "title": chunk.get("title"),
        "text": chunk.get("text", ""),
        "source": chunk.get("source"),
        "page": chunk.get("page"),
        "section": chunk.get("section"),
        "subsection": chunk.get("subsection"),
        "source_type": chunk.get("source_type"),
        "figure_id": chunk.get("figure_id"),
        "material_tags": chunk.get("material_tags", []),
        "parameter_tags": chunk.get("parameter_tags", []),
        "result_tags": chunk.get("result_tags", []),
        "cleaning_flags": chunk.get("cleaning_flags", {}),
    }


def _deduplicate_by_canonical_signature(results: list[dict]) -> list[dict]:
    deduped = []
    seen = set()

    for item in results:
        key = (
            item.get("canonical_doc_id") or item.get("doc_id"),
            item.get("page"),
            item.get("source_type"),
            item.get("figure_id"),
            (item.get("text", "")[:180]).strip(),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)

    return deduped


def _select_diverse_results(results: list[dict], top_k: int) -> list[dict]:
    selected = []
    figure_counts = {}
    page_counts = {}
    canonical_page_counts = {}

    for item in results:
        source_type = item.get("source_type")
        figure_id = item.get("figure_id")
        page = item.get("page")
        canonical_doc_id = item.get("canonical_doc_id") or item.get("doc_id")

        if source_type == "figure_caption" and figure_id:
            figure_key = (canonical_doc_id, figure_id)
            count = figure_counts.get(figure_key, 0)
            if count >= 1:
                continue

        if page is not None:
            page_key = (canonical_doc_id, page)
            count = page_counts.get(page_key, 0)
            if count >= 2:
                continue

        canonical_page_key = (canonical_doc_id, page, source_type)
        if canonical_page_counts.get(canonical_page_key, 0) >= 1:
            continue

        selected.append(item)

        if source_type == "figure_caption" and figure_id:
            figure_key = (canonical_doc_id, figure_id)
            figure_counts[figure_key] = figure_counts.get(figure_key, 0) + 1

        if page is not None:
            page_key = (canonical_doc_id, page)
            page_counts[page_key] = page_counts.get(page_key, 0) + 1

        canonical_page_counts[canonical_page_key] = (
            canonical_page_counts.get(canonical_page_key, 0) + 1
        )

        if len(selected) >= top_k:
            break

    has_paragraph = any(item.get("source_type") == "paragraph" for item in selected)

    paragraph_candidates = [
        item for item in results
        if item.get("source_type") == "paragraph"
    ]

    paragraph_candidate = None
    if paragraph_candidates:
        paragraph_candidate = max(
            paragraph_candidates,
            key=lambda item: item.get("rerank_score", 0.0),
        )

    if paragraph_candidate is not None and not has_paragraph:
        if len(selected) < top_k:
            if all(item.get("chunk_id") != paragraph_candidate.get("chunk_id") for item in selected):
                selected.append(paragraph_candidate)
        else:
            replace_idx = None
            for i in range(len(selected) - 1, -1, -1):
                if selected[i].get("source_type") == "figure_caption":
                    replace_idx = i
                    break
            if replace_idx is None:
                replace_idx = len(selected) - 1

            if all(
                i == replace_idx or selected[i].get("chunk_id") != paragraph_candidate.get("chunk_id")
                for i in range(len(selected))
            ):
                selected[replace_idx] = paragraph_candidate

    # 最后一层保险：按 chunk_id 去重
    deduped_selected = []
    seen_chunk_ids = set()

    for item in selected:
        chunk_id = item.get("chunk_id")
        if chunk_id in seen_chunk_ids:
            continue
        seen_chunk_ids.add(chunk_id)
        deduped_selected.append(item)

    return deduped_selected[:top_k]


def search_similar_chunks(
    query: str,
    top_k: int = TOP_K,
    allowed_collections: list[str] | None = None,
    preferred_doc_ids: list[str] | None = None,
    overfetch_factor: int = 12,
) -> list[dict]:

    chunks = load_chunks()

    allowed_doc_ids = get_doc_ids_by_collection(allowed_collections)
    preferred_doc_id_set = {
        _canonical_doc_id_from_doc_id(doc_id)
        for doc_id in (preferred_doc_ids or [])
        if doc_id
    }

    query_signals = _build_query_signals(query)

    # 再计算 search_k
    search_k = min(max(top_k * overfetch_factor, top_k), len(chunks))

    # 再做 dense retrieval
    chunks, distances, indices = search_dense_candidates(
        query=query,
        search_k=search_k,
    )
    

    reranked_results = []

    for rank, chunk_idx in enumerate(indices[0]):
        if chunk_idx < 0 or chunk_idx >= len(chunks):
            continue

        chunk = chunks[chunk_idx]
        doc_id = chunk.get("doc_id")
        source_type = chunk.get("source_type") or "paragraph"

        if allowed_doc_ids and doc_id not in allowed_doc_ids:
            continue

        if source_type in EXCLUDED_SOURCE_TYPES:
            continue

        rerank_score, rerank_reasons = _score_chunk(
            chunk=chunk,
            distance=float(distances[0][rank]),
            query_signals=query_signals,
        )

        canonical_doc_id = _chunk_canonical_doc_id(chunk)
        if preferred_doc_id_set and canonical_doc_id in preferred_doc_id_set:
            rerank_score += 0.35
            rerank_reasons.append("preferred_doc:+0.35")

        result = _build_result(
            chunk=chunk,
            distance=float(distances[0][rank]),
            rerank_score=rerank_score,
            rerank_reasons=rerank_reasons,
            initial_rank=rank + 1,
        )
        reranked_results.append(result)

    reranked_results.sort(
        key=lambda item: (
            -(item.get("rerank_score") or 0.0),
            item.get("score") or 9999.0,
        )
    )

    reranked_results = _deduplicate_by_canonical_signature(reranked_results)
    selected = _select_diverse_results(reranked_results, top_k=top_k)

    for i, item in enumerate(selected, start=1):
        item["rank"] = i

    return selected


def format_retrieval_results(results: list[dict]) -> str:
    formatted_parts = []

    for item in results:
        source = item.get("source", "Unknown source")
        page = item.get("page")
        section = item.get("section")
        source_type = item.get("source_type")
        figure_id = item.get("figure_id")
        text = item.get("text", "").strip()

        meta_parts = [source]
        if page is not None:
            meta_parts.append(f"p.{page}")
        if section:
            meta_parts.append(section)
        if source_type:
            meta_parts.append(source_type)
        if figure_id:
            meta_parts.append(figure_id)

        meta_text = " | ".join(meta_parts)

        formatted_parts.append(
            f"[Evidence {item['rank']}]\n"
            f"({meta_text})\n"
            f"{text}"
        )

    return "\n\n".join(formatted_parts)


def retrieve_evidence_bundle(
    query: str,
    top_k: int = TOP_K,
    allowed_collections: list[str] | None = None,
    preferred_doc_ids: list[str] | None = None,
) -> dict[str, Any]:
    parsed_query = parse_query(query)

    hybrid_results = debug_hybrid_retrieval_v2(
        query=query,
        dense_top_k=max(top_k, 5),
        bm25_top_k=max(top_k, 5),
        metadata_top_k=max(top_k, 5),
        final_top_k=top_k,
        max_per_doc=2,
    )

    chunk_results = []
    for item in hybrid_results:
        chunk_results.append({
            "rank": item.get("diverse_rank") or item.get("hybrid_rank_v2"),
            "score": item.get("dense_score"),
            "rerank_score": item.get("dense_rerank_score") or item.get("hybrid_score_v2"),
            "rerank_reasons": item.get("metadata_reasons") or [],
            "chunk_id": item.get("chunk_id"),
            "doc_id": item.get("doc_id"),
            "canonical_doc_id": _canonical_doc_id_from_doc_id(item.get("doc_id")),
            "title": item.get("title"),
            "text": item.get("text", ""),
            "source": item.get("title"),
            "page": item.get("page"),
            "section": item.get("section"),
            "subsection": None,
            "source_type": item.get("source_type"),
            "figure_id": item.get("figure_id"),
            "material_tags": item.get("material_tags", []),
            "parameter_tags": item.get("parameter_tags", []),
            "result_tags": item.get("result_tags", []),
            "cleaning_flags": item.get("cleaning_flags", {}),
            "channels": item.get("channels", []),
            "metadata_score": item.get("metadata_score"),
            "metadata_reasons": item.get("metadata_reasons"),
            "hybrid_score_v2": item.get("hybrid_score_v2"),
        })

    recipe_results = search_recipes(
        query=query,
        allowed_collections=allowed_collections,
        preferred_doc_ids=preferred_doc_ids,
    )

    formatted_chunk_context = format_retrieval_results(chunk_results)
    formatted_recipe_context = format_recipe_results(recipe_results)

    return {
        "query": query,
        "parsed_query": {
            "raw_query": parsed_query.raw_query,
            "normalized_query": parsed_query.normalized_query,
            "question_type": parsed_query.question_type,
            "materials": parsed_query.materials,
            "methods": parsed_query.methods,
            "parameters": parsed_query.parameters,
            "outcomes": parsed_query.outcomes,
            "figure_requested": parsed_query.figure_requested,
            "comparison_requested": parsed_query.comparison_requested,
            "mechanism_requested": parsed_query.mechanism_requested,
            "page_location_requested": parsed_query.page_location_requested,
        },
        "chunk_results": chunk_results,
        "recipe_results": recipe_results,
        "formatted_chunk_context": formatted_chunk_context,
        "formatted_recipe_context": formatted_recipe_context,
    }


def debug_compare_retrieval_channels(
    query: str,
    dense_top_k: int = 5,
    bm25_top_k: int = 5,
) -> dict[str, Any]:
    dense_results = search_similar_chunks(query, top_k=dense_top_k)
    bm25_results = search_bm25_candidates(query, top_k=bm25_top_k)

    simplified_dense = []
    for item in dense_results:
        simplified_dense.append({
            "rank": item.get("rank"),
            "chunk_id": item.get("chunk_id"),
            "doc_id": item.get("doc_id"),
            "title": item.get("title"),
            "page": item.get("page"),
            "section": item.get("section"),
            "source_type": item.get("source_type"),
            "dense_score": item.get("score"),
            "rerank_score": item.get("rerank_score"),
        })

    simplified_bm25 = []
    for idx, item in enumerate(bm25_results, start=1):
        chunk = item["chunk"]
        simplified_bm25.append({
            "rank": idx,
            "chunk_id": chunk.get("chunk_id"),
            "doc_id": chunk.get("doc_id"),
            "title": chunk.get("title"),
            "page": chunk.get("page"),
            "section": chunk.get("section"),
            "source_type": chunk.get("source_type"),
            "bm25_score": item.get("bm25_score"),
        })

    dense_chunk_ids = {item["chunk_id"] for item in simplified_dense}
    bm25_chunk_ids = {item["chunk_id"] for item in simplified_bm25}

    overlap_chunk_ids = sorted(dense_chunk_ids & bm25_chunk_ids)

    return {
        "query": query,
        "dense_results": simplified_dense,
        "bm25_results": simplified_bm25,
        "overlap_chunk_ids": overlap_chunk_ids,
    }

def search_hybrid_candidates(
    query: str,
    dense_top_k: int = 10,
    bm25_top_k: int = 10,
) -> list[dict[str, Any]]:
    dense_results = search_similar_chunks(query, top_k=dense_top_k)
    bm25_results = search_bm25_candidates(query, top_k=bm25_top_k)

    merged: dict[str, dict[str, Any]] = {}

    for item in dense_results:
        chunk_id = item["chunk_id"]
        merged[chunk_id] = {
            "chunk_id": chunk_id,
            "doc_id": item.get("doc_id"),
            "title": item.get("title"),
            "page": item.get("page"),
            "section": item.get("section"),
            "source_type": item.get("source_type"),
            "text": item.get("text"),
            "figure_id": item.get("figure_id"),
            "material_tags": item.get("material_tags", []),
            "parameter_tags": item.get("parameter_tags", []),
            "result_tags": item.get("result_tags", []),
            "cleaning_flags": item.get("cleaning_flags", {}),
            "channels": ["dense"],
            "dense_rank": item.get("rank"),
            "dense_score": item.get("score"),
            "dense_rerank_score": item.get("rerank_score"),
            "bm25_rank": None,
            "bm25_score": None,
        }

    for idx, bm25_item in enumerate(bm25_results, start=1):
        chunk = bm25_item["chunk"]
        chunk_id = chunk.get("chunk_id")

        if chunk_id in merged:
            if "bm25" not in merged[chunk_id]["channels"]:
                merged[chunk_id]["channels"].append("bm25")
            merged[chunk_id]["bm25_rank"] = idx
            merged[chunk_id]["bm25_score"] = bm25_item.get("bm25_score")
        else:
            merged[chunk_id] = {
                "chunk_id": chunk_id,
                "doc_id": chunk.get("doc_id"),
                "title": chunk.get("title"),
                "page": chunk.get("page"),
                "section": chunk.get("section"),
                "source_type": chunk.get("source_type"),
                "text": chunk.get("text"),
                "figure_id": chunk.get("figure_id"),
                "material_tags": chunk.get("material_tags", []),
                "parameter_tags": chunk.get("parameter_tags", []),
                "result_tags": chunk.get("result_tags", []),
                "cleaning_flags": chunk.get("cleaning_flags", {}),
                "channels": ["bm25"],
                "dense_rank": None,
                "dense_score": None,
                "dense_rerank_score": None,
                "bm25_rank": idx,
                "bm25_score": bm25_item.get("bm25_score"),
            }

    hybrid_results = list(merged.values())

    for item in hybrid_results:
        dense_rrf = reciprocal_rank(item.get("dense_rank"))
        bm25_rrf = reciprocal_rank(item.get("bm25_rank"))
        item["hybrid_score"] = dense_rrf + bm25_rrf

    hybrid_results.sort(
        key=lambda item: (
            -item.get("hybrid_score", 0.0),
            -(item.get("dense_rerank_score") or 0.0),
            -(item.get("bm25_score") or 0.0),
        )
    )

    for i, item in enumerate(hybrid_results, start=1):
        item["hybrid_rank"] = i

    return hybrid_results


def search_hybrid_candidates_v2(
    query: str,
    dense_top_k: int = 10,
    bm25_top_k: int = 10,
    metadata_top_k: int = 10,
) -> list[dict[str, Any]]:
    dense_results = search_similar_chunks(query, top_k=dense_top_k)
    bm25_results = search_bm25_candidates(query, top_k=bm25_top_k)
    metadata_results = search_metadata_candidates(query, top_k=metadata_top_k)

    merged: dict[str, dict[str, Any]] = {}

    for item in dense_results:
        chunk_id = item["chunk_id"]
        merged[chunk_id] = {
            "chunk_id": chunk_id,
            "doc_id": item.get("doc_id"),
            "title": item.get("title"),
            "page": item.get("page"),
            "section": item.get("section"),
            "source_type": item.get("source_type"),
            "text": item.get("text"),
            "figure_id": item.get("figure_id"),
            "material_tags": item.get("material_tags", []),
            "parameter_tags": item.get("parameter_tags", []),
            "result_tags": item.get("result_tags", []),
            "cleaning_flags": item.get("cleaning_flags", {}),
            "channels": ["dense"],
            "dense_rank": item.get("rank"),
            "dense_score": item.get("score"),
            "dense_rerank_score": item.get("rerank_score"),
            "bm25_rank": None,
            "bm25_score": None,
            "metadata_rank": None,
            "metadata_score": None,
            "metadata_reasons": None,
        }

    for idx, bm25_item in enumerate(bm25_results, start=1):
        chunk = bm25_item["chunk"]
        chunk_id = chunk.get("chunk_id")

        if chunk_id in merged:
            if "bm25" not in merged[chunk_id]["channels"]:
                merged[chunk_id]["channels"].append("bm25")
            merged[chunk_id]["bm25_rank"] = idx
            merged[chunk_id]["bm25_score"] = bm25_item.get("bm25_score")
        else:
            merged[chunk_id] = {
                "chunk_id": chunk_id,
                "doc_id": chunk.get("doc_id"),
                "title": chunk.get("title"),
                "page": chunk.get("page"),
                "section": chunk.get("section"),
                "source_type": chunk.get("source_type"),
                "text": chunk.get("text"),
                "figure_id": chunk.get("figure_id"),
                "material_tags": chunk.get("material_tags", []),
                "parameter_tags": chunk.get("parameter_tags", []),
                "result_tags": chunk.get("result_tags", []),
                "cleaning_flags": chunk.get("cleaning_flags", {}),
                "channels": ["bm25"],
                "dense_rank": None,
                "dense_score": None,
                "dense_rerank_score": None,
                "bm25_rank": idx,
                "bm25_score": bm25_item.get("bm25_score"),
                "metadata_rank": None,
                "metadata_score": None,
                "metadata_reasons": None,
            }

    for idx, metadata_item in enumerate(metadata_results, start=1):
        chunk = metadata_item["chunk"]
        chunk_id = chunk.get("chunk_id")

        if chunk_id in merged:
            if "metadata" not in merged[chunk_id]["channels"]:
                merged[chunk_id]["channels"].append("metadata")
            merged[chunk_id]["metadata_rank"] = idx
            merged[chunk_id]["metadata_score"] = metadata_item.get("metadata_score")
            merged[chunk_id]["metadata_reasons"] = metadata_item.get("metadata_reasons")

            if not merged[chunk_id].get("figure_id"):
                merged[chunk_id]["figure_id"] = chunk.get("figure_id")
            if not merged[chunk_id].get("material_tags"):
                merged[chunk_id]["material_tags"] = chunk.get("material_tags", [])
            if not merged[chunk_id].get("parameter_tags"):
                merged[chunk_id]["parameter_tags"] = chunk.get("parameter_tags", [])
            if not merged[chunk_id].get("result_tags"):
                merged[chunk_id]["result_tags"] = chunk.get("result_tags", [])
            if not merged[chunk_id].get("cleaning_flags"):
                merged[chunk_id]["cleaning_flags"] = chunk.get("cleaning_flags", {})
        else:
            merged[chunk_id] = {
                "chunk_id": chunk_id,
                "doc_id": chunk.get("doc_id"),
                "title": chunk.get("title"),
                "page": chunk.get("page"),
                "section": chunk.get("section"),
                "source_type": chunk.get("source_type"),
                "text": chunk.get("text"),
                "figure_id": chunk.get("figure_id"),
                "material_tags": chunk.get("material_tags", []),
                "parameter_tags": chunk.get("parameter_tags", []),
                "result_tags": chunk.get("result_tags", []),
                "cleaning_flags": chunk.get("cleaning_flags", {}),
                "channels": ["metadata"],
                "dense_rank": None,
                "dense_score": None,
                "dense_rerank_score": None,
                "bm25_rank": None,
                "bm25_score": None,
                "metadata_rank": idx,
                "metadata_score": metadata_item.get("metadata_score"),
                "metadata_reasons": metadata_item.get("metadata_reasons"),
            }

    hybrid_results = list(merged.values())

    def reciprocal_rank(rank: int | None, k: float = 60.0) -> float:
        if rank is None:
            return 0.0
        return 1.0 / (k + rank)

    for item in hybrid_results:
        dense_rrf = reciprocal_rank(item.get("dense_rank"))
        bm25_rrf = reciprocal_rank(item.get("bm25_rank"))
        metadata_rrf = reciprocal_rank(item.get("metadata_rank"))

        channel_bonus = 0.0
        if len(item["channels"]) >= 2:
            channel_bonus += 0.01
        if len(item["channels"]) == 3:
            channel_bonus += 0.01

        item["hybrid_score_v2"] = dense_rrf + bm25_rrf + metadata_rrf + channel_bonus

    hybrid_results.sort(
        key=lambda item: (
            -item.get("hybrid_score_v2", 0.0),
            -(item.get("metadata_score") or 0.0),
            -(item.get("dense_rerank_score") or 0.0),
            -(item.get("bm25_score") or 0.0),
        )
    )

    for i, item in enumerate(hybrid_results, start=1):
        item["hybrid_rank_v2"] = i

    return hybrid_results



def filter_hybrid_results_for_scientific_queries(
    results: list[dict[str, Any]],
    parsed_query: Any,
) -> list[dict[str, Any]]:
    filtered = []

    for item in results:
        channels = set(item.get("channels") or [])
        metadata_score = item.get("metadata_score") or 0.0
        source_type = item.get("source_type")
        title = (item.get("title") or "").lower()

        # 对参数/事实类问题，纯 dense 且没有 metadata 支撑的结果尽量压掉
        if parsed_query.question_type in {"parameter", "fact", "comparison"}:
            if channels == {"dense"} and metadata_score <= 0:
                continue

        # 对明显偏离 CVD recipe 主题的标题做轻过滤
        noisy_title_terms = [
            "atomic force microscopy",
            "mechgpt",
            "rag evaluation frameworks",
        ]
        if any(term in title for term in noisy_title_terms):
            if metadata_score <= 0:
                continue

        filtered.append(item)

    return filtered


def debug_hybrid_retrieval_v2(
    query: str,
    dense_top_k: int = 10,
    bm25_top_k: int = 10,
    metadata_top_k: int = 10,
    final_top_k: int = 10,
    max_per_doc: int = 2,
) -> list[dict[str, Any]]:
    parsed_query = parse_query(query)

    results = search_hybrid_candidates_v2(
        query=query,
        dense_top_k=dense_top_k,
        bm25_top_k=bm25_top_k,
        metadata_top_k=metadata_top_k,
    )

    filtered_results = filter_hybrid_results_for_scientific_queries(
        results=results,
        parsed_query=parsed_query,
    )

    diverse_results = select_diverse_hybrid_results(
        hybrid_results=filtered_results,
        top_k=final_top_k,
        max_per_doc=max_per_doc,
    )
    return diverse_results

def reciprocal_rank(rank: int | None, k: float = 60.0) -> float:
    if rank is None:
        return 0.0
    return 1.0 / (k + rank)

def select_diverse_hybrid_results(
    hybrid_results: list[dict[str, Any]],
    top_k: int = 8,
    max_per_doc: int = 2,
) -> list[dict[str, Any]]:
    selected = []
    doc_counts: dict[str, int] = {}

    for item in hybrid_results:
        doc_id = item.get("doc_id") or "unknown_doc"
        current_count = doc_counts.get(doc_id, 0)

        if current_count >= max_per_doc:
            continue

        selected.append(item)
        doc_counts[doc_id] = current_count + 1

        if len(selected) >= top_k:
            break

    for i, item in enumerate(selected, start=1):
        item["diverse_rank"] = i

    return selected

def debug_hybrid_retrieval(
    query: str,
    dense_top_k: int = 10,
    bm25_top_k: int = 10,
    final_top_k: int = 10,
    max_per_doc: int = 2,
) -> list[dict[str, Any]]:
    results = search_hybrid_candidates(
        query=query,
        dense_top_k=dense_top_k,
        bm25_top_k=bm25_top_k,
    )
    diverse_results = select_diverse_hybrid_results(
        hybrid_results=results,
        top_k=final_top_k,
        max_per_doc=max_per_doc,
    )
    return diverse_results



if __name__ == "__main__":
    test_query = "Why is copper preferred for graphene growth?"
    parsed = parse_query(test_query)
    print("=== PARSED QUERY ===")
    print(parsed)

    results = search_similar_chunks(test_query, top_k=4)

    print("\n=== RAW RESULTS ===")
    for r in results:
        print(json.dumps(r, ensure_ascii=False, indent=2))

    print("\n=== FORMATTED CONTEXT ===")
    print(format_retrieval_results(results))
