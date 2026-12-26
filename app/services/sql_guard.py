import re
from langfuse import observe
import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {"employees", "expenses"}

FORBIDDEN_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Command,
    exp.Copy,
    exp.Grant,
    exp.Merge,
    exp.Into,
    exp.TruncateTable,
)

FORBIDDEN_FUNCTIONS = {
    "pg_sleep",
    "pg_read_file",
    "pg_read_binary_file",
    "pg_ls_dir",
    "pg_terminate_backend",
    "lo_import",
    "lo_export",
}


class SQLSafetyError(ValueError):
    """Raised when generated SQL violates read-only or allowlist safety rules."""


def _strip_code_fences(raw_sql: str) -> str:
    cleaned = raw_sql.strip()
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


@observe(name="sqlglot-guard")
def validate_and_normalize_sql(raw_sql: str, max_rows: int = 100) -> str:
    cleaned = _strip_code_fences(raw_sql)
    if not cleaned:
        raise SQLSafetyError("Empty SQL query.")

    try:
        statements = sqlglot.parse(cleaned, read="postgres")
    except sqlglot.errors.ParseError as exc:
        raise SQLSafetyError(f"SQL syntax parse error: {exc}") from exc

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise SQLSafetyError("Only a single SQL statement is permitted.")

    stmt = statements[0]
    if not isinstance(stmt, (exp.Select, exp.Union)):
        raise SQLSafetyError(f"Only SELECT queries are permitted (got {type(stmt).__name__}).")

    # Walk full AST to block writes hidden inside CTEs or subqueries
    for node in stmt.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise SQLSafetyError(f"Forbidden SQL operation detected: {type(node).__name__}")
        if isinstance(node, (exp.Anonymous, exp.Func)):
            fn_name = (node.name or "").lower()
            if fn_name in FORBIDDEN_FUNCTIONS:
                raise SQLSafetyError(f"Forbidden database function detected: {fn_name}")

    # Enforce strict table allowlist (excluding CTE aliases defined in the query)
    cte_aliases = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
    for table in stmt.find_all(exp.Table):
        tbl_name = table.name.lower()
        if tbl_name not in ALLOWED_TABLES and tbl_name not in cte_aliases:
            raise SQLSafetyError(f"Access to table '{tbl_name}' is not allowed.")

    # Inject a defensive LIMIT if the LLM omitted one
    if isinstance(stmt, exp.Select) and stmt.args.get("limit") is None:
        stmt = stmt.limit(max_rows)

    return stmt.sql(dialect="postgres")