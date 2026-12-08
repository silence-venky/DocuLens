# DocuLens

Grounded RAG document Q&A assistant with JWT authentication, role-based access (`admin` / `user`), document ingestion (`PDF`, `TXT`, `MD`), ChromaDB vector search, MySQL metadata/history storage, citations, and latency telemetry.

## Tech Stack
- **Backend:** FastAPI, SQLAlchemy, PyMySQL, ChromaDB, Google GenAI SDK (`gemini-3.5-flash-lite`, `gemini-embedding-001`)
- **Database:** MySQL
- **Frontend:** React, Vite

## Local Setup

### Backend
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload