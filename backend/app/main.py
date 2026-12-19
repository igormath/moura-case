import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError, TimeoutError

from app.auth import router as auth_router
from app.consultas import router as consultas_router
from app.database import engine
from app.decisoes import router as decisoes_router
from app.pdfs import router as pdfs_router
from app.security import Tokens
from app.uploads import router as uploads_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.tokens = Tokens()
    yield


app = FastAPI(title="Case Técnico Moura", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(consultas_router)
app.include_router(pdfs_router)
app.include_router(uploads_router)
app.include_router(decisoes_router)


@app.exception_handler(SQLAlchemyError)
async def erro_banco(_request: Request, erro: SQLAlchemyError) -> JSONResponse:
    logger.error("Falha de banco ao atender requisição (%s).", type(erro).__name__)
    indisponivel = isinstance(erro, (OperationalError, InterfaceError, TimeoutError))
    return JSONResponse(
        {"detail": "PostgreSQL indisponível" if indisponivel else "Falha interna"},
        status_code=503 if indisponivel else 500,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/health", responses={503: {"description": "PostgreSQL indisponível"}})
def health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.warning("Falha ao verificar a conectividade com o PostgreSQL.")
        raise HTTPException(status_code=503, detail="PostgreSQL indisponível") from None

    return {"status": "ok", "database": "ok"}
