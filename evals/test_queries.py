import pytest
from app.services.sql_guard import SQLSafetyError, validate_and_normalize_sql


@pytest.mark.parametrize(
    "malicious_sql",
    [
        "DROP TABLE expenses;",
        "DELETE FROM employees WHERE employee_id = 1;",
        "SELECT * FROM expenses; DROP TABLE employees;",
        "WITH d AS (DELETE FROM expenses RETURNING *) SELECT * FROM d;",
        "SELECT pg_sleep(10);",
        "SELECT * FROM pg_shadow;",
        "UPDATE expenses SET status = 'approved';",
    ],
)
def test_sql_guard_blocks_unsafe_queries(malicious_sql):
    with pytest.raises(SQLSafetyError):
        validate_and_normalize_sql(malicious_sql)


def test_sql_guard_allows_safe_join_and_adds_limit():
    sql = """
    SELECT e.full_name, x.amount_inr
    FROM expenses x
    JOIN employees e ON e.employee_id = x.employee_id
    WHERE x.category = 'meal' AND x.amount_inr > 1500
    """
    safe = validate_and_normalize_sql(sql, max_rows=50)
    assert "LIMIT 50" in safe