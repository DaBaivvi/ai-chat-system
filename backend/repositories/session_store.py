sessions = {}


def get_session(session_id: str):
    if session_id not in sessions:
        sessions[session_id] = [
            {"role": "system", "content": "你是一个专业、简洁的AI助手"}
        ]
    return sessions[session_id]


def add_message(session_id: str, role: str, content: str):
    session = get_session(session_id)
    session.append({
        "role": role,
        "content": content
    })