import uuid
from dataclasses import dataclass
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.llm import embed_texts
from app.models import Chunk


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: int
    chunk_index: int
    page: int | None
    text: str
    rrf_score: float = 0.0
    rerank_score: float = 0.0


def _to_retrieved(row: Chunk) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=row.id,
        chunk_index=row.chunk_index,
        page=row.page,
        text=row.text,
    )


def reciprocal_rank_fusion(
    vector_ranked: list[RetrievedChunk],
    keyword_ranked: list[RetrievedChunk],
    *,
    k: int = 60,
    limit: int = 20,
) -> list[RetrievedChunk]:
    """Merge vector and keyword rankings using Reciprocal Rank Fusion."""
    scores: dict[int, float] = {}
    chunks_by_id: dict[int, RetrievedChunk] = {}

    for rank, chunk in enumerate(vector_ranked, start=1):
        chunks_by_id[chunk.chunk_id] = chunk
        scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (k + rank)

    for rank, chunk in enumerate(keyword_ranked, start=1):
        chunks_by_id[chunk.chunk_id] = chunk
        scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (k + rank)

    merged = [
        RetrievedChunk(
            chunk_id=c.chunk_id,
            chunk_index=c.chunk_index,
            page=c.page,
            text=c.text,
            rrf_score=scores[cid],
        )
        for cid, c in chunks_by_id.items()
    ]
    merged.sort(key=lambda c: (-c.rrf_score, c.chunk_index))
    return merged[:limit]


def hybrid_search(db: Session, document_id: uuid.UUID, query: str) -> list[RetrievedChunk]:
    """Run vector + full-text keyword search scoped to one document and fuse via RRF."""
    settings = get_settings()
    query_vec = embed_texts([query])[0]

    vector_rows = (
        db.query(Chunk)
        .filter(Chunk.document_id == document_id, Chunk.embedding.is_not(None))
        .order_by(Chunk.embedding.cosine_distance(query_vec))
        .limit(settings.top_k_vector)
        .all()
    )

    ts_query = func.websearch_to_tsquery("english", query)
    keyword_rows = (
        db.query(Chunk)
        .filter(Chunk.document_id == document_id, Chunk.tsv.op("@@")(ts_query))
        .order_by(func.ts_rank(Chunk.tsv, ts_query).desc())
        .limit(settings.top_k_keyword)
        .all()
    )

    return reciprocal_rank_fusion(
        [_to_retrieved(r) for r in vector_rows],
        [_to_retrieved(r) for r in keyword_rows],
        limit=max(settings.top_k_vector, settings.top_k_keyword),
    )

