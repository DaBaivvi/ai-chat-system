from fastapi import APIRouter, HTTPException

from backend.db.chat_repo import (
    create_session,
    list_sessions,
    get_session_messages,
    delete_session,
    rename_session,
)
from backend.models.schemas import SessionCreateRequest, SessionRenameRequest

router = APIRouter()


@router.get("/sessions")
def api_list_sessions():
    return {"sessions": list_sessions()}


@router.post("/sessions")
def api_create_session(request: SessionCreateRequest):
    return create_session(request.session_id, request.title)


@router.get("/sessions/{session_id}")
def api_get_session_messages(session_id: str):
    return {"messages": get_session_messages(session_id)}


@router.put("/sessions/{session_id}")
def api_rename_session(session_id: str, request: SessionRenameRequest):
    try:
        return rename_session(session_id, request.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/sessions/{session_id}")
def api_delete_session(session_id: str):
    delete_session(session_id)
    return {"success": True}