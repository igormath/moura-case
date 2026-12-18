from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import Aprovador, Fornecedor, UsuarioFornecedor
from app.security import Categoria, Role, id_valido, role_da_categoria

router = APIRouter(prefix="/auth", tags=["Identificação de demonstração"])
Banco = Annotated[Session, Depends(get_session)]
bearer = HTTPBearer(auto_error=False, bearerFormat="JWT")


class Selecao(BaseModel):
    model_config = ConfigDict(extra="forbid")
    categoria: Categoria
    id: str

    @field_validator("id")
    @classmethod
    def validar_id(cls, valor: str) -> str:
        if not id_valido(valor):
            raise ValueError("ID deve ser um inteiro positivo em formato decimal.")
        return valor


class Identidade(Selecao):
    nome: str
    fornecedor: str | None = None


class SessaoAtual(Identidade):
    role: Role


class TokenEmitido(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: int


@dataclass(frozen=True)
class UsuarioAtual:
    id: int
    categoria: Categoria
    role: Role
    nome: str
    fornecedor_id: int | None = None
    fornecedor: str | None = None


def consultar_usuario(db: Session, categoria: Categoria, id: int) -> UsuarioAtual | None:
    role = role_da_categoria(categoria)
    if categoria is Categoria.FORNECEDOR:
        registro = db.execute(
            select(UsuarioFornecedor.nome, UsuarioFornecedor.fornecedor_id, Fornecedor.nome)
            .join(UsuarioFornecedor.fornecedor)
            .where(UsuarioFornecedor.id == id)
        ).one_or_none()
        if registro is not None:
            nome, fornecedor_id, fornecedor = registro
            return UsuarioAtual(id, categoria, role, nome, fornecedor_id, fornecedor)
    else:
        aprovador = db.get(Aprovador, id)
        if aprovador is not None:
            return UsuarioAtual(id, categoria, role, aprovador.nome)
    return None


def credencial_invalida() -> HTTPException:
    return HTTPException(
        401, "Credencial ausente ou inválida.",
        headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
    )


def get_current_user(
    request: Request,
    db: Banco,
    credencial: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UsuarioAtual:
    if credencial is None:
        raise credencial_invalida()
    try:
        categoria, id = request.app.state.tokens.validar(credencial.credentials)
    except InvalidTokenError:
        raise credencial_invalida() from None
    usuario = consultar_usuario(db, categoria, id)
    if usuario is None:
        raise credencial_invalida()
    return usuario


Atual = Annotated[UsuarioAtual, Depends(get_current_user)]


@router.get("/demo/users", description="Lista identidades fictícias selecionáveis no protótipo.")
def listar_identidades(db: Banco, response: Response) -> list[Identidade]:
    response.headers["Cache-Control"] = "no-store"
    fornecedores = db.execute(
        select(UsuarioFornecedor.id, UsuarioFornecedor.nome, Fornecedor.nome)
        .join(UsuarioFornecedor.fornecedor).order_by(UsuarioFornecedor.id)
    )
    aprovadores = db.execute(select(Aprovador.id, Aprovador.nome).order_by(Aprovador.id))
    return [
        Identidade(categoria=Categoria.FORNECEDOR, id=str(id), nome=nome, fornecedor=empresa)
        for id, nome, empresa in fornecedores
    ] + [
        Identidade(categoria=Categoria.APROVADOR, id=str(id), nome=nome)
        for id, nome in aprovadores
    ]


@router.post("/demo/login", description="Seleciona uma identidade fictícia. Não é autenticação real.")
def login(selecao: Selecao, db: Banco, request: Request, response: Response) -> TokenEmitido:
    usuario = consultar_usuario(db, selecao.categoria, int(selecao.id))
    if usuario is None:
        raise credencial_invalida()
    token, exp = request.app.state.tokens.emitir(usuario.categoria, usuario.id)
    response.headers["Cache-Control"] = "no-store"
    return TokenEmitido(access_token=token, expires_at=exp)


@router.get("/me", responses={401: {"description": "Credencial ausente ou inválida"}})
def me(usuario: Atual, response: Response) -> SessaoAtual:
    response.headers["Cache-Control"] = "no-store"
    return SessaoAtual(
        categoria=usuario.categoria, id=str(usuario.id), nome=usuario.nome,
        fornecedor=usuario.fornecedor, role=usuario.role,
    )
