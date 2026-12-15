import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.agent.agent import run_agent
from app.database.models import ChatMessage, ChatThread, MessageCitation, Profile
from app.database.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/threads", tags=["chat"])

HISTORY_LIMIT = 6  # derniers messages envoyés à l'IA
DEFAULT_TITLE = "Nouvelle conversation"


class ThreadCreate(BaseModel):
    title: str | None = Field(None, max_length=255)


class MessageCreate(BaseModel):
    content: str = Field(min_length=2, max_length=2000)


class CitationOut(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    section: str | None
    excerpt: str


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    created_at: datetime
    citations: list[CitationOut] = []
    tool_calls: list[dict] | None = None


class ThreadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ThreadDetail(ThreadOut):
    messages: list[MessageOut]


def citation_out(c: MessageCitation) -> CitationOut:
    chunk = c.chunk
    return CitationOut(
        chunk_id=c.chunk_id,
        document_id=chunk.document_id,
        document_title=chunk.document.title,
        section=chunk.section,
        excerpt=c.excerpt,
    )


def message_out(m: ChatMessage) -> MessageOut:
    return MessageOut(

        id=m.id,
        role=m.role,
        content=m.content,
        created_at=m.created_at,
        citations=[citation_out(c) for c in m.citations],
        tool_calls=m.tool_calls,
    )


def thread_detail(t: ChatThread) -> ThreadDetail:
    return ThreadDetail(
        id=t.id,
        title=t.title,
        created_at=t.created_at,
        updated_at=t.updated_at,
        messages=[message_out(m) for m in t.messages],
    )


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
    thread = ChatThread(owner_id=user.id, title=body.title or DEFAULT_TITLE)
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
    return thread_detail(get_own_thread(db, thread_id, user))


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


@router.post("/{thread_id}/messages", response_model=list[MessageOut])
def send_message(
    thread_id: uuid.UUID,
    body: MessageCreate,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    thread = get_own_thread(db, thread_id, user)
    question = body.content.strip()
    history = [(m.role, m.content) for m in thread.messages][-HISTORY_LIMIT:]

    asked_at = datetime.now(timezone.utc)
    try:
        result = run_agent(db, question, history=history, thread_id=thread.id)
    except Exception:
        logger.exception("Échec de l'assistant")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "L'assistant est momentanément indisponible, réessayez dans quelques minutes",
        )

    # Dates posées côté Python : les deux messages auraient sinon le même now() de la transaction
    user_msg = ChatMessage(thread_id=thread.id, role="user", content=question, created_at=asked_at)
    assistant_msg = ChatMessage(
        thread_id=thread.id,
        role="assistant",
        content=result.answer,
        tool_calls=result.tool_calls or None,
        created_at=datetime.now(timezone.utc),
    )
    db.add_all([user_msg, assistant_msg])
    db.flush()  # donne un id à assistant_msg pour les citations

    for source in result.cited:  # seulement les passages réellement cités
        db.add(
            MessageCitation(
                message_id=assistant_msg.id,
                chunk_id=uuid.UUID(source["chunk_id"]),
                excerpt=source["excerpt"],
            )
        )

    if thread.title == DEFAULT_TITLE:
        thread.title = question[:60]
    thread.updated_at = datetime.now(timezone.utc)
    db.commit()

    return [message_out(user_msg), message_out(assistant_msg)]