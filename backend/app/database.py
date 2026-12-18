import logging
import os
from collections.abc import Iterator
from time import monotonic, sleep

from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

engine = create_engine(
    URL.create(
        "postgresql+psycopg",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.environ["POSTGRES_HOST"],
        port=int(os.environ["POSTGRES_PORT"]),
        database=os.environ["POSTGRES_DB"],
    ),
    pool_pre_ping=True,
    connect_args={"connect_timeout": 3},
)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def aguardar_banco() -> None:
    limite = monotonic() + 60
    logger = logging.getLogger(__name__)
    while True:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return
        except OperationalError:
            if monotonic() >= limite:
                raise
            logger.info("Aguardando conexão com o PostgreSQL.")
            sleep(2)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    aguardar_banco()
