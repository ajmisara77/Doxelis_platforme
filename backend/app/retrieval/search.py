import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.retrieval.embeddings import embed_query

RRF_K = 60       # constante classique de la fusion RRF
CANDIDATES = 20  # nombre de résultats gardés par chaque méthode avant fusion


@dataclass
class SearchHit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    document_type: str
    company_name: str | None
    reference_number: str | None
    section: str | None
    content: str
    score: float


def _to_pgvector(vector: list[float]) -> str:
    """Format texte attendu par PostgreSQL pour une colonne vector : [0.1,0.2,...]"""
    return "[" + ",".join(str(x) for x in vector) + "]"


def hybrid_search(
    db: Session,
    query: str,
    limit: int = 8,
    document_type: str | None = None,
    company: str | None = None,
) -> list[SearchHit]:
    """Recherche hybride : sémantique (vecteurs) + plein texte (mots), fusionnées par RRF."""
    params: dict = {
        "query": query,
        "embedding": _to_pgvector(embed_query(query)),
        "limit": limit,
    }
    filters = ""
    if document_type:
        filters += " AND d.document_type = CAST(:document_type AS document_type)"
        params["document_type"] = document_type
    if company:
        filters += " AND d.company_name ILIKE :company"
        params["company"] = f"%{company}%"

    sql = text(f"""
        WITH semantic AS (
            SELECT c.id,
                   ROW_NUMBER() OVER (ORDER BY c.embedding <=> CAST(:embedding AS vector)) AS rank
            FROM document_chunks c
            JOIN source_documents d ON d.id = c.document_id
            WHERE c.embedding IS NOT NULL AND d.status = 'indexe' {filters}
            ORDER BY c.embedding <=> CAST(:embedding AS vector)
            LIMIT {CANDIDATES}
        ),
        fulltext_strict AS (
            SELECT c.id,
                   ROW_NUMBER() OVER (ORDER BY ts_rank_cd(c.search_vector, q.tsq) DESC) AS rank
            FROM document_chunks c
            JOIN source_documents d ON d.id = c.document_id,
                 websearch_to_tsquery('french', CAST(:query AS text)) AS q(tsq)
            WHERE c.search_vector @@ q.tsq AND d.status = 'indexe' {filters}
            ORDER BY ts_rank_cd(c.search_vector, q.tsq) DESC
            LIMIT {CANDIDATES}
        ),
        fulltext_relaxed AS (
            SELECT c.id,
                   ROW_NUMBER() OVER (ORDER BY ts_rank_cd(c.search_vector, q.tsq) DESC) AS rank
            FROM document_chunks c
            JOIN source_documents d ON d.id = c.document_id,
                 (SELECT CAST(
                     replace(CAST(plainto_tsquery('french', CAST(:query AS text)) AS text), ' & ', ' | ')
                  AS tsquery) AS tsq) AS q
            WHERE c.search_vector @@ q.tsq AND d.status = 'indexe' {filters}
            ORDER BY ts_rank_cd(c.search_vector, q.tsq) DESC
            LIMIT {CANDIDATES}
        ),
        fulltext AS (
            SELECT id, rank FROM fulltext_strict
            UNION ALL
            SELECT id, rank FROM fulltext_relaxed
            WHERE NOT EXISTS (SELECT 1 FROM fulltext_strict)
        ),
        fused AS (
            SELECT COALESCE(s.id, f.id) AS id,
                   COALESCE(1.0 / ({RRF_K} + s.rank), 0)
                   + COALESCE(1.0 / ({RRF_K} + f.rank), 0) AS score
            FROM semantic s
            FULL OUTER JOIN fulltext f ON f.id = s.id
        )
        SELECT c.id AS chunk_id,
               d.id AS document_id,
               d.title AS document_title,
               CAST(d.document_type AS text) AS document_type,
               d.company_name,
               d.reference_number,
               c.section,
               c.content,
               fused.score
        FROM fused
        JOIN document_chunks c ON c.id = fused.id
        JOIN source_documents d ON d.id = c.document_id
        ORDER BY fused.score DESC
        LIMIT :limit
    """)

    rows = db.execute(sql, params).mappings().all()
    return [SearchHit(**{**row, "score": float(row["score"])}) for row in rows]