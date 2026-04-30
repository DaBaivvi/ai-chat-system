from pydantic import BaseModel


class ChatRequest(BaseModel):
    session_id: str
    message: str


class SessionCreateRequest(BaseModel):
    session_id: str
    title: str = "New Chat"


class SessionRenameRequest(BaseModel):
    title: str