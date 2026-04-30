from backend.db.database import get_connection


def save_document(filename: str, filepath: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO documents (filename, filepath) VALUES (?, ?)",
        (filename, filepath)
    )
    conn.commit()
    doc_id = cur.lastrowid
    conn.close()
    return {
        "id": doc_id,
        "filename": filename,
        "filepath": filepath
    }


def list_documents():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, filename, filepath, uploaded_at
        FROM documents
        ORDER BY uploaded_at DESC
    """)
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]