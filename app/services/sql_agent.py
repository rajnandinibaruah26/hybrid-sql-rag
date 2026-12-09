from datetime import date, datetime
from decimal import Decimal
import psycopg

from app.db.connection import get_readonly_conn
from app.schemas.query import SQLGeneration
from app.services.llm import chat_json
from app.services.sql_guard import SQLSafetyError, validate_and_normalize_sql

SCHEMA_CONTEXT = """
PostgreSQL Tables:
1. employees (
    employee_id INT PRIMARY KEY,
    full_name TEXT,
    department TEXT,         -- e.g. 'Engineering', 'Sales', 'Operations'
    role_level TEXT          -- 'junior', 'manager', 'director'
)
2. expenses (
    expense_id INT PRIMARY KEY,
    employee_id INT REFERENCES employees(employee_id),
    category TEXT,           -- 'meal', 'flight', 'hotel', 'software'
    amount_inr NUMERIC(10,2),
    expense_date DATE,
    has_receipt BOOLEAN,
    status TEXT              -- 'approved', 'pending', 'flagged'
)
"""

SQL_SYSTEM_PROMPT = f"""
You are a PostgreSQL expert. Convert the user's question into ONE safe, read-only PostgreSQL SELECT query.
Use ONLY these tables and columns:
{SCHEMA_CONTEXT}

Rules:
- Return ONLY a JSON object with a single key: {{"sql": "<SELECT query>"}}.
- If policy rules are provided, translate those numeric limits, role levels, or receipt rules directly into the WHERE clause.
- Join employees and expenses whenever employee names, departments, or role levels are needed.
- Never use INSERT, UPDATE, DELETE, DROP, or system tables.
"""


def _serialize_row(row: dict) -> dict:
    clean = {}
    for k, v in row.items():
        if isinstance(v, Decimal):
            clean[k] = float(v)
        elif isinstance(v, (date, datetime)):
            clean[k] = v.isoformat()
        else:
            clean[k] = v
    return clean


def run_safe_sql(question: str, policy_context: str = "", max_retries: int = 2) -> dict:
    last_error: str | None = None
    safe_sql: str | None = None

    for attempt in range(max_retries + 1):
        prompt = f"User question: {question}\n"
        if policy_context:
            prompt += f"\nRelevant company policy rules:\n{policy_context}\n"
        if last_error:
            prompt += (
                f"\nYour previous SQL failed:\n{safe_sql}\n"
                f"Error: {last_error}\nFix the query and return valid JSON."
            )

        raw_json = chat_json(SQL_SYSTEM_PROMPT, prompt)
        generated = SQLGeneration(**raw_json).sql

        try:
            safe_sql = validate_and_normalize_sql(generated)
        except SQLSafetyError as exc:
            last_error = str(exc)
            # Do not retry obvious destructive/injection attempts
            if "Only SELECT" in last_error or "Forbidden" in last_error or "single SQL" in last_error:
                return {"sql_query": generated, "sql_rows": [], "sql_error": last_error}
            continue

        try:
            with get_readonly_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(safe_sql)
                    rows = [_serialize_row(r) for r in cur.fetchall()]
            return {"sql_query": safe_sql, "sql_rows": rows, "sql_error": None}
        except psycopg.Error as exc:
            last_error = str(exc).strip()

    return {
        "sql_query": safe_sql,
        "sql_rows": [],
        "sql_error": f"Failed after {max_retries + 1} attempts: {last_error}",
    }