from pathlib import Path
import tempfile
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.schemas.query import PolicyCitation, QueryRequest, QueryResponse
from app.services.ingestion import ingest_pdf
from app.services.orchestrator import run_hybrid_query

router = APIRouter(prefix="/api/v1", tags=["assistant"])


@router.post("/query", response_model=QueryResponse)
def query_assistant(req: QueryRequest):
    try:
        result = run_hybrid_query(req.question)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return QueryResponse(
        route=result["route"],
        answer=result["answer"],
        sql_query=result.get("sql_query"),
        sql_rows=result.get("sql_rows", []),
        policy_citations=[PolicyCitation(**c) for c in result.get("policy_citations", [])],
        error=result.get("sql_error"),
    )


@router.post("/ingest")
async def upload_policy_pdf(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    with tempfile.TemporaryDirectory() as tmp_dir:
        dest = Path(tmp_dir) / Path(file.filename).name
        dest.write_bytes(await file.read())
        chunk_count = ingest_pdf(str(dest))

    return {"filename": file.filename, "chunks_indexed": chunk_count}