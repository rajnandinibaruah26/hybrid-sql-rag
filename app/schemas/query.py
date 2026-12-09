from typing import Any, Literal
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)


class PolicyCitation(BaseModel):
    source_file: str
    page_number: int
    excerpt: str
    score: float


class QueryResponse(BaseModel):
    route: Literal["sql_only", "doc_only", "hybrid"]
    answer: str
    sql_query: str | None = None
    sql_rows: list[dict[str, Any]] = Field(default_factory=list)
    policy_citations: list[PolicyCitation] = Field(default_factory=list)
    error: str | None = None


class RouteDecision(BaseModel):
    route: Literal["sql_only", "doc_only", "hybrid"]
    reasoning: str


class SQLGeneration(BaseModel):
    sql: str