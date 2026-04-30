import os
import sqlite3

DB_PATH = os.path.join("data", "chat.db")


def get_connection():
    os.makedirs("data", exist_ok=True)

    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row

    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        meta_json TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT NOT NULL,
        filepath TEXT NOT NULL,
        uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 兼容旧数据库：如果 messages 表已存在但没有 meta_json，则补一列
    cur.execute("PRAGMA table_info(messages)")
    message_columns = [row["name"] for row in cur.fetchall()]
    if "meta_json" not in message_columns:
        cur.execute("ALTER TABLE messages ADD COLUMN meta_json TEXT")

    # 兼容旧数据库：为 sessions 增加手动重命名标记
    cur.execute("PRAGMA table_info(sessions)")
    session_columns = [row["name"] for row in cur.fetchall()]
    if "is_manual_title" not in session_columns:
        cur.execute(
            "ALTER TABLE sessions ADD COLUMN is_manual_title INTEGER NOT NULL DEFAULT 0"
        )

    conn.commit()
    conn.close()