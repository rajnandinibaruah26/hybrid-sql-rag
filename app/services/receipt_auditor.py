import json
from pathlib import Path
from typing import Any

from langfuse import observe, propagate_attributes

from app.db.connection import get_admin_conn
from app.schemas.audit import ExtractedReceipt, PolicyViolation, ReceiptAuditResponse
from app.services.doc_retriever import search_policy_docs
from app.services.ingestion import parse_document_markdown
from app.services.llm import chat_json
from app.services.telemetry import get_langfuse_client

EXTRACTION_PROMPT = """
Extract structured fields from this receipt/invoice Markdown and return ONLY valid JSON:
{
  "vendor": string | null,
  "receipt_date": "YYYY-MM-DD" | null,
  "total_amount": number | null,
  "currency": "USD" (or 3-letter ISO code),
  "category": "Meals" | "Travel" | "Lodging" | "Software" | "Office Supplies" | "Other" | null,
  "employee_name": string | null,
  "line_items": [{"description": string, "amount": number | null}]
}
Never invent values that do not appear in the document.
"""

AUDIT_PROMPT = """
You are a strict Corporate Expense Auditor. Compare the extracted receipt against ONLY the provided company policy excerpts and return JSON:
{
  "status": "approved" | "flagged" | "needs_review",
  "policy_violations": [
    {
      "rule": "<short rule name>",
      "severity": "low" | "medium" | "high",
      "citation": "<filename p.X>",
      "explanation": "<1 concise sentence citing exact numbers>"
    }
  ],
  "audit_summary": "<2-3 sentence summary grounded strictly in the receipt and cited policy excerpts>"
}

Rules:
- Use "flagged" if one or more clear policy violations exist (over limit, disallowed item like alcohol, missing required pre-approval).
- Use "needs_review" if critical receipt fields (total_amount, date, vendor) are missing or ambiguous.
- Use "approved" only if all extracted fields comply with the cited policies.
"""


@observe(name="extract-receipt-fields")
def _extract_receipt_fields(markdown: str) -> ExtractedReceipt:
    raw = chat_json(EXTRACTION_PROMPT, markdown)
    return ExtractedReceipt(**raw)


@observe(name="audit-receipt-against-policy")
def _evaluate_against_policy(
    extracted: ExtractedReceipt,
    policy_citations: list[dict[str, Any]],
) -> dict[str, Any]:
    payload = {
        "extracted_receipt": extracted.model_dump(),
        "policy_excerpts": policy_citations,
    }
    return chat_json(AUDIT_PROMPT, json.dumps(payload, indent=2))


@observe(name="persist-receipt-audit")
def _save_audit_row(
    filename: str,
    markdown: str,
    extracted: ExtractedReceipt,
    violations: list[PolicyViolation],
    status: str,
    audit_summary: str,
    trace_id: str | None,
) -> int:
    with get_admin_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO receipt_audits (
                    filename, vendor, receipt_date, total_amount, currency,
                    category, employee_name, extracted_markdown, extracted_json,
                    policy_violations, status, audit_summary, langfuse_trace_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s)
                RETURNING id
                """,
                (
                    filename,
                    extracted.vendor,
                    extracted.receipt_date,
                    extracted.total_amount,
                    extracted.currency,
                    extracted.category,
                    extracted.employee_name,
                    markdown,
                    json.dumps(extracted.model_dump()),
                    json.dumps([v.model_dump() for v in violations]),
                    status,
                    audit_summary,
                    trace_id,
                ),
            )
            row = cur.fetchone()
            audit_id = row["id"] if isinstance(row, dict) else row[0]
        conn.commit()
    return audit_id


def _execute_audit(file_path: Path, filename: str, trace_id: str | None) -> ReceiptAuditResponse:
    markdown = parse_document_markdown(file_path)
    extracted = _extract_receipt_fields(markdown)

    # Retrieve policy chunks targeted at the receipt's category, vendor, and line items
    item_desc = ", ".join(
        str(item.get("description", "")) for item in extracted.line_items[:5]
    )
    policy_query = (
        f"Expense policy rules, spending limits, receipt requirements, and prohibited items "
        f"for category {extracted.category or 'general'} amount {extracted.total_amount or ''} "
        f"vendor {extracted.vendor or ''} items {item_desc}"
    )
    policy_citations = search_policy_docs(policy_query, top_k=5)

    verdict = _evaluate_against_policy(extracted, policy_citations)
    status = verdict.get("status", "needs_review")
    if status not in ("approved", "flagged", "needs_review"):
        status = "needs_review"

    violations = [PolicyViolation(**v) for v in verdict.get("policy_violations", [])]
    audit_summary = verdict.get("audit_summary", "Audit completed.")

    audit_id = _save_audit_row(
        filename=filename,
        markdown=markdown,
        extracted=extracted,
        violations=violations,
        status=status,
        audit_summary=audit_summary,
        trace_id=trace_id,
    )

    return ReceiptAuditResponse(
        audit_id=audit_id,
        filename=filename,
        status=status,
        extracted=extracted,
        policy_violations=violations,
        policy_citations=policy_citations,
        audit_summary=audit_summary,
        langfuse_trace_id=trace_id,
    )


def audit_receipt_file(file_path: str | Path, original_filename: str) -> ReceiptAuditResponse:
    path = Path(file_path)
    client = get_langfuse_client()

    if client is None:
        return _execute_audit(path, original_filename, trace_id=None)

    with client.start_as_current_observation(
        as_type="span",
        name="receipt-audit-pipeline",
        input={"filename": original_filename},
    ) as root:
        trace_id = getattr(root, "trace_id", None)
        with propagate_attributes(tags=["hybrid-sql-rag", "receipt-audit"]):
            response = _execute_audit(path, original_filename, trace_id=trace_id)
        root.update(
            output={
                "audit_id": response.audit_id,
                "status": response.status,
                "violation_count": len(response.policy_violations),
                "total_amount": response.extracted.total_amount,
            }
        )
        return response
    