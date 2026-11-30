import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
import logging

from app.auth.dependencies import get_current_user, require_roles
from app.database.models import (
    DocumentStatus,
    DocumentType,
    Profile,
    SourceDocument,
    UserRole,
    DocumentChunk,
    MessageCitation,
)
from app.database.session import get_db
from app.storage import BUCKET, get_supabase_admin

from app.ingestion.pipeline import ingest_document
from app.storage import BUCKET, get_supabase_admin

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_SIZE = 20 * 1024 * 1024  # 20 Mo
def detect_file_kind(content: bytes) -> tuple[str, str] | None:
    """Retourne (extension, type MIME) d'après les premiers octets, ou None si non supporté."""
    if content.startswith(b"%PDF"):
        return "pdf", "application/pdf"
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    document_type: DocumentType
    reference_number: str | None
    company_name: str | None
    status: DocumentStatus
    created_at: datetime
    file_path: str
    document_date: date | None


@router.get("", response_model=list[DocumentOut])
def list_documents(
    _user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.scalars(select(SourceDocument).order_by(SourceDocument.created_at.desc())).all()


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    document_type: DocumentType = Form(DocumentType.AUTRE),
    title: str | None = Form(None),
    reference_number: str | None = Form(None),
    company_name: str | None = Form(None),
    document_date: date | None = Form(None),
    user: Profile = Depends(require_roles(UserRole.ADMIN, UserRole.GESTIONNAIRE)),
    db: Session = Depends(get_db),
):
    content = file.file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Fichier trop volumineux (max 20 Mo)")

    kind = detect_file_kind(content)
    if kind is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Formats acceptés : PDF, JPEG, PNG, WebP")
    extension, mime = kind

    doc_id = uuid.uuid4()
    storage_path = f"{doc_id}.{extension}"
    get_supabase_admin().storage.from_(BUCKET).upload(
        storage_path, content, {"content-type": mime}
    )

    doc = SourceDocument(
        id=doc_id,
        title=title or file.filename or "Document",
        document_type=document_type,
        reference_number=reference_number,
        company_name=company_name,
        file_path=storage_path,
        status=DocumentStatus.EN_ATTENTE,
        uploaded_by_id=user.id,
        document_date=document_date,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc
class IngestRequest(BaseModel):
    document_ids: list[uuid.UUID] = Field(min_length=1)


class IngestResult(BaseModel):
    id: uuid.UUID
    status: DocumentStatus
    chunks: int = 0
    error: str | None = None


@router.post("/ingest", response_model=list[IngestResult])
def ingest_documents(
    body: IngestRequest,
    _user: Profile = Depends(require_roles(UserRole.ADMIN, UserRole.GESTIONNAIRE)),
    db: Session = Depends(get_db),
):
    """Analyse les documents choisis. Un document en erreur n'empêche pas les autres."""
    results: list[IngestResult] = []
    for doc_id in body.document_ids:
        doc = db.get(SourceDocument, doc_id)
        if doc is None:
            results.append(IngestResult(id=doc_id, status=DocumentStatus.ERREUR, error="Document introuvable"))
            continue
        try:
            count = ingest_document(db, doc)
            results.append(IngestResult(id=doc_id, status=DocumentStatus.INDEXE, chunks=count))
        except Exception as exc:  # noqa: BLE001 - on veut continuer avec les autres documents
            db.rollback()
            failed = db.get(SourceDocument, doc_id)
            failed.status = DocumentStatus.ERREUR
            db.commit()
            results.append(IngestResult(id=doc_id, status=DocumentStatus.ERREUR, error=str(exc)[:300]))
    return results



class DeleteResult(BaseModel):
    deleted: int


@router.post("/delete", response_model=DeleteResult)
def delete_documents(
    body: IngestRequest,
    _user: Profile = Depends(require_roles(UserRole.ADMIN, UserRole.GESTIONNAIRE)),
    db: Session = Depends(get_db),
):
    docs = db.scalars(
        select(SourceDocument).where(SourceDocument.id.in_(body.document_ids))
    ).all()
    if not docs:
        return DeleteResult(deleted=0)

    # 1. Fichiers dans Storage (si ça échoue, on continue : un fichier orphelin est moins grave)
    paths = [d.file_path for d in docs if d.file_path]
    if paths:
        try:
            get_supabase_admin().storage.from_(BUCKET).remove(paths)
        except Exception:
            logger.warning("Suppression Storage incomplète", exc_info=True)

    # 2. Chunks puis documents (dans cet ordre, à cause de la clé étrangère)
    ids = [d.id for d in docs]
    chunk_ids = select(DocumentChunk.id).where(DocumentChunk.document_id.in_(ids))
    db.execute(delete(MessageCitation).where(MessageCitation.chunk_id.in_(chunk_ids)))
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id.in_(ids)))
    db.execute(delete(SourceDocument).where(SourceDocument.id.in_(ids)))
    db.commit()
    return DeleteResult(deleted=len(ids))