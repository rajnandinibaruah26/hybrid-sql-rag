from typing import Any, Literal
from pydantic import BaseModel, Field


class PolicyViolation(BaseModel):
    rule: str
    severity: Literal["low", "medium", "high"] = "medium"
    citation: str
    explanation: str


class ExtractedReceipt(BaseModel):
    vendor: str | None = None
    receipt_date: str | None = None  # YYYY-MM-DD when parseable
    total_amount: float | None = None
    currency: str = "USD"
    category: str | None = None
    employee_name: str | None = None
    line_items: list[dict[str, Any]] = Field(default_factory=list)


class ReceiptAuditResponse(BaseModel):
    audit_id: int
    filename: str
    status: Literal["approved", "flagged", "needs_review"]
    extracted: ExtractedReceipt
    policy_violations: list[PolicyViolation]
    policy_citations: list[dict[str, Any]]
    audit_summary: str
    langfuse_trace_id: str | None = None