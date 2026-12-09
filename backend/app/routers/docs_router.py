from pathlib import Path
import shutil
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import Document, DocumentChunk, User
from app.rag_service import (
    chunk_pages,
    delete_chunks_from_chroma,
    extract_pages,
    index_chunks_in_chroma,
)
from app.schemas import DocumentResponse

router = APIRouter(prefix="/documents", tags=["Documents"])
UPLOAD_DIR = Path("uploads")
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}


def _get_user_document_query(db: Session, current_user: User):
    query = db.query(Document)
    if getattr(current_user, "role", None) != "admin":
        query = query.filter(Document.uploaded_by == current_user.id)
    return query


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="File name is missing")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Allowed formats: .pdf, .txt, .md",
        )

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    file_path = UPLOAD_DIR / stored_name

    with file_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    doc = Document(
        title=(title or Path(file.filename).stem).strip(),
        file_name=stored_name,
        file_type=ext.lstrip("."),
        status="processing",
        uploaded_by=current_user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        pages = extract_pages(file_path, doc.file_type)
        if not pages:
            raise ValueError("No readable text could be extracted from the file.")

        chunks = chunk_pages(pages)
        if not chunks:
            raise ValueError("Document text produced zero chunks.")

        index_chunks_in_chroma(
            document_id=doc.id,
            doc_title=doc.title,
            chunks=chunks,
            user_id=current_user.id,
        )

        db_chunks = [
            DocumentChunk(
                document_id=doc.id,
                chunk_index=c["chunk_index"],
                page_number=c["page_number"],
                vector_id=c["vector_id"],
                content=c["content"],
                char_count=c["char_count"],
            )
            for c in chunks
        ]
        db.add_all(db_chunks)

        doc.page_count = len(pages)
        doc.chunk_count = len(db_chunks)
        doc.status = "ready"
        doc.error_message = None
        db.commit()
        db.refresh(doc)
        return doc

    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)
        db.commit()
        db.refresh(doc)
        raise HTTPException(
            status_code=500,
            detail=f"Document ingestion failed: {exc}",
        )


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        _get_user_document_query(db, current_user)
        .order_by(Document.created_at.desc())
        .all()
    )


@router.get("/{doc_id}", response_model=DocumentResponse)
def get_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = _get_user_document_query(db, current_user).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = _get_user_document_query(db, current_user).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    vector_ids = [c.vector_id for c in doc.chunks]
    delete_chunks_from_chroma(vector_ids)

    file_path = UPLOAD_DIR / doc.file_name
    if file_path.exists():
        file_path.unlink()

    db.delete(doc)
    db.commit()
    return None