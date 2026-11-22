import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.models import ChatThread, Profile
from app.database.session import get_db

router = APIRouter(prefix="/threads", tags=["chat"])


class ThreadCreate(BaseModel):
    title: str | None = Field(None, max_length=255)


class ThreadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    created_at: datetime


class ThreadDetail(ThreadOut):
    messages: list[MessageOut]


def get_own_thread(db: Session, thread_id: uuid.UUID, user: Profile) -> ChatThread:
    """Renvoie la conversation si elle appartient à l'utilisateur, sinon 404."""
    thread = db.get(ChatThread, thread_id)
    if thread is None or thread.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable")
    return thread


@router.post("", response_model=ThreadOut, status_code=status.HTTP_201_CREATED)
def create_thread(
    body: ThreadCreate,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    thread = ChatThread(owner_id=user.id, title=body.title or "Nouvelle conversation")
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return thread


@router.get("", response_model=list[ThreadOut])
def list_threads(
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(ChatThread)
        .where(ChatThread.owner_id == user.id)
        .order_by(ChatThread.updated_at.desc())
    )
    return db.scalars(stmt).all()


@router.get("/{thread_id}", response_model=ThreadDetail)
def get_thread(
    thread_id: uuid.UUID,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_own_thread(db, thread_id, user)


@router.delete("/{thread_id}")
def delete_thread(
    thread_id: uuid.UUID,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    thread = get_own_thread(db, thread_id, user)
    db.delete(thread)  # supprime aussi ses messages et leurs citations (cascade)
    db.commit()
    return {"deleted": True}