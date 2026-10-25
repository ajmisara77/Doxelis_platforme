import pymupdf
import pymupdf4llm
from google import genai
from google.genai import types

from app.config import settings
import time

from google.genai import errors

TRANSCRIBE_PROMPT = (
    "Transcris fidèlement ce document commercial en markdown. "
    "Conserve les tableaux au format markdown, ainsi que tous les montants, "
    "références, dates, matricules fiscaux et numéros, exactement comme écrits. "
    "N'invente rien, ne résume pas, n'ajoute aucun commentaire."
)

IMAGE_MIME = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
RETRY_CODES = {429, 500, 503}  # surcharge ou limite de débit temporaire
MAX_ATTEMPTS = 4


def extract_markdown(content: bytes, extension: str) -> str:
    """Convertit un fichier (PDF ou image) en texte markdown."""
    if extension == "pdf":
        return _pdf_to_markdown(content)
    if extension in IMAGE_MIME:
        return _image_to_markdown(content, IMAGE_MIME[extension])
    raise ValueError(f"Format non supporté : {extension}")


def _pdf_to_markdown(content: bytes) -> str:
    with pymupdf.open(stream=content, filetype="pdf") as doc:
        return pymupdf4llm.to_markdown(doc).strip()


def _image_to_markdown(content: bytes, mime: str) -> str:
    client = genai.Client(api_key=settings.google_api_key)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.models.generate_content(
                model=settings.gemini_vision_model,
                contents=[types.Part.from_bytes(data=content, mime_type=mime), TRANSCRIBE_PROMPT],
            )
            return (response.text or "").strip()
        except errors.APIError as exc:
            if exc.code not in RETRY_CODES or attempt == MAX_ATTEMPTS:
                raise
            time.sleep(2**attempt)  # attend 2 s, puis 4 s, puis 8 s