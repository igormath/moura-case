FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY alembic.ini start.sh ./
COPY migrations ./migrations
RUN mkdir uploads && chown 10001:10001 uploads

USER 10001:10001
EXPOSE 8000
CMD ["/bin/sh", "/app/start.sh"]
