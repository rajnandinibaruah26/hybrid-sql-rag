from pathlib import Path
from docling.chunking import HierarchicalChunker
from docling.document_converter import DocumentConverter
from langfuse import observe

from app.db.connection import get_admin_conn
from app.services.llm import get_embedding

_converter: DocumentConverter | None = None
_chunker: HierarchicalChunker | None = None


def _get_converter() -> DocumentConverter:
    global _converter
    if _converter is None:
        _converter = DocumentConverter()
    return _converter


def _get_chunker() -> HierarchicalChunker:
    global _chunker
    if _chunker is None:
        _chunker = HierarchicalChunker()
    return _chunker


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


def _extract_page_number(chunk) -> int:
    pages = [
        prov.page_no
        for item in getattr(chunk.meta, "doc_items", [])
        for prov in getattr(item, "prov", [])
        if hasattr(prov, "page_no") and prov.page_no is not None
    ]
    return min(pages) if pages else 1


@observe(name="docling-parse-markdown")
def parse_document_markdown(file_path: str | Path) -> str:
    """Convert a PDF or receipt image into structured Markdown using Docling."""
    result = _get_converter().convert(Path(file_path))
    return result.document.export_to_markdown().strip()


@observe(name="docling-ingest-pdf")
def ingest_pdf(file_path: str) -> int:
    path = Path(file_path)
    result = _get_converter().convert(path)
    chunker = _get_chunker()
    inserted = 0

    with get_admin_conn() as conn:
        with conn.cursor() as cur:
            # Replace prior chunks for the same filename so re-ingestion stays idempotent
            cur.execute("DELETE FROM policy_chunks WHERE source_file = %s", (path.name,))

            for doc_chunk in chunker.chunk(dl_doc=result.document):
                contextualized = chunker.contextualize(chunk=doc_chunk).strip()
                if not contextualized:
                    continue

                page_no = _extract_page_number(doc_chunk)
                # Split oversized sections while keeping Docling headings & table structure intact
                sub_chunks = (
                    chunk_text(contextualized, max_words=220, overlap_words=35)
                    if len(contextualized.split()) > 220
                    else [contextualized]
                )

                for chunk in sub_chunks:
                    embedding = get_embedding(chunk)
                    cur.execute(
                        """
                        INSERT INTO policy_chunks (source_file, page_number, content, embedding)
                        VALUES (%s, %s, %s, %s::vector)
                        """,
                        (path.name, page_no, chunk, _to_pgvector(embedding)),
                    )
                    inserted += 1
        conn.commit()

    return inserted