from app.db.connection import get_readonly_conn
from app.services.llm import get_embedding


def _to_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


def search_policy_docs(query: str, top_k: int = 4) -> list[dict]:
    vec_literal = _to_pgvector(get_embedding(query))

    sql = """
    WITH semantic AS (
        SELECT chunk_id,
               ROW_NUMBER() OVER (ORDER BY embedding <=> %s::vector) AS rank
        FROM policy_chunks
        ORDER BY embedding <=> %s::vector
        LIMIT 20
    ),
    keyword AS (
        SELECT chunk_id,
               ROW_NUMBER() OVER (
                   ORDER BY ts_rank_cd(tsv, plainto_tsquery('english', %s)) DESC
               ) AS rank
        FROM policy_chunks
        WHERE tsv @@ plainto_tsquery('english', %s)
        LIMIT 20
    ),
    fused AS (
        SELECT COALESCE(s.chunk_id, k.chunk_id) AS chunk_id,
               COALESCE(1.0 / (60 + s.rank), 0.0)
               + COALESCE(1.0 / (60 + k.rank), 0.0) AS rrf_score
        FROM semantic s
        FULL OUTER JOIN keyword k ON s.chunk_id = k.chunk_id
    )
    SELECT p.source_file, p.page_number, p.content, ROUND(f.rrf_score::numeric, 5) AS score
    FROM fused f
    JOIN policy_chunks p ON p.chunk_id = f.chunk_id
    ORDER BY f.rrf_score DESC
    LIMIT %s;
    """

    with get_readonly_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (vec_literal, vec_literal, query, query, top_k))
            rows = cur.fetchall()

    return [
        {
            "source_file": r["source_file"],
            "page_number": r["page_number"],
            "excerpt": r["content"],
            "score": float(r["score"]),
        }
        for r in rows
    ]