import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.database.models import Profile, UserRole
from app.database.session import get_db

router = APIRouter(prefix="/users", tags=["users"])


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    role: UserRole
    is_active: bool
    created_at: datetime
    is_me: bool = False  # vrai pour l'administrateur connecté : l'interface bloque sa propre ligne


class UserUpdate(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None


def user_out(p: Profile, me_id: uuid.UUID) -> UserOut:
    return UserOut(
        id=p.id,
        email=p.email,
        full_name=p.full_name,
        role=p.role,
        is_active=p.is_active,
        created_at=p.created_at,
        is_me=(p.id == me_id),
    )


@router.get("", response_model=list[UserOut])
def list_users(
    admin: Profile = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    profiles = db.scalars(select(Profile).order_by(Profile.created_at)).all()
    return [user_out(p, admin.id) for p in profiles]


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    admin: Profile = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    target = db.get(Profile, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utilisateur introuvable")
    if target.id == admin.id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Vous ne pouvez pas modifier votre propre rôle ni désactiver votre propre compte",
        )

    if body.role is not None:
        target.role = body.role
    if body.is_active is not None:
        target.is_active = body.is_active
    db.commit()
    db.refresh(target)
    return user_out(target, admin.id)