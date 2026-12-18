import logging

from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine

app = FastAPI(title="Case Técnico Moura")
logger = logging.getLogger(__name__)


@app.get("/health", responses={503: {"description": "PostgreSQL indisponível"}})
def health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.warning("Falha ao verificar a conectividade com o PostgreSQL.")
        raise HTTPException(status_code=503, detail="PostgreSQL indisponível") from None

    return {"status": "ok", "database": "ok"}
