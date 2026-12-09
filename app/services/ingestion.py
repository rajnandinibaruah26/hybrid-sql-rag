from pathlib import Path
import fitz  # PyMuPDF

from app.db.connection import get_admin_conn
from app.services.llm import get_embedding


def chunk_text(text: str, max_words: int = 180, overlap_words: int = 35) -> list[str]:
    words = text.split()
    if not words:
        return []
    chunks = []
    step = max(1, max_words - overlap_words)
    for start in range(0, len(words), step):
        chunk = " ".join(words[start : start + max_words]).strip()
        if chunk:
            chunks.append(chunk)
        if start + max_words >= len(words):
            break
    return chunks


def _to_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


def ingest_pdf(file_path: str) -> int:
    path = Path(file_path)
    doc = fitz.open(path)
    inserted = 0

    with get_admin_conn() as conn:
        with conn.cursor() as cur:
            # Replace prior chunks for the same filename so re-ingestion stays idempotent
            cur.execute("DELETE FROM policy_chunks WHERE source_file = %s", (path.name,))

            for page_idx, page in enumerate(doc, start=1):
                raw_text = page.get_text("text").strip()
                for chunk in chunk_text(raw_text):
                    embedding = get_embedding(chunk)
                    cur.execute(
                        """
                        INSERT INTO policy_chunks (source_file, page_number, content, embedding)
                        VALUES (%s, %s, %s, %s::vector)
                        """,
                        (path.name, page_idx, chunk, _to_pgvector(embedding)),
                    )
                    inserted += 1
        conn.commit()

    doc.close()
    return inserted