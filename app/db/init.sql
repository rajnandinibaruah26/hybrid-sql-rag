CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Structured relational tables
CREATE TABLE IF NOT EXISTS employees (
    employee_id SERIAL PRIMARY KEY,
    full_name   TEXT NOT NULL,
    department  TEXT NOT NULL,
    role_level  TEXT NOT NULL -- 'junior', 'manager', 'director'
);

CREATE TABLE IF NOT EXISTS expenses (
    expense_id   SERIAL PRIMARY KEY,
    employee_id  INT NOT NULL REFERENCES employees(employee_id),
    category     TEXT NOT NULL, -- 'meal', 'flight', 'hotel', 'software'
    amount_inr   NUMERIC(10, 2) NOT NULL,
    expense_date DATE NOT NULL,
    has_receipt  BOOLEAN NOT NULL DEFAULT FALSE,
    status       TEXT NOT NULL DEFAULT 'pending' -- 'approved', 'pending', 'flagged'
);

-- 2. Unstructured document chunks with pgvector + Postgres full-text search
CREATE TABLE IF NOT EXISTS policy_chunks (
    chunk_id    SERIAL PRIMARY KEY,
    source_file TEXT NOT NULL,
    page_number INT NOT NULL,
    content     TEXT NOT NULL,
    embedding   VECTOR(1536),
    tsv         TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
);

CREATE INDEX IF NOT EXISTS idx_policy_embedding
    ON policy_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_policy_tsv
    ON policy_chunks USING gin (tsv);

-- 3. Strictly read-only DB role for AI queries (blocks writes even if AST guard is bypassed)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'readonly_ai') THEN
        CREATE ROLE readonly_ai LOGIN PASSWORD 'readonly_pass';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE expense_auditor TO readonly_ai;
GRANT USAGE ON SCHEMA public TO readonly_ai;
GRANT SELECT ON employees, expenses, policy_chunks TO readonly_ai;
ALTER ROLE readonly_ai SET statement_timeout = '5s';