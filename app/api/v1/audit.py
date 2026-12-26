from pathlib import Path
import tempfile
from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from app.db.connection import get_admin_conn
from app.schemas.audit import ReceiptAuditResponse
from app.services.receipt_auditor import audit_receipt_file

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}

router = APIRouter(prefix="/api/v1", tags=["receipt-audit"])


@router.post("/audit-receipt", response_model=ReceiptAuditResponse)
async def audit_receipt(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    safe_name = Path(file.filename).name
    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            dest = Path(tmp_dir) / safe_name
            dest.write_bytes(await file.read())
            return audit_receipt_file(dest, original_filename=safe_name)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/audits")
def list_receipt_audits(limit: int = Query(default=20, ge=1, le=100)):
    with get_admin_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, filename, vendor, receipt_date, total_amount, currency,
                       category, employee_name, status, policy_violations,
                       audit_summary, langfuse_trace_id, created_at
                FROM receipt_audits
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (limit,),
            )
            cols = [desc[0] for desc in cur.description]
            rows = [
                dict(row) if isinstance(row, dict) else dict(zip(cols, row))
                for row in cur.fetchall()
            ]
    return {"count": len(rows), "audits": rows}