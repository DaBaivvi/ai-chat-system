#负责前端结构

from typing import Any
import urllib.parse

from backend.rag.corpus.document_registry import get_document_by_doc_id


def build_pdf_url(doc_id: str | None, page: int | None) -> str | None:
    if not doc_id:
        return None

    base = f"/pdfs/{doc_id}.pdf"

    if page is not None:
        return f"{base}#page={page}"
    return base

def format_chunk_evidence_cards(
    results: list[dict[str, Any]],
    max_items: int | None = None,
) -> list[dict[str, Any]]:
    cards = []
    seen = set()

    for item in results:
        key = (
            item.get("doc_id"),
            item.get("page"),
            item.get("chunk_id"),
            item.get("figure_id"),
        )
        if key in seen:
            continue
        seen.add(key)

        text = (item.get("text") or "").strip()
        snippet = text[:320]
        if len(text) > 320:
            snippet += "..."

        source_type = item.get("source_type") or "paragraph"
        channels = item.get("channels") or []

        evidence_kind = []
        if source_type == "figure_caption":
            evidence_kind.append("figure caption")
        elif source_type == "paragraph":
            evidence_kind.append("paragraph")
        else:
            evidence_kind.append(source_type)

        if channels:
            evidence_kind.append(" + ".join(channels))

        card = {
            "doc_id": item.get("doc_id"),
            "title": item.get("title"),
            "source": item.get("source"),
            "page": item.get("page"),
            "section": item.get("section"),
            "figure_id": item.get("figure_id"),
            "source_type": source_type,
            "snippet": snippet,
            "full_text": text,
            "pdf_url": build_pdf_url(item.get("doc_id"), item.get("page")),

            "evidence_kind": evidence_kind,
            "channels": channels,
            "metadata_score": item.get("metadata_score"),
            "hybrid_score": (
                item.get("hybrid_score_v2")
                if item.get("hybrid_score_v2") is not None
                else item.get("hybrid_score")
            ),
            "material_tags": item.get("material_tags", []),
            "parameter_tags": item.get("parameter_tags", []),
            "result_tags": item.get("result_tags", []),
        }

        cards.append(card)

        if max_items is not None and len(cards) >= max_items:
            break

    return cards



def format_recipe_evidence_cards(results: list[dict[str, Any]], max_items: int | None = None) -> list[dict[str, Any]]:
    cards = []
    seen = set()

    for item in results:
        key = (
            item.get("doc_id"),
            item.get("page"),
            item.get("material"),
            item.get("topic"),
            item.get("growth_outcome"),
            item.get("figure_id"),
        )
        if key in seen:
            continue
        seen.add(key)

        snippet_parts = []

        if item.get("material"):
            snippet_parts.append(f"material={item['material']}")
        if item.get("topic"):
            snippet_parts.append(f"topic={item['topic']}")
        if item.get("growth_outcome"):
            snippet_parts.append(f"growth_outcome={item['growth_outcome']}")
        if item.get("precursors"):
            snippet_parts.append(f"precursors={', '.join(item['precursors'])}")
        if item.get("substrate"):
            snippet_parts.append(f"substrate={item['substrate']}")
        if item.get("catalyst"):
            snippet_parts.append(f"catalyst={item['catalyst']}")
        if item.get("mechanism"):
            snippet_parts.append(f"mechanism={item['mechanism']}")

        evidence_text = (item.get("evidence_text") or "").strip()
        if evidence_text:
            trimmed = evidence_text[:220]
            if len(evidence_text) > 220:
                trimmed += "..."
            snippet_parts.append(f"evidence={trimmed}")

            cards.append({
                "doc_id": item.get("doc_id"),
                "title": item.get("title"),
                "source": item.get("source"),
                "page": item.get("page"),
                "section": item.get("section"),
                "figure_id": item.get("figure_id"),
                "snippet": " | ".join(snippet_parts),
                "full_text": item.get("evidence_text") or "",
                "source_type": "structured_recipe",
                "pdf_url": build_pdf_url(item.get("doc_id"), item.get("page")),

                "evidence_kind": ["structured recipe"],
                "material_tags": [item.get("material")] if item.get("material") else [],
                "parameter_tags": [
                    key
                    for key in ["precursor", "substrate", "catalyst", "temperature", "pressure"]
                    if item.get(key) or item.get(f"{key}s")
                ],
                "result_tags": [item.get("growth_outcome")] if item.get("growth_outcome") else [],
            })

        if max_items is not None and len(cards) >= max_items:
            break

    return cards


def format_all_evidence_cards(
    text_results: list[dict[str, Any]],
    recipe_results: list[dict[str, Any]],
    max_text_items: int = 3,
    max_recipe_items: int = 2,
) -> list[dict[str, Any]]:
    recipe_cards = format_recipe_evidence_cards(recipe_results, max_items=max_recipe_items)
    text_cards = format_chunk_evidence_cards(text_results, max_items=max_text_items)
    return recipe_cards + text_cards