from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class UserRegister(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class DocumentResponse(BaseModel):
    id: int
    title: str
    file_name: str
    file_type: str
    status: str
    error_message: str | None = None
    page_count: int
    chunk_count: int
    uploaded_by: int
    created_at: datetime

    model_config = {"from_attributes": True}


class CitationItem(BaseModel):
    document_id: int
    doc_title: str
    page_number: int
    chunk_index: int
    snippet: str


class ChatAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    session_id: int | None = None
    document_id: int | None = None
    top_k: int = Field(default=4, ge=1, le=10)


class ChatMessageResponse(BaseModel):
    id: int
    session_id: int
    sender: str
    content: str
    citations: list[CitationItem] | None = None
    latency_ms: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatAskResponse(BaseModel):
    session_id: int
    session_title: str
    answer: str
    citations: list[CitationItem]
    latency_ms: int
    message_id: int


class ChatSessionResponse(BaseModel):
    id: int
    title: str
    user_id: int
    created_at: datetime

    model_config = {"from_attributes": True}