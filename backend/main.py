from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.api import chat, sessions, documents
from backend.db.database import init_db

app = FastAPI(title="AI Chat System")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()

app.include_router(chat.router, prefix="/api")
app.include_router(sessions.router, prefix="/api")
app.include_router(documents.router, prefix="/api")

app.mount("/static", StaticFiles(directory="frontend/static"), name="static")
app.mount("/pdfs", StaticFiles(directory="data/pdfs"), name="pdfs")


@app.get("/")
def read_index():
    return FileResponse("frontend/index.html")