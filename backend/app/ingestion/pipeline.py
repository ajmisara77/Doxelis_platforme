from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database.models import DocumentChunk, DocumentStatus, SourceDocument
from app.ingestion.chunking import chunk_markdown
from app.ingestion.extract import extract_markdown
from app.storage import BUCKET, get_supabase_admin


def ingest_document(db: Session, doc: SourceDocument) -> int:
    """Télécharge, extrait, découpe et enregistre un document. Retourne le nombre de chunks."""
    doc.status = DocumentStatus.EN_COURS
    db.commit()

    content = get_supabase_admin().storage.from_(BUCKET).download(doc.file_path)
    extension = doc.file_path.rsplit(".", 1)[-1].lower()

    markdown = extract_markdown(content, extension)
    if not markdown:
        raise ValueError("Aucun texte extrait du document")

    chunks = chunk_markdown(markdown)

    # ré-ingestion possible : on remplace les anciens chunks
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
    db.add_all(
        DocumentChunk(
            document_id=doc.id,
            chunk_index=c.index,
            section=c.section,
            content=c.content,
            token_count=c.token_count,
        )
        for c in chunks
    )
    doc.markdown_content = markdown
    doc.status = DocumentStatus.INDEXE
    db.commit()
    return len(chunks)