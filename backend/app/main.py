import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app.routers import auth_router, chat_router, docs_router

Base.metadata.create_all(bind=engine)

app = FastAPI(title="DocuLens API")

default_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://docu-lens-liart.vercel.app",
]

env_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]

allow_origins = list(dict.fromkeys([o.rstrip("/") for o in default_origins] + env_origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def health_check():
    return {"status": "ok"}


app.include_router(auth_router.router)
app.include_router(docs_router.router)
app.include_router(chat_router.router)