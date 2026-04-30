import os
from fastapi import APIRouter, UploadFile, File

from backend.db.document_repo import save_document, list_documents

router = APIRouter()


@router.get("/documents")
def api_list_documents():
    return {"documents": list_documents()}


@router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    os.makedirs("data/uploads", exist_ok=True)

    filepath = os.path.join("data", "uploads", file.filename)

    content = await file.read()
    with open(filepath, "wb") as f:
        f.write(content)

    saved = save_document(file.filename, filepath)
    return {"document": saved}