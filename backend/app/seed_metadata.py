from sqlalchemy import Column, String, Table

from app.models import Base

cargas_iniciais = Table(
    "cargas_iniciais", Base.metadata, Column("codigo", String(50), primary_key=True)
)
