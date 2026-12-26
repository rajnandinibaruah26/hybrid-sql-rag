CREATE TABLE IF NOT EXISTS receipt_audits (
    id SERIAL PRIMARY KEY,
    filename TEXT NOT NULL,
    vendor TEXT,
    receipt_date DATE,
    total_amount NUMERIC(10, 2),
    currency TEXT NOT NULL DEFAULT 'USD',
    category TEXT,
    employee_name TEXT,
    extracted_markdown TEXT NOT NULL,
    extracted_json JSONB NOT NULL,
    policy_violations JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL CHECK (status IN ('approved', 'flagged', 'needs_review')),
    audit_summary TEXT NOT NULL,
    langfuse_trace_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_receipt_audits_status
    ON receipt_audits (status);

CREATE INDEX IF NOT EXISTS idx_receipt_audits_created_at
    ON receipt_audits (created_at DESC);

GRANT SELECT ON TABLE receipt_audits TO readonly_ai;