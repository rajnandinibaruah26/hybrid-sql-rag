# Hybrid SQL + Document Assistant (v2.0)

A production-grade corporate expense assistant and automated receipt auditor built with **FastAPI**, **PostgreSQL (`pgvector`)**, **Docling**, **SQLGlot**, **Gemini**, and **Langfuse**.

It routes natural-language questions across structured expense records and unstructured corporate policy PDFs, audits uploaded receipts against INR spending rules, persists audit trails in PostgreSQL, and traces every pipeline step end-to-end in Langfuse.

---

## Key Capabilities

* **Hybrid SQL + Policy RAG (`POST /api/v1/query`):** Automatically classifies queries into `sql_only`, `doc_only`, or `hybrid` routes, validates generated SQL via **SQLGlot** read-only guardrails, and grounds answers with page-level policy citations.
* **Structure-Aware PDF Ingestion (`POST /api/v1/ingest`):** Uses **IBM Docling** to parse corporate policy documents while preserving headings, lists, and table structure before indexing chunks into PostgreSQL.
* **Automated Receipt Auditing (`POST /api/v1/audit-receipt` & `GET /api/v1/audits`):** Accepts `.pdf`, `.png`, `.jpg`, `.jpeg`, or `.webp` receipts, extracts structured line items and metadata with Docling + Gemini, cross-checks expenses against corporate policy limits (INR caps, role ceilings, receipt rules), flags violations, and stores audit records in `receipt_audits`.
* **Full Observability (Langfuse):** Captures end-to-end traces, latency, and trace IDs across query routing, SQL generation, retrieval, and receipt auditing.

---

## Architecture

```text
Client / Swagger UI
        │
        ├── POST /api/v1/query ─────────► Orchestrator (doc_only | sql_only | hybrid)
        │                                     ├── SQL Agent + SQLGlot Guard ──► PostgreSQL (expenses)
        │                                     └── Policy Retriever ───────────► PostgreSQL (policy_chunks)
        │
        ├── POST /api/v1/ingest ────────► Docling PDF Parser ─────────────────► PostgreSQL (policy_chunks)
        │
        ├── POST /api/v1/audit-receipt ─► Docling + Gemini Extractor
        │                                     └── Policy Cross-Check ─────────► PostgreSQL (receipt_audits)
        │
        └── GET  /api/v1/audits ────────► Audit History Trail ────────────────► PostgreSQL (receipt_audits)
                                                      │
                                                      ▼
                                              Langfuse Tracing
```

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **API Framework** | FastAPI + Uvicorn + Pydantic |
| **Database & Vectors** | PostgreSQL (`pgvector`) via Docker Compose |
| **Document Parsing** | IBM Docling |
| **LLM & Extraction** | Google Gemini API |
| **SQL Safety** | SQLGlot (read-only AST validation) |
| **Observability** | Langfuse |
| **Testing** | Pytest (`evals/test_queries.py`) |

---

## Project Structure

```text
hybrid-sql-rag/
├── app/
│   ├── api/v1/
│   │   ├── audit.py              # /api/v1/audit-receipt & /api/v1/audits
│   │   └── query.py              # /api/v1/query & /api/v1/ingest
│   ├── db/
│   │   └── 002_receipt_audits.sql # Audit trail schema migration
│   ├── schemas/
│   │   ├── audit.py              # Receipt extraction & audit response models
│   │   └── query.py              # Hybrid query request/response models
│   ├── services/
│   │   ├── ingestion.py          # Docling PDF parsing & chunk indexing
│   │   ├── orchestrator.py       # Hybrid SQL/RAG routing & synthesis
│   │   ├── receipt_auditor.py    # End-to-end receipt audit pipeline
│   │   └── telemetry.py          # Langfuse tracing & clean flush
│   └── main.py                   # FastAPI entrypoint & lifespan hooks
├── data/
│   ├── company_policy.pdf        # Corporate INR expense policy
│   ├── sample_receipt.pdf        # Sample INR 22,500 hotel receipt (triggers violation)
│   └── seed_all.py               # Database & policy seeding script
├── evals/
│   └── test_queries.py           # Automated query & guardrail test suite
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## Quickstart (Local Setup)

### 1. Clone & Create Virtual Environment
```powershell
git clone [https://github.com/rajnandinibaruah26/hybrid-sql-rag.git](https://github.com/rajnandinibaruah26/hybrid-sql-rag.git)
cd hybrid-sql-rag
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your API keys and PostgreSQL credentials:
```powershell
Copy-Item .env.example .env
```

### 3. Start PostgreSQL & Seed Data
```powershell
docker compose up -d
python data/seed_all.py
```

Apply the receipt audit table migration (if not already applied):
```powershell
Get-Content app/db/002_receipt_audits.sql | docker compose exec -T postgres psql -U postgres -d expense_auditor
```

### 4. Run the API Server
```powershell
uvicorn app.main:app --reload --reload-dir app
```

Open interactive Swagger docs at **`http://127.0.0.1:8000/docs`**.

---

## API Reference & Quick Tests

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health check |
| `POST` | `/api/v1/query` | Run a SQL, policy RAG, or hybrid question |
| `POST` | `/api/v1/ingest` | Upload and index a new policy PDF via Docling |
| `POST` | `/api/v1/audit-receipt` | Upload a receipt PDF/image for automated policy auditing |
| `GET` | `/api/v1/audits?limit=20` | List recent persisted receipt audits from PostgreSQL |

### Try the Receipt Auditor
1. Open **`http://127.0.0.1:8000/docs`**.
2. Expand **`POST /api/v1/audit-receipt`** → **Try it out** → upload **`data/sample_receipt.pdf`** (a 1-night hotel receipt for `INR 22,500`, exceeding the `INR 8,000/night` junior/manager cap).
3. Inspect the structured extraction, flagged policy violations, policy citations, and `langfuse_trace_id`.
4. Call **`GET /api/v1/audits`** to verify persistence in PostgreSQL.

### Run Automated Tests
```powershell
pytest evals/test_queries.py
```