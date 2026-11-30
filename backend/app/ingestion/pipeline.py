from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database.models import DocumentChunk, DocumentStatus, SourceDocument
from app.ingestion.chunking import Chunk, chunk_markdown
from app.ingestion.extract import extract_markdown
from app.retrieval.embeddings import embed_documents
from app.storage import BUCKET, get_supabase_admin


def embedding_text(doc: SourceDocument, chunk: Chunk) -> str:
    """Texte envoyé à Gemini : le contexte (document, société, section) puis le contenu."""
    header = " | ".join(part for part in (doc.title, doc.company_name, chunk.section) if part)
    return f"{header}\n\n{chunk.content}"


def ingest_document(db: Session, doc: SourceDocument) -> int:
    """Télécharge, extrait, découpe, vectorise et enregistre un document. Retourne le nombre de chunks."""
    doc.status = DocumentStatus.EN_COURS
    db.commit()

    content = get_supabase_admin().storage.from_(BUCKET).download(doc.file_path)
    extension = doc.file_path.rsplit(".", 1)[-1].lower()

    markdown = extract_markdown(content, extension)
    if not markdown:
        raise ValueError("Aucun texte extrait du document")

    chunks = chunk_markdown(markdown)
    vectors = embed_documents([embedding_text(doc, c) for c in chunks])

    # ré-ingestion possible : on remplace les anciens chunks (après le succès des embeddings)
    chunk_ids = select(DocumentChunk.id).where(DocumentChunk.document_id.in_(ids))
    db.execute(delete(MessageCitation).where(MessageCitation.chunk_id.in_(chunk_ids)))
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
    db.add_all(
        DocumentChunk(
            document_id=doc.id,
            chunk_index=c.index,
            section=c.section,
            content=c.content,
            token_count=c.token_count,
            embedding=vector,
        )
        for c, vector in zip(chunks, vectors)
    )
    doc.markdown_content = markdown
    doc.status = DocumentStatus.INDEXE
    db.commit()
    return len(chunks)