"""Router principal que agrupa todos los sub-routers de la API v1."""

from fastapi import APIRouter

from app.api.v1 import auth, chat, conversations, reglamento, reservations, sedes, me

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Autenticación"])
api_router.include_router(chat.router, prefix="/chat", tags=["Chat"])
api_router.include_router(conversations.router, prefix="/conversations", tags=["Conversaciones"])
api_router.include_router(reservations.router, prefix="/reservations", tags=["Reservas"])
api_router.include_router(sedes.router, prefix="/sedes", tags=["Sedes"])
api_router.include_router(reglamento.router, prefix="/reglamento", tags=["Reglamento"])
api_router.include_router(me.router, prefix="/me", tags=["Perfil"])
