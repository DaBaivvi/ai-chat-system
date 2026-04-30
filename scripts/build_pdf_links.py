# scripts/build_pdf_links.py

import shutil
from pathlib import Path
from backend.rag.corpus.document_registry import load_documents

RAW_DIR = Path("data/raw")
PDF_DIR = Path("data/pdfs")

PDF_DIR.mkdir(parents=True, exist_ok=True)

docs = load_documents()

for doc in docs:
    src = RAW_DIR / doc["pdf_filename"]
    dst = PDF_DIR / f"{doc['doc_id']}.pdf"

    if not src.exists():
        print(f"Missing: {src}")
        continue

    if not dst.exists():
        shutil.copyfile(src, dst)
        print(f"Copied: {dst.name}")

print("✅ Done")