import time
from dataclasses import dataclass

from google import genai
from google.genai import errors, types
from sqlalchemy.orm import Session

from app.config import settings
from app.retrieval.search import SearchHit, hybrid_search

TOP_K = 6  # nombre de passages donnés à l'IA
RETRY_CODES = {429, 500, 503}
MAX_ATTEMPTS = 3

SYSTEM_PROMPT = """Tu es l'assistant documentaire de Doxelis, pour des documents d'entreprise \
tunisiens (contrats, factures, bons de commande).

Règles :
- Réponds en français, uniquement à partir des SOURCES fournies. N'utilise aucune autre connaissance.
- Cite la source de chaque information avec son numéro entre crochets, par exemple [1] ou [2][3].
- Recopie les montants, dates et références exactement comme dans les sources.
- Si les sources ne contiennent pas la réponse, dis-le clairement au lieu de deviner.
- Réponse courte et précise."""


@dataclass
class RagAnswer:
    answer: str
    sources: list[SearchHit]


def build_context(hits: list[SearchHit]) -> str:
    """Numérote les passages : [1] titre — société — section, puis le texte."""
    blocks = []
    for i, h in enumerate(hits, start=1):
        header = f"[{i}] {h.document_title} — {h.company_name or 'société inconnue'} — {h.section or 'sans section'}"
        blocks.append(f"{header}\n{h.content}")
    return "\n\n---\n\n".join(blocks)


def answer_question(
    db: Session,
    question: str,
    document_type: str | None = None,
    company: str | None = None,
) -> RagAnswer:
    hits = hybrid_search(db, question, limit=TOP_K, document_type=document_type, company=company)
    if not hits:
        return RagAnswer("Je n'ai trouvé aucun passage pertinent dans les documents.", [])

    prompt = f"SOURCES :\n\n{build_context(hits)}\n\nQUESTION : {question}"
    client = genai.Client(api_key=settings.google_api_key)

    models = [settings.chat_model, settings.chat_fallback_model]
    for model in models:
        for attempt in range(MAX_ATTEMPTS):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=0.2,
                    ),
                )
                return RagAnswer((response.text or "").strip(), hits)
            except errors.APIError as e:
                if e.code not in RETRY_CODES:
                    raise
                print(f"  (Gemini [{e.code}] avec {model}, essai {attempt + 1}/{MAX_ATTEMPTS}) {str(e)[230:900]}")
                if e.code == 429 and "per day" in str(e).lower():
                   print(f"  (quota journalier épuisé pour {model}, on passe au suivant)")
                   break
                if attempt < MAX_ATTEMPTS - 1:
                    time.sleep(2**attempt)  # 1 s, 2 s
    raise RuntimeError("Gemini est indisponible, réessaie dans quelques minutes")