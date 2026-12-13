import logging
import time
import uuid

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import Profile, UserRole
from app.database.session import get_db

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False)
_client = httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0))

_TOKEN_CACHE: dict[str, tuple[uuid.UUID, float]] = {}
_CACHE_TTL_SECONDS = 300


def _user_id_from_token(token: str) -> uuid.UUID:
    """Vérifie le token auprès de Supabase Auth (petit cache + une nouvelle tentative)."""
    cached = _TOKEN_CACHE.get(token)
    if cached and cached[1] > time.monotonic():
        return cached[0]

    last_error: Exception | None = None
    for attempt in range(4):
        try:
            resp = _client.get(
                f"{settings.supabase_url}/auth/v1/user",
                headers={
                    "Authorization": f"Bearer {token}",
                    "apikey": settings.supabase_anon_key,
                },
            )
            break
        except httpx.HTTPError as exc:
            last_error = exc
            if attempt < 3:
                time.sleep(0.5 * (attempt + 1))  # 0,5 s, 1 s, 1,5 s
    else:
        logger.warning("Supabase Auth injoignable : %r", last_error)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Supabase Auth injoignable")

    if resp.status_code != 200:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token invalide ou expiré")

    user_id = uuid.UUID(resp.json()["id"])
    if len(_TOKEN_CACHE) > 500:
        _TOKEN_CACHE.clear()
    _TOKEN_CACHE[token] = (user_id, time.monotonic() + _CACHE_TTL_SECONDS)
    return user_id


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Profile:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token manquant")

    user_id = _user_id_from_token(credentials.credentials)

    profile = db.get(Profile, user_id)
    if profile is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Profil introuvable")
    if not profile.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Compte désactivé")
    return profile


def require_roles(*roles: UserRole):
    """Utilisation : Depends(require_roles(UserRole.ADMIN, UserRole.GESTIONNAIRE))"""

    def checker(user: Profile = Depends(get_current_user)) -> Profile:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Rôle insuffisant")
        return user

    return checker