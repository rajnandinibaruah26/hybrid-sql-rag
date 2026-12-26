import os
from typing import Optional
from langfuse import get_client
from langfuse.langchain import CallbackHandler


def langfuse_enabled() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def get_langfuse_client():
    return get_client() if langfuse_enabled() else None


def get_langfuse_handler() -> Optional[CallbackHandler]:
    return CallbackHandler() if langfuse_enabled() else None


def flush_telemetry() -> None:
    client = get_langfuse_client()
    if client is not None:
        client.flush()