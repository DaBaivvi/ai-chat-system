from fastapi import APIRouter
from fastapi.responses import StreamingResponse, JSONResponse

from backend.models.schemas import ChatRequest
from backend.services.chat_service import generate_reply_stream, generate_reply_json

router = APIRouter(tags=["chat"])


@router.post("/chat")
def chat_endpoint(request: ChatRequest):
    try:
        generator = generate_reply_stream(
            session_id=request.session_id,
            user_message=request.message,
        )
        return StreamingResponse(
            generator,
            media_type="text/plain; charset=utf-8",
        )
    except Exception as e:
        def error_stream():
            yield f"[ERROR] {str(e)}"

        return StreamingResponse(
            error_stream(),
            media_type="text/plain; charset=utf-8",
        )


@router.post("/chat_json")
def chat_json_endpoint(request: ChatRequest):
    try:
        result = generate_reply_json(
            session_id=request.session_id,
            user_message=request.message,
        )
        return JSONResponse(result)
    except Exception as e:
        return JSONResponse(
            {"error": str(e)},
            status_code=500,
        )