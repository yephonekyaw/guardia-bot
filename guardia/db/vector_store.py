"""
ChromaDB-backed vector store using Google AI Studio text-embedding-004 embeddings.

Each user gets a dedicated ChromaDB collection (user_{telegram_id}),
ensuring complete per-user data isolation.

Data persists in data/chroma/ across restarts.
"""

import logging
from pathlib import Path
from typing import Any

import chromadb
from google import genai
from google.genai import types as genai_types
from chromadb import Collection
from chromadb.api import ClientAPI

from guardia.config import settings

# Instantiate client once at module load time
_genai_client = genai.Client(api_key=settings.google_api_key)

logger = logging.getLogger(__name__)

# chromadb.PersistentClient is a factory function returning ClientAPI, not a class.
_chroma_client: ClientAPI | None = None


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

def get_chroma_client() -> ClientAPI:
    global _chroma_client
    if _chroma_client is None:
        Path(settings.chroma_path).mkdir(parents=True, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=settings.chroma_path)
    return _chroma_client


# ---------------------------------------------------------------------------
# Embedding helper
# ---------------------------------------------------------------------------

def _embed_texts(texts: list[str]) -> list[list[float]]:
    """Call Google AI Studio gemini-embedding-001 for each text."""
    all_embeddings: list[list[float]] = []
    for text in texts:
        result = _genai_client.models.embed_content(
            model=settings.embedding_model,
            contents=text,
            config=genai_types.EmbedContentConfig(output_dimensionality=768),
        )
        if not result.embeddings:
            raise ValueError(f"No embeddings returned for: {text[:50]!r}")
        values = result.embeddings[0].values
        if values is None:
            raise ValueError(f"Empty embedding values returned for: {text[:50]!r}")
        all_embeddings.append(values)
    return all_embeddings


# ---------------------------------------------------------------------------
# Per-user collection
# ---------------------------------------------------------------------------

def get_user_collection(telegram_id: int) -> Collection:
    client = get_chroma_client()
    return client.get_or_create_collection(
        name=f"user_{telegram_id}",
        metadata={"hnsw:space": "cosine"},
    )


# ---------------------------------------------------------------------------
# Write
# ---------------------------------------------------------------------------

def add_document_chunks(
    telegram_id: int,
    document_id: int,
    chunks: list[str],
) -> None:
    if not chunks:
        return

    embeddings = _embed_texts(chunks)
    collection = get_user_collection(telegram_id)

    ids = [f"doc_{document_id}_chunk_{i}" for i in range(len(chunks))]

    # Widen value type to satisfy ChromaDB's Metadata = Mapping[str, str|int|float|bool|...]
    metadatas: list[dict[str, str | int | float | bool]] = [
        {"document_id": document_id, "chunk_index": i}
        for i in range(len(chunks))
    ]

    # Cast embeddings: list[list[float]] is valid at runtime but list invariance
    # prevents direct assignment to OneOrMany[Embedding].
    collection.add(
        ids=ids,
        embeddings=embeddings,  # type: ignore[arg-type]
        documents=chunks,
        metadatas=metadatas,  # type: ignore[arg-type]
    )
    logger.info(
        f"Stored {len(chunks)} chunks in ChromaDB for user {telegram_id}, doc {document_id}"
    )


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

def delete_user_collection(telegram_id: int) -> None:
    """Permanently delete the ChromaDB collection for this user."""
    client = get_chroma_client()
    collection_name = f"user_{telegram_id}"
    try:
        client.delete_collection(collection_name)
        logger.info(f"Deleted ChromaDB collection {collection_name}")
    except Exception:
        # Collection may not exist yet — that's fine
        pass


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def search_documents(
    telegram_id: int,
    query: str,
    n_results: int = 5,
) -> list[str]:
    """Return the top-n most similar chunks to `query` for this user."""
    try:
        collection = get_user_collection(telegram_id)

        if collection.count() == 0:
            return []

        query_embedding = _embed_texts([query])[0]
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=min(n_results, collection.count()),
        )

        # results["documents"] is Optional[List[List[Document]]] in chromadb's types.
        docs = results.get("documents") or [[]]
        return docs[0]

    except Exception as e:
        logger.error(f"ChromaDB search failed for user {telegram_id}: {e}")
        return []
