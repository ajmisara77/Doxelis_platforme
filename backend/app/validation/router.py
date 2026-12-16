import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.executors import execute_action
from app.auth.dependencies import require_roles
from app.database.models import AgentAction, AgentActionStatus, Profile, UserRole
from app.database.session import get_db

router = APIRouter(prefix="/actions", tags=["validation"])

REVIEWERS = (UserRole.ADMIN, UserRole.GESTIONNAIRE)


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    thread_id: uuid.UUID | None
    action_type: str
    status: AgentActionStatus
    proposed_payload: dict
    final_payload: dict | None
    result: dict | None
    reviewed_by_id: uuid.UUID | None
    reviewed_at: datetime | None
    executed_at: datetime | None
    created_at: datetime


class ApproveBody(BaseModel):
    subject: str | None = Field(None, min_length=2, max_length=255)
    body: str | None = Field(None, min_length=2, max_length=10000)


class RejectBody(BaseModel):
    reason: str | None = Field(None, max_length=500)


def _get_pending(db: Session, action_id: uuid.UUID) -> AgentAction:
    """Récupère l'action en la verrouillant ; elle doit être en attente."""
    action = db.scalar(
        select(AgentAction).where(AgentAction.id == action_id).with_for_update()
    )
    if action is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action introuvable")
    if action.status != AgentActionStatus.EN_ATTENTE:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette action a déjà été traitée")
    return action


@router.get("", response_model=list[ActionOut])
def list_actions(
    status_filter: AgentActionStatus | None = Query(None, alias="status"),
    _user: Profile = Depends(require_roles(*REVIEWERS)),
    db: Session = Depends(get_db),
):
    stmt = select(AgentAction).order_by(AgentAction.created_at.desc()).limit(100)
    if status_filter is not None:
        stmt = stmt.where(AgentAction.status == status_filter)
    return db.scalars(stmt).all()


@router.get("/{action_id}", response_model=ActionOut)
def get_action(
    action_id: uuid.UUID,
    _user: Profile = Depends(require_roles(*REVIEWERS)),
    db: Session = Depends(get_db),
):
    action = db.get(AgentAction, action_id)
    if action is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action introuvable")
    return action


@router.post("/{action_id}/approve", response_model=ActionOut)
def approve_action(
    action_id: uuid.UUID,
    body: ApproveBody = ApproveBody(),
    user: Profile = Depends(require_roles(*REVIEWERS)),
    db: Session = Depends(get_db),
):
    action = _get_pending(db, action_id)
    payload = dict(action.proposed_payload)

    # Modifications éventuelles faites par la personne qui valide
    edits = {k: v.strip() for k, v in body.model_dump(exclude_none=True).items()}
    changed = {k: v for k, v in edits.items() if payload.get(k) != v}

    now = datetime.now(timezone.utc)
    action.reviewed_by_id = user.id
    action.reviewed_at = now
    if changed:
        payload.update(changed)
        action.final_payload = payload  # version corrigée ; l'originale reste dans proposed_payload
        action.status = AgentActionStatus.MODIFIEE
    else:
        action.status = AgentActionStatus.APPROUVEE

    try:
        action.result = execute_action(action.action_type, payload)
        action.status = AgentActionStatus.EXECUTEE
        action.executed_at = datetime.now(timezone.utc)
    except Exception as exc:  # l'exécution a échoué : on garde l'approbation et l'erreur
        action.result = {"error": str(exc)}

    db.commit()
    db.refresh(action)
    return action


@router.post("/{action_id}/reject", response_model=ActionOut)
def reject_action(
    action_id: uuid.UUID,
    body: RejectBody = RejectBody(),
    user: Profile = Depends(require_roles(*REVIEWERS)),
    db: Session = Depends(get_db),
):
    action = _get_pending(db, action_id)
    action.status = AgentActionStatus.REFUSEE
    action.reviewed_by_id = user.id
    action.reviewed_at = datetime.now(timezone.utc)
    action.result = {"reason": body.reason} if body.reason else None
    db.commit()
    db.refresh(action)
    return action