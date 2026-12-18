#!/bin/sh
set -eu

python -m app.database
alembic upgrade head
python -m app.seed
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
