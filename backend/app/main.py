from app.documents.router import router as documents_router
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings  # noqa: OLS02001
from fastapi import Depends
from app.auth.dependencies import get_current_user
from app.database.models import Profile
from app.retrieval.router import router as search_router
from app.chat.router import router as chat_router
from app.validation.router import router as validation_router
from app.users.router import router as users_router

app = FastAPI(title="Doxelis Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(validation_router)

@app.get("/health")
def health():
    return {"status": "ok"}
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(chat_router)
app.include_router(users_router)


@app.get("/me")
def read_me(user: Profile = Depends(get_current_user)):
    return {
        "id": str(user.id),
        "email": user.email,
        "role": user.role.value,
        "is_active": user.is_active,
    }