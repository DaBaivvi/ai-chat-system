import re

from backend.db.database import get_connection


SYSTEM_PROMPT = "You are a professional and concise AI assistant."

# 兼容旧数据，默认标题里保留中英文两种
DEFAULT_SESSION_TITLES = {"新对话", "New Chat", "New chat"}

MAX_AUTO_TITLE_LENGTH = 24

# 当前消息可直接判断语言的最小字符数
MIN_DIRECT_LANGUAGE_CHARS = 6

# 兜底默认标题：英文
FALLBACK_DEFAULT_TITLE = "New Chat"


def _count_chinese_chars(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text or ""))


def _count_english_chars(text: str) -> int:
    return len(re.findall(r"[A-Za-z]", text or ""))


def _get_default_title_by_language(lang: str | None) -> str:
    if lang == "zh":
        return "新对话"
    return FALLBACK_DEFAULT_TITLE


def _detect_language_from_text(text: str) -> str | None:
    """
    根据单段文本判断语言：
    - 中文多于英文 -> zh
    - 英文多于中文 -> en
    - 太短或无法判断 -> None
    """
    chinese_count = _count_chinese_chars(text)
    english_count = _count_english_chars(text)
    total_letters = chinese_count + english_count

    if total_letters < MIN_DIRECT_LANGUAGE_CHARS:
        return None

    if chinese_count > english_count:
        return "zh"

    if english_count > chinese_count:
        return "en"

    return None


def _detect_session_language(session_id: str) -> str:
    """
    当前消息太短时，回看前 3 条 user message 的语言倾向。
    判不出来时，默认英文。
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT content
        FROM messages
        WHERE session_id = ? AND role = 'user'
        ORDER BY id ASC
        LIMIT 3
        """,
        (session_id,)
    )
    rows = cur.fetchall()
    conn.close()

    combined_text = " ".join((row["content"] or "") for row in rows)
    return _detect_language_from_text(combined_text) or "en"


def _normalize_title_from_message(user_message: str, lang: str | None = None) -> str:
    text = (user_message or "").strip()
    resolved_lang = lang or _detect_language_from_text(text) or "en"

    if not text:
        return _get_default_title_by_language(resolved_lang)

    text = " ".join(text.split())
    text = text.replace("\n", " ")

    for prefix in ["###", "##", "#", "1.", "2.", "3.", "-", "*", "`"]:
        if text.startswith(prefix):
            text = text[len(prefix):].strip()

    if len(text) > MAX_AUTO_TITLE_LENGTH:
        text = text[:MAX_AUTO_TITLE_LENGTH].rstrip()

    return text or _get_default_title_by_language(resolved_lang)


def ensure_session(session_id: str, title: str | None = None):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT id FROM sessions WHERE id = ?", (session_id,))
    row = cur.fetchone()

    if not row:
        cur.execute(
            "INSERT INTO sessions (id, title, is_manual_title) VALUES (?, ?, ?)",
            (session_id, title or FALLBACK_DEFAULT_TITLE, 0)
        )
        cur.execute(
            "INSERT INTO messages (session_id, role, content, meta_json) VALUES (?, ?, ?, ?)",
            (session_id, "system", SYSTEM_PROMPT, None)
        )
        conn.commit()

    conn.close()


def create_session(session_id: str, title: str = FALLBACK_DEFAULT_TITLE):
    ensure_session(session_id, title)
    return {"session_id": session_id, "title": title}


def list_sessions():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT s.id, s.title, s.created_at, s.is_manual_title
        FROM sessions s
        ORDER BY s.created_at DESC
    """)
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_session_messages(session_id: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT role, content, meta_json, created_at
        FROM messages
        WHERE session_id = ?
        ORDER BY id ASC
    """, (session_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def add_message(session_id: str, role: str, content: str, meta_json: str | None = None):
    ensure_session(session_id)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO messages (session_id, role, content, meta_json) VALUES (?, ?, ?, ?)",
        (session_id, role, content, meta_json)
    )
    conn.commit()
    conn.close()


def delete_session(session_id: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
    cur.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    conn.commit()
    conn.close()


def rename_session(session_id: str, title: str):
    normalized_title = " ".join((title or "").split()).strip()
    if not normalized_title:
        raise ValueError("Title cannot be empty")

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE sessions SET title = ?, is_manual_title = 1 WHERE id = ?",
        (normalized_title, session_id)
    )
    conn.commit()
    conn.close()

    return {"session_id": session_id, "title": normalized_title}


def update_session_title_if_needed(session_id: str, user_message: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT title, is_manual_title FROM sessions WHERE id = ?",
        (session_id,)
    )
    row = cur.fetchone()
    conn.close()

    if not row:
        return

    if row["is_manual_title"]:
        return

    if row["title"] not in DEFAULT_SESSION_TITLES:
        return

    # 规则 1：优先看当前消息
    direct_lang = _detect_language_from_text(user_message)

    # 规则 2：当前消息太短时，看前 3 条 user message
    resolved_lang = direct_lang or _detect_session_language(session_id)

    # 规则 3：还不确定则默认英文（已在函数内部兜底）
    title = _normalize_title_from_message(user_message, resolved_lang)

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE sessions SET title = ? WHERE id = ?",
        (title, session_id)
    )
    conn.commit()
    conn.close()