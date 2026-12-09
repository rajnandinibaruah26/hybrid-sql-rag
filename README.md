# Hybrid SQL + Document Assistant (Expense & Policy Auditor)

An agentic Retrieval-Augmented Generation (RAG) and Text-to-SQL backend built with **FastAPI**, **LangGraph**, **PostgreSQL + `pgvector`**, and **`sqlglot`**. It answers corporate finance questions by dynamically routing across structured expense tables, unstructured PDF policy handbooks, or both in a single workflow.

## Architecture

1. **Intent Router (`LangGraph`):** Classifies each query into one of three execution paths:
   * `sql_only` — Pure aggregations, filters, and joins over `employees` and `expenses`.
   * `doc_only` — Hybrid semantic + lexical retrieval over chunked policy PDFs stored in `pgvector`.
   * `hybrid` — Retrieves relevant policy rules first, injects those rules into the SQL generator, executes safe SQL, and synthesizes a grounded answer with citations.
2. **Unified Storage:** PostgreSQL 17 with `pgvector` stores both relational expense records and 1536-dimensional document embeddings in a single database.
3. **Defense-in-Depth SQL Security:**
   * **AST Validation (`sqlglot`):** Rejects multi-statement queries, DDL/DML writes (`DROP`, `DELETE`, `UPDATE`, `INSERT`), write-smuggling CTEs, system catalog lookups (`pg_shadow`), and dangerous functions (`pg_sleep`), while automatically enforcing row limits.
   * **Least-Privilege Database Role:** All LLM-generated queries execute under a dedicated read-only PostgreSQL user (`readonly_ai`).
4. **Resilience & Latency Controls:** In-memory LRU caching for repeated query embeddings and exponential backoff retries for transient `429`/`503` API errors.

## Tech Stack

* **API & Orchestration:** FastAPI, Pydantic Settings, LangGraph
* **Database & Search:** PostgreSQL 17, `pgvector`, PyMuPDF (`pymupdf`)
* **SQL Safety & Testing:** `sqlglot`, `pytest`
* **LLM Client:** OpenAI-compatible SDK (supports Gemini and OpenAI models)

## Local Setup

### 1. Prerequisites
* Docker Desktop
* Python 3.11+
* An OpenAI or Google Gemini API key

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and add your API key:

```bash
cp .env.example .env
```

### 3. Start PostgreSQL (`pgvector`)
```bash
docker compose up -d
```

### 4. Create Virtual Environment & Install Dependencies
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 5. Seed Sample Data & Policy PDF Embeddings
```powershell
python -m data.seed_all
```

### 6. Run SQL Security Tests
```powershell
python -m pytest evals/test_queries.py -v
```

### 7. Start the API Server
```powershell
uvicorn app.main:app --reload --reload-dir app
```

Open **`http://127.0.0.1:8000/docs`** to test via Swagger UI.

## Example Queries (`POST /api/v1/query`)

* **SQL-only:**
  ```json
  {"question": "What is the total spending per department in October 2026?"}
  ```
* **Document-only:**
  ```json
  {"question": "What is the meal spending limit for junior employees and managers?"}
  ```
* **Hybrid (Policy + Database):**
  ```json
  {"question": "List all October 2026 meal expenses that violated company policy, with employee names."}
  ```