import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_roles
from app.database.models import (
    DocumentStatus,
    DocumentType,
    Profile,
    SourceDocument,
    UserRole,
)
from app.database.session import get_db
from app.storage import BUCKET, get_supabase_admin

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
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc