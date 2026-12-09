import time
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import ChatMessage, ChatSession, Document, User
from app.rag_service import answer_with_rag
from app.schemas import (
    ChatAskRequest,
    ChatAskResponse,
    ChatMessageResponse,
    ChatSessionResponse,
)

router = APIRouter(prefix="/chat", tags=["RAG Chat & Telemetry"])


def _user_documents_query(db: Session, current_user: User):
    query = db.query(Document)
    if getattr(current_user, "role", None) != "admin":
        query = query.filter(Document.uploaded_by == current_user.id)
    return query


@router.post("/ask", response_model=ChatAskResponse)
def ask_question(
    payload: ChatAskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.document_id is not None:
        doc = (
            _user_documents_query(db, current_user)
            .filter(Document.id == payload.document_id)
            .first()
        )
        if not doc:
            raise HTTPException(status_code=404, detail="Target document not found")

    if payload.session_id is not None:
        session = (
            db.query(ChatSession)
            .filter(
                ChatSession.id == payload.session_id,
                ChatSession.user_id == current_user.id,
            )
            .first()
        )
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found")
    else:
        title = payload.question.strip()[:60] or "New Conversation"
        session = ChatSession(title=title, user_id=current_user.id)
        db.add(session)
        db.commit()
        db.refresh(session)

    user_msg = ChatMessage(
        session_id=session.id,
        sender="user",
        content=payload.question.strip(),
    )
    db.add(user_msg)
    db.commit()

    allowed_doc_ids = None
    if getattr(current_user, "role", None) != "admin":
        allowed_doc_ids = [
            row[0]
            for row in _user_documents_query(db, current_user)
            .with_entities(Document.id)
            .all()
        ]

    start_time = time.perf_counter()
    answer_text, citations = answer_with_rag(
        question=payload.question.strip(),
        document_id=payload.document_id,
        top_k=payload.top_k,
        user_id=current_user.id,
        allowed_document_ids=allowed_doc_ids,
    )
    latency_ms = int((time.perf_counter() - start_time) * 1000)

    assistant_msg = ChatMessage(
        session_id=session.id,
        sender="assistant",
        content=answer_text,
        citations=citations,
        latency_ms=latency_ms,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    return ChatAskResponse(
        session_id=session.id,
        session_title=session.title,
        answer=answer_text,
        citations=citations,
        latency_ms=latency_ms,
        message_id=assistant_msg.id,
    )


@router.get("/sessions", response_model=list[ChatSessionResponse])
def list_sessions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(ChatSession)
        .filter(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.created_at.desc())
        .all()
    )


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageResponse])
def get_session_messages(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session = (
        db.query(ChatSession)
        .filter(
            ChatSession.id == session_id,
            ChatSession.user_id == current_user.id,
        )
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")

    return (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .all()
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session = (
        db.query(ChatSession)
        .filter(
            ChatSession.id == session_id,
            ChatSession.user_id == current_user.id,
        )
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")

    db.delete(session)
    db.commit()
    return None