from functools import lru_cache
import json
import time

from langfuse import observe
from langfuse.openai import OpenAI
from openai import APIStatusError, APITimeoutError

from app.core.config import settings

client = OpenAI(
    api_key=settings.openai_api_key,
    base_url=settings.openai_base_url,
    timeout=30.0,
    max_retries=2,
)

IS_GEMINI = "googleapis.com" in settings.openai_base_url.lower()
IS_FLASH_LITE = "flash-lite" in settings.chat_model.lower()


def _call_with_retry(fn, *args, **kwargs):
    last_err = None
    for attempt in range(3):
        try:
            return fn(*args, **kwargs)
        except (APIStatusError, APITimeoutError) as exc:
            status = getattr(exc, "status_code", None)
            if isinstance(exc, APIStatusError) and status not in (429, 500, 502, 503, 504):
                raise
            last_err = exc
            wait = 1.5 * (2 ** attempt)
            print(f"[RETRY] API error ({status or 'timeout'}), retrying in {wait:.1f}s...")
            time.sleep(wait)
    raise last_err


@lru_cache(maxsize=128)
@observe(as_type="embedding", capture_output=False)
def get_embedding(text: str) -> list[float]:
    kwargs = {
        "model": settings.embedding_model,
        "input": text.replace("\n", " "),
    }
    if "gemini" in settings.embedding_model.lower():
        kwargs["dimensions"] = 1536

    response = _call_with_retry(client.embeddings.create, **kwargs)
    embedding = response.data[0].embedding
    if not embedding:
        raise ValueError(f"Embedding API returned empty vector for '{settings.embedding_model}'.")
    return embedding


@observe()
def chat_json(system_prompt: str, user_prompt: str) -> dict:
    kwargs = {
        "model": settings.chat_model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if IS_GEMINI and not IS_FLASH_LITE:
        kwargs["reasoning_effort"] = "low"

    response = _call_with_retry(client.chat.completions.create, **kwargs)
    return json.loads(response.choices[0].message.content)


@observe()
def chat_text(system_prompt: str, user_prompt: str) -> str:
    kwargs = {
        "model": settings.chat_model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if IS_GEMINI and not IS_FLASH_LITE:
        kwargs["reasoning_effort"] = "low"

    response = _call_with_retry(client.chat.completions.create, **kwargs)
    return response.choices[0].message.content.strip()