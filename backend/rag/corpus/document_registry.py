import json
from pathlib import Path
from typing import Optional

DOCUMENTS_FILE = Path("data/processed/documents.json")

_documents_cache = None


def load_documents() -> list[dict]:
    global _documents_cache

    if _documents_cache is None:
        if not DOCUMENTS_FILE.exists():
            return []

        try:
            text = DOCUMENTS_FILE.read_text(encoding="utf-8").strip()
            if not text:
                _documents_cache = []
            else:
                _documents_cache = json.loads(text)
        except json.JSONDecodeError:
            _documents_cache = []

    return _documents_cache


def refresh_documents_cache() -> None:
    global _documents_cache
    _documents_cache = None


def get_document_by_doc_id(doc_id: str) -> Optional[dict]:
    docs = load_documents()
    for doc in docs:
        if doc.get("doc_id") == doc_id:
            return doc
    return None


def get_document_by_any_id(doc_id: str) -> Optional[dict]:
    docs = load_documents()
    for doc in docs:
        if doc.get("doc_id") == doc_id:
            return doc
        if doc.get("canonical_doc_id") == doc_id:
            return doc
    return None


def get_document_by_source(source: str) -> Optional[dict]:
    docs = load_documents()
    for doc in docs:
        if doc.get("source") == source:
            return doc
    return None


def get_document_by_title_key(title_key: str) -> Optional[dict]:
    docs = load_documents()
    for doc in docs:
        if doc.get("title_key") == title_key:
            return doc
    return None


def get_canonical_doc_id(doc: dict) -> str | None:
    if not doc:
        return None
    return doc.get("canonical_doc_id") or doc.get("doc_id")


def get_documents_by_canonical_doc_id(canonical_doc_id: str) -> list[dict]:
    docs = load_documents()
    return [
        doc for doc in docs
        if (doc.get("canonical_doc_id") or doc.get("doc_id")) == canonical_doc_id
    ]


def list_documents_by_collection(collection: str) -> list[dict]:
    docs = load_documents()
    return [doc for doc in docs if doc.get("collection") == collection]


def save_documents(docs: list[dict]) -> None:
    DOCUMENTS_FILE.parent.mkdir(parents=True, exist_ok=True)

    docs_sorted = sorted(
        docs,
        key=lambda d: (
            d.get("collection") or "",
            d.get("year") or 0,
            d.get("source") or "",
            d.get("title") or "",
        ),
    )

    with open(DOCUMENTS_FILE, "w", encoding="utf-8") as f:
        json.dump(docs_sorted, f, ensure_ascii=False, indent=2)

    refresh_documents_cache()


def upsert_document(new_doc: dict) -> None:
    docs = load_documents()

    for i, doc in enumerate(docs):
        if doc.get("doc_id") == new_doc["doc_id"]:
            docs[i] = new_doc
            save_documents(docs)
            return

    docs.append(new_doc)
    save_documents(docs)


def find_possible_duplicates() -> list[tuple[dict, dict]]:
    """
    Simple duplicate detector:
    same year + same title_key, but different doc_id.
    """
    docs = load_documents()
    pairs = []

    for i in range(len(docs)):
        for j in range(i + 1, len(docs)):
            a = docs[i]
            b = docs[j]

            if (
                a.get("doc_id") != b.get("doc_id")
                and a.get("year") == b.get("year")
                and a.get("title_key")
                and a.get("title_key") == b.get("title_key")
            ):
                pairs.append((a, b))

    return pairs


def get_doc_ids_by_collection(collections: list[str] | None) -> set[str]:
    docs = load_documents()

    if not collections:
        return {doc.get("doc_id") for doc in docs if doc.get("doc_id")}

    allowed = set(collections)
    return {
        doc.get("doc_id")
        for doc in docs
        if doc.get("doc_id") and doc.get("collection") in allowed
    }


def get_canonical_doc_ids_by_collection(collections: list[str] | None) -> set[str]:
    docs = load_documents()

    if not collections:
        return {
            doc.get("canonical_doc_id") or doc.get("doc_id")
            for doc in docs
            if doc.get("doc_id")
        }

    allowed = set(collections)
    return {
        doc.get("canonical_doc_id") or doc.get("doc_id")
        for doc in docs
        if doc.get("doc_id") and doc.get("collection") in allowed
    }