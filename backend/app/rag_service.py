from pathlib import Path
import uuid
import chromadb
from google import genai
from pypdf import PdfReader
from app.config import settings

CHROMA_DIR = Path("chroma_db")
COLLECTION_NAME = "doculens_chunks"
EMBEDDING_MODEL = "gemini-embedding-001"
CHAT_MODEL = "gemini-3.5-flash-lite"

_genai_client: genai.Client | None = None
_chroma_collection = None


def get_genai_client() -> genai.Client:
    global _genai_client
    if _genai_client is None:
        _genai_client = genai.Client(api_key=settings.GEMINI_API_KEY)
    return _genai_client


def get_chroma_collection():
    global _chroma_collection
    if _chroma_collection is None:
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        _chroma_collection = client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    return _chroma_collection


def extract_pages(file_path: Path, file_type: str) -> list[tuple[int, str]]:
    if file_type == "pdf":
        reader = PdfReader(str(file_path))
        pages: list[tuple[int, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append((idx, text))
        return pages

    raw_text = file_path.read_text(encoding="utf-8", errors="ignore").strip()
    return [(1, raw_text)] if raw_text else []


def chunk_pages(
    pages: list[tuple[int, str]],
    chunk_size: int = 800,
    overlap: int = 120,
) -> list[dict]:
    chunks: list[dict] = []
    chunk_index = 0
    step = max(1, chunk_size - overlap)

    for page_num, text in pages:
        cleaned = " ".join(text.split())
        start = 0
        while start < len(cleaned):
            piece = cleaned[start : start + chunk_size].strip()
            if piece:
                chunks.append(
                    {
                        "chunk_index": chunk_index,
                        "page_number": page_num,
                        "vector_id": f"chk_{uuid.uuid4().hex}",
                        "content": piece,
                        "char_count": len(piece),
                    }
                )
                chunk_index += 1
            start += step

    return chunks


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    client = get_genai_client()
    embeddings: list[list[float]] = []
    batch_size = 50

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        response = client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=batch,
        )
        for item in response.embeddings:
            embeddings.append(list(item.values))

    return embeddings


def index_chunks_in_chroma(
    document_id: int,
    doc_title: str,
    chunks: list[dict],
    user_id: int | None = None,
) -> None:
    if not chunks:
        return

    vectors = embed_texts([c["content"] for c in chunks])
    collection = get_chroma_collection()

    metadatas = []
    for c in chunks:
        meta = {
            "document_id": document_id,
            "doc_title": doc_title,
            "page_number": c["page_number"],
            "chunk_index": c["chunk_index"],
        }
        if user_id is not None:
            meta["user_id"] = user_id
        metadatas.append(meta)

    collection.upsert(
        ids=[c["vector_id"] for c in chunks],
        embeddings=vectors,
        documents=[c["content"] for c in chunks],
        metadatas=metadatas,
    )


def delete_chunks_from_chroma(vector_ids: list[str]) -> None:
    if not vector_ids:
        return
    collection = get_chroma_collection()
    collection.delete(ids=vector_ids)


def _build_where_filter(
    document_id: int | None = None,
    user_id: int | None = None,
    allowed_document_ids: list[int] | None = None,
) -> dict | None:
    conditions: list[dict] = []

    if document_id is not None:
        conditions.append({"document_id": document_id})
    elif allowed_document_ids is not None:
        if not allowed_document_ids:
            return {"document_id": -1}
        conditions.append({"document_id": {"$in": allowed_document_ids}})

    if user_id is not None:
        conditions.append({"user_id": user_id})

    if not conditions:
        return None
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


def answer_with_rag(
    question: str,
    document_id: int | None = None,
    top_k: int = 4,
    user_id: int | None = None,
    allowed_document_ids: list[int] | None = None,
) -> tuple[str, list[dict]]:
    """Retrieves matching chunks from ChromaDB and generates a grounded answer via Gemini."""
    collection = get_chroma_collection()
    if collection.count() == 0:
        return (
            "No documents have been indexed yet. Please upload a document first.",
            [],
        )

    query_embedding = embed_texts([question])[0]
    where_filter = _build_where_filter(
        document_id=document_id,
        user_id=user_id,
        allowed_document_ids=allowed_document_ids,
    )

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        where=where_filter,
        include=["documents", "metadatas"],
    )

    docs = (results.get("documents") or [[]])[0]
    metas = (results.get("metadatas") or [[]])[0]

    if not docs:
        return (
            "I could not find relevant passages in the selected documents to answer your question.",
            [],
        )

    context_blocks: list[str] = []
    citations: list[dict] = []

    for idx, (chunk_text, meta) in enumerate(zip(docs, metas), start=1):
        meta = meta or {}
        doc_id = int(meta.get("document_id", 0))
        doc_title = str(meta.get("doc_title", "Document"))
        page_num = int(meta.get("page_number", 1))
        chunk_idx = int(meta.get("chunk_index", 0))

        context_blocks.append(
            f"[Source {idx} | Document: {doc_title} (ID: {doc_id}), Page: {page_num}, Chunk: {chunk_idx}]\n{chunk_text}"
        )
        citations.append(
            {
                "document_id": doc_id,
                "doc_title": doc_title,
                "page_number": page_num,
                "chunk_index": chunk_idx,
                "snippet": chunk_text[:220] + ("..." if len(chunk_text) > 220 else ""),
            }
        )

    prompt = (
        "You are DocuLens, a precise document Q&A assistant.\n"
        "Answer the user's question using ONLY the provided context passages below.\n"
        "If the context does not contain enough information, state clearly that the provided documents do not contain that detail.\n"
        "Be concise, accurate, and mention the source document/page when helpful.\n\n"
        "CONTEXT:\n"
        + "\n\n".join(context_blocks)
        + f"\n\nQUESTION:\n{question}"
    )

    client = get_genai_client()
    response = client.models.generate_content(
        model=CHAT_MODEL,
        contents=prompt,
    )
    answer_text = (response.text or "").strip() or "Unable to generate a response."
    return answer_text, citations