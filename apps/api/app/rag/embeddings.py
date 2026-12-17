"""Optional embedding providers. Retrieval works without them (full-text only)."""

import logging

import httpx

from app.core.config import get_settings

log = logging.getLogger("bathinda360.rag")

DEFAULT_MODELS = {"voyage": "voyage-3.5"}


class EmbeddingError(Exception):
    pass


def enabled() -> bool:
    s = get_settings()
    return s.embedding_provider != "none" and bool(s.embedding_api_key)


def model_name() -> str | None:
    s = get_settings()
    if not enabled():
        return None
    return s.embedding_model or DEFAULT_MODELS.get(s.embedding_provider) or ""


def embed(texts: list[str], *, kind: str = "document") -> list[list[float]]:
    """kind: "document" when indexing, "query" when searching (Voyage optimises each differently)."""
    s = get_settings()
    if not enabled():
        raise EmbeddingError("embedding provider not configured")
    model = model_name()
    if not model:
        raise EmbeddingError("EMBEDDING_MODEL must be set")
    out: list[list[float]] = []
    for i in range(0, len(texts), 64):
        batch = [t[:8000] for t in texts[i:i + 64]]
        try:
            if s.embedding_provider == "voyage":
                r = httpx.post("https://api.voyageai.com/v1/embeddings",
                               json={"input": batch, "model": model, "input_type": kind},
                               headers={"Authorization": f"Bearer {s.embedding_api_key}"}, timeout=60)
            else:
                if not s.embedding_base_url:
                    raise EmbeddingError("EMBEDDING_BASE_URL required for openai_compatible")
                r = httpx.post(s.embedding_base_url.rstrip("/") + "/embeddings", json={"input": batch, "model": model},
                               headers={"Authorization": f"Bearer {s.embedding_api_key}"}, timeout=60)
            r.raise_for_status()
            data = sorted(r.json()["data"], key=lambda d: d.get("index", 0))
            out.extend([list(map(float, d["embedding"])) for d in data])
        except EmbeddingError:
            raise
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
            raise EmbeddingError(f"embedding request failed: {e.__class__.__name__}") from e
    if len(out) != len(texts):
        raise EmbeddingError("embedding count mismatch")
    return out
