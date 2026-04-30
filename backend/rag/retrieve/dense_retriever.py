from __future__ import annotations

import json

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from backend.rag.config import (
    CHUNKS_FILE,
    FAISS_INDEX_FILE,
    EMBED_MODEL_NAME,
)


_embedding_model = None
_faiss_index = None
_chunks = None


def get_embedding_model() -> SentenceTransformer:
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = SentenceTransformer(EMBED_MODEL_NAME)
    return _embedding_model


def load_chunks() -> list[dict]:
    global _chunks
    if _chunks is None:
        if not CHUNKS_FILE.exists():
            raise FileNotFoundError(f"Chunks file not found: {CHUNKS_FILE}")

        with open(CHUNKS_FILE, "r", encoding="utf-8") as f:
            _chunks = json.load(f)

    return _chunks


def load_faiss_index():
    global _faiss_index
    if _faiss_index is None:
        if not FAISS_INDEX_FILE.exists():
            raise FileNotFoundError(f"FAISS index file not found: {FAISS_INDEX_FILE}")

        _faiss_index = faiss.read_index(str(FAISS_INDEX_FILE))

    return _faiss_index


def embed_query(query: str) -> np.ndarray:
    if not query.strip():
        raise ValueError("Query cannot be empty.")

    model = get_embedding_model()
    embedding = model.encode([query])
    return np.asarray(embedding, dtype="float32")


def search_dense_candidates(
    query: str,
    search_k: int,
) -> tuple[list[dict], np.ndarray, np.ndarray]:
    chunks = load_chunks()
    index = load_faiss_index()
    query_embedding = embed_query(query)

    search_k = min(max(search_k, 1), len(chunks))
    distances, indices = index.search(query_embedding, search_k)

    return chunks, distances, indices
