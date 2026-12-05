from app.services.retrieval import RetrievedChunk, reciprocal_rank_fusion


def _chunk(cid: int, idx: int = 0) -> RetrievedChunk:
    return RetrievedChunk(chunk_id=cid, chunk_index=idx, page=1, text=f"chunk {cid}")


def test_rrf_boosts_overlapping_chunks():
    vec = [_chunk(1, 0), _chunk(2, 1), _chunk(3, 2)]
    kw = [_chunk(3, 2), _chunk(4, 3)]

    fused = reciprocal_rank_fusion(vec, kw, k=60, limit=10)

    # Chunk 3 appears in both lists: 1/(60+3) + 1/(60+1) > single-list rank 1 (1/61)
    assert fused[0].chunk_id == 3
    assert len(fused) == 4
    assert fused[0].rrf_score > fused[1].rrf_score


def test_rrf_respects_limit_and_deterministic_tie_break():
    vec = [_chunk(10, 5), _chunk(20, 2)]
    kw = []

    fused = reciprocal_rank_fusion(vec, kw, k=60, limit=1)

    assert len(fused) == 1
    assert fused[0].chunk_id == 10

