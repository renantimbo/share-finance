"""Fábrica da aplicação FastAPI do Share Finance.

O schema do banco é gerenciado pelo Alembic (``alembic upgrade head``).
Em produção o Nginx serve o frontend e repassa ``/api`` para cá, no mesmo
domínio — por isso não há CORS: a sessão é um cookie HttpOnly.
"""

from fastapi import FastAPI

from . import config
from .routers import auth, cards, catalog, health, monthly


def create_app() -> FastAPI:
    app = FastAPI(title=config.API_TITLE, version=config.API_VERSION, docs_url="/api/docs", openapi_url="/api/openapi.json")
    for r in (health, auth, catalog, monthly, cards):
        app.include_router(r.router)
    return app
