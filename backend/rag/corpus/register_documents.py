from backend.rag.config import RAW_DIR
from backend.rag.corpus.document_registry import load_documents, upsert_document
from backend.rag.corpus.document_utils import build_document_record


def register_all_documents():
    pdf_files = list(RAW_DIR.glob("*.pdf"))

    if not pdf_files:
        print("❌ No PDF files found in data/raw/")
        return

    existing_docs = load_documents()
    existing_ids = {doc["doc_id"] for doc in existing_docs if doc.get("doc_id")}
    existing_title_keys = {
        (doc.get("year"), doc.get("title_key"))
        for doc in existing_docs
        if doc.get("title_key")
    }

    new_count = 0
    skipped_count = 0

    for pdf_path in pdf_files:
        record = build_document_record(pdf_path)

        record_id = record.get("doc_id")
        record_key = (record.get("year"), record.get("title_key"))

        if record_id in existing_ids or record_key in existing_title_keys:
            skipped_count += 1
            print(f"⏭ Skipped duplicate: {pdf_path.name}")
            continue

        upsert_document(record)
        existing_ids.add(record_id)
        existing_title_keys.add(record_key)
        new_count += 1

        print(f"✅ Registered: {record['doc_id']}")

    print(f"\n🎉 Done. {new_count} new documents added, {skipped_count} skipped.")
    

if __name__ == "__main__":
    register_all_documents()