from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app import models  # noqa: F401
from app.database import Base, engine
from app.routers import auth_router, chat_router, docs_router

Base.metadata.create_all(bind=engine)

app = FastAPI(title="DocuLens API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(docs_router.router)
app.include_router(chat_router.router)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "DocuLens"}