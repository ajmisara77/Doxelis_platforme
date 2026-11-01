import time

from google import genai
from google.genai import errors, types

from app.config import settings

BATCH_SIZE = 20
RETRY_CODES = {429, 500, 503}  # surcharge ou limite de débit temporaire
MAX_ATTEMPTS = 5


def _embed(texts: list[str], task_type: str) -> list[list[float]]:
    client = genai.Client(api_key=settings.google_api_key)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.models.embed_content(
                model=settings.embedding_model,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=settings.embedding_dimensions,
                ),
            )
            return [e.values for e in response.embeddings]
        except errors.APIError as exc:
            if exc.code not in RETRY_CODES or attempt == MAX_ATTEMPTS:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("inatteignable")


def embed_documents(texts: list[str]) -> list[list[float]]:
    """Embeddings des passages à indexer, envoyés par lots de 20."""
    vectors: list[list[float]] = []
    for i in range(0, len(texts), BATCH_SIZE):
        vectors.extend(_embed(texts[i : i + BATCH_SIZE], "RETRIEVAL_DOCUMENT"))
    return vectors


def embed_query(text: str) -> list[float]:
    """Embedding d'une question de l'utilisateur."""
    return _embed([text], "RETRIEVAL_QUERY")[0]