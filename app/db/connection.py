from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row

from app.core.config import settings


@contextmanager
def get_admin_conn():
    """Admin connection used ONLY for ingestion and database seeding."""
    with psycopg.connect(settings.admin_db_url, row_factory=dict_row) as conn:
        yield conn


@contextmanager
def get_readonly_conn():
    """Sandboxed read-only connection used for all LLM-generated queries and retrieval."""
    with psycopg.connect(settings.readonly_db_url, row_factory=dict_row) as conn:
        yield conn