from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from backend.rag.retrieve.dense_retriever import load_chunks


_bm25 = None
_bm25_chunks = None
_bm25_tokenized_corpus = None


def simple_tokenize(text: str) -> list[str]:
    text = text.lower().strip()
    tokens = re.findall(r"[a-z0-9\-\._]+", text)
    return tokens


def chunk_to_bm25_text(chunk: dict) -> str:
    parts = []

    title = chunk.get("title")
    section = chunk.get("section")
    subsection = chunk.get("subsection")
    text = chunk.get("text")
    source_type = chunk.get("source_type")

    if title:
        parts.append(title)
    if section:
        parts.append(section)
    if subsection:
        parts.append(subsection)
    if source_type:
        parts.append(source_type)
    if text:
        parts.append(text)

    material_tags = chunk.get("material_tags") or []
    parameter_tags = chunk.get("parameter_tags") or []
    result_tags = chunk.get("result_tags") or []

    parts.extend(material_tags)
    parts.extend(parameter_tags)
    parts.extend(result_tags)

    return " ".join(parts)


def build_bm25():
    global _bm25, _bm25_chunks, _bm25_tokenized_corpus

    chunks = load_chunks()
    corpus_texts = [chunk_to_bm25_text(chunk) for chunk in chunks]
    tokenized_corpus = [simple_tokenize(text) for text in corpus_texts]

    _bm25 = BM25Okapi(tokenized_corpus)
    _bm25_chunks = chunks
    _bm25_tokenized_corpus = tokenized_corpus

    return _bm25


def get_bm25():
    global _bm25
    if _bm25 is None:
        build_bm25()
    return _bm25


def get_bm25_chunks() -> list[dict]:
    global _bm25_chunks
    if _bm25_chunks is None:
        build_bm25()
    return _bm25_chunks


def search_bm25_candidates(
    query: str,
    top_k: int = 20,
) -> list[dict]:
    bm25 = get_bm25()
    chunks = get_bm25_chunks()

    query_tokens = simple_tokenize(query)
    if not query_tokens:
        return []

    scores = bm25.get_scores(query_tokens)

    scored = []
    for idx, score in enumerate(scores):
        scored.append({
            "chunk": chunks[idx],
            "bm25_score": float(score),
        })

    scored.sort(key=lambda item: item["bm25_score"], reverse=True)

    return scored[:top_k]
