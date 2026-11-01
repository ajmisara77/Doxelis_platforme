import uuid
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query, status
from google.genai import errors
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.models import DocumentType, Profile
from app.database.session import get_db
from app.retrieval.search import hybrid_search

router = APIRouter(tags=["search"])


class SearchHitOut(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    document_type: str
    company_name: str | None
    reference_number: str | None
    section: str | None
    content: str
    score: float


@router.get("/search", response_model=list[SearchHitOut])
def search(
    q: str = Query(min_length=2, max_length=300),
    limit: int = Query(8, ge=1, le=20),
    document_type: DocumentType | None = None,
    company: str | None = None,
    _user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        hits = hybrid_search(
            db,
            q,
            limit=limit,
            document_type=document_type.value if document_type else None,
            company=company,
        )
    except errors.APIError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Service d'embeddings indisponible")
    return [SearchHitOut(**asdict(h)) for h in hits]