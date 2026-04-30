import json
import re
from pathlib import Path
from typing import Optional

import faiss
import numpy as np
import PyPDF2
from sentence_transformers import SentenceTransformer

from backend.rag.preprocess.chunker import (
    chunk_blocks,
    clean_line,
    looks_like_footer_or_noise,
    looks_like_section_header,
    looks_like_figure_caption,
    extract_figure_id,
    looks_like_reference_line,
)
from backend.rag.config import (
    RAW_DIR,
    CHUNKS_FILE,
    FAISS_INDEX_FILE,
    EMBED_MODEL_NAME,
    CHUNK_SIZE,
    CHUNK_OVERLAP,
)
from backend.rag.corpus.document_registry import load_documents

def save_json(data, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def clean_page_text(raw_text: str) -> str:
    if not raw_text:
        return ""

    # fix hyphen line breaks
    text = raw_text.replace("-\n", "")
    # preserve line structure for section/caption detection
    text = text.replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def load_pdf_pages(pdf_path: Path) -> list[dict]:
    pages = []

    with open(pdf_path, "rb") as f:
        reader = PyPDF2.PdfReader(f)

        for i, page in enumerate(reader.pages, start=1):
            raw_text = page.extract_text() or ""
            cleaned_text = clean_page_text(raw_text)

            if cleaned_text:
                pages.append({
                    "page": i,
                    "text": cleaned_text,
                })

    return pages


def split_page_into_blocks(page_text: str) -> list[dict]:
    """
    Convert raw page text into structured blocks:
    - title
    - paragraph
    - figure_caption
    - reference
    """
    lines = [clean_line(x) for x in page_text.split("\n")]
    lines = [x for x in lines if x and not looks_like_footer_or_noise(x)]

    blocks = []
    current_lines = []
    current_type = "paragraph"
    current_figure_id = None

    def flush_current():
        nonlocal current_lines, current_type, current_figure_id
        if not current_lines:
            return

        text = " ".join(current_lines).strip()
        if text:
            blocks.append({
                "source_type": current_type,
                "figure_id": current_figure_id,
                "text": text,
            })

        current_lines = []
        current_type = "paragraph"
        current_figure_id = None

    for line in lines:
        low = line.lower()

        # explicit references section title
        if low == "references":
            flush_current()
            blocks.append({
                "source_type": "section_header",
                "figure_id": None,
                "text": line,
            })
            current_type = "reference"
            continue

        # figure caption start
        if looks_like_figure_caption(line):
            flush_current()
            current_type = "figure_caption"
            current_figure_id = extract_figure_id(line)
            current_lines = [line]
            continue

        # section header
        if looks_like_section_header(line):
            flush_current()
            blocks.append({
                "source_type": "section_header",
                "figure_id": None,
                "text": line,
            })
            continue

        # reference line
        if looks_like_reference_line(line):
            flush_current()
            current_type = "reference"
            current_lines = [line]
            continue

        # continue current block
        current_lines.append(line)

    flush_current()
    return blocks


def assign_sections(blocks: list[dict]) -> list[dict]:
    """
    Track current section header and assign it to subsequent blocks.
    """
    current_section: Optional[str] = None
    output = []

    for block in blocks:
        if block["source_type"] == "section_header":
            current_section = block["text"]
            continue

        block["section"] = current_section
        block["subsection"] = None
        output.append(block)

    return output


def build_embeddings(texts: list[str]) -> np.ndarray:
    if not texts:
        raise ValueError("No texts provided for embeddings.")

    model = SentenceTransformer(EMBED_MODEL_NAME)
    embeddings = model.encode(texts, show_progress_bar=True)
    return np.asarray(embeddings, dtype="float32")


def build_faiss_index(embeddings: np.ndarray):
    if embeddings.ndim != 2:
        raise ValueError("Embeddings must be a 2D array.")

    dim = embeddings.shape[1]
    index = faiss.IndexFlatL2(dim)
    index.add(embeddings)
    return index


def save_faiss_index(index, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(output_path))


def ingest_single_document(doc_meta: dict) -> list[dict]:
    doc_id = doc_meta["doc_id"]
    source_name = doc_meta["source"]
    pdf_filename = doc_meta["pdf_filename"]
    title = doc_meta.get("title")

    pdf_path = RAW_DIR / pdf_filename
    if not pdf_path.exists():
        print(f"⚠️ Skip missing PDF: {pdf_path}")
        return []

    print(f"Processing PDF: {pdf_filename}")
    print(f"Using doc_id: {doc_id}")
    print(f"Using source name: {source_name}")

    pages = load_pdf_pages(pdf_path)
    if not pages:
        print(f"⚠️ No text extracted from PDF: {pdf_path}")
        return []

    all_chunks = []

    for page_item in pages:
        page_num = page_item["page"]
        page_text = page_item["text"]

        raw_blocks = split_page_into_blocks(page_text)
        structured_blocks = assign_sections(raw_blocks)

        page_chunks = chunk_blocks(
            blocks=structured_blocks,
            source=source_name,
            doc_id=doc_id,
            title=title,
            page=page_num,
            section=None,      # block-level section already assigned
            subsection=None,
            chunk_size=CHUNK_SIZE,
            overlap=CHUNK_OVERLAP,
        )

        # ensure section value comes from each block
        for idx, chunk in enumerate(page_chunks):
            pass

        all_chunks.extend(page_chunks)

    return all_chunks


def ingest_all_documents() -> None:
    docs = load_documents()
    if not docs:
        print("❌ No documents found in data/processed/documents.json")
        return

    all_chunks = []

    for doc_meta in docs:
        doc_chunks = ingest_single_document(doc_meta)
        all_chunks.extend(doc_chunks)

    if not all_chunks:
        raise ValueError("No chunks generated from any document.")

    save_json(all_chunks, CHUNKS_FILE)
    print(f"Saved chunks to: {CHUNKS_FILE}")

    texts = [chunk["text"] for chunk in all_chunks]
    embeddings = build_embeddings(texts)

    index = build_faiss_index(embeddings)
    save_faiss_index(index, FAISS_INDEX_FILE)
    print(f"Saved FAISS index to: {FAISS_INDEX_FILE}")

    print("✅ Ingestion complete.")


def main() -> None:
    ingest_all_documents()


if __name__ == "__main__":
    main()