import logging

from alembic import context

from app.database import engine
from app.seed_metadata import cargas_iniciais

logging.basicConfig(level=logging.INFO)


def run_migrations() -> None:
    if context.is_offline_mode():
        context.configure(dialect_name=engine.dialect.name, target_metadata=cargas_iniciais.metadata)
        with context.begin_transaction():
            context.run_migrations()
        return

    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=cargas_iniciais.metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
