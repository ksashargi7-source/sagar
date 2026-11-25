import requests

from ..config import get_settings


def embed_text(text: str) -> list[float]:
    return embed_texts([text])[0]


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    settings = get_settings()
    base_url = settings.embedding_base_url.rstrip("/")
    try:
        response = requests.post(
            f"{base_url}/api/embed",
            json={"model": settings.embedding_model, "input": texts},
            timeout=60,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"Embedding service request failed: {exc}") from exc

    embeddings = response.json().get("embeddings")
    if not isinstance(embeddings, list) or len(embeddings) != len(texts):
        returned = len(embeddings) if isinstance(embeddings, list) else 0
        raise RuntimeError(
            f"Embedding service returned {returned} vectors for {len(texts)} inputs."
        )
    for vector in embeddings:
        if not isinstance(vector, list) or not vector:
            raise RuntimeError("Embedding service returned an empty embedding.")
        if len(vector) != settings.embedding_dimensions:
            raise RuntimeError(
                f"Embedding dimension mismatch: expected {settings.embedding_dimensions}, "
                f"got {len(vector)}."
            )
    return embeddings
