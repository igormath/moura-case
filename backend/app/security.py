import os
import re
from datetime import UTC, datetime
from enum import StrEnum
from secrets import token_bytes

import jwt
from jwt import InvalidTokenError

ISSUER = "moura-case"
AUDIENCE = "moura-api"
ALGORITHM = "HS256"
MAX_ID = 2**63 - 1


class Categoria(StrEnum):
    FORNECEDOR = "fornecedor"
    APROVADOR = "aprovador"


class Role(StrEnum):
    FORNECEDOR = "FORNECEDOR"
    APROVADOR = "APROVADOR"


def role_da_categoria(categoria: Categoria) -> Role:
    return Role[categoria.name]


def id_valido(valor: str) -> bool:
    return bool(re.fullmatch(r"[1-9][0-9]{0,18}", valor)) and int(valor) <= MAX_ID


class Tokens:
    def __init__(self) -> None:
        secret = os.getenv("JWT_SECRET_KEY")
        if secret is None:
            self._key = token_bytes(32)
        else:
            key = secret.encode("utf-8")
            if len(key) < 32 or len(set(key)) < 16 or secret != secret.strip():
                raise ValueError("JWT_SECRET_KEY deve ser uma chave aleatória de pelo menos 32 bytes.")
            self._key = key

        minutos = os.getenv("JWT_EXPIRATION_MINUTES", "60")
        if not re.fullmatch(r"[1-9][0-9]{0,5}", minutos):
            raise ValueError("JWT_EXPIRATION_MINUTES deve ser um inteiro entre 1 e 999999.")
        self._duracao = int(minutos) * 60

    def emitir(self, categoria: Categoria, usuario_id: int) -> tuple[str, int]:
        iat = int(datetime.now(UTC).timestamp())
        exp = iat + self._duracao
        token = jwt.encode(
            {"sub": f"{categoria}:{usuario_id}", "role": role_da_categoria(categoria),
             "iss": ISSUER, "aud": AUDIENCE, "iat": iat, "exp": exp},
            self._key,
            algorithm=ALGORITHM,
        )
        return token, exp

    def validar(self, token: str) -> tuple[Categoria, int]:
        claims = jwt.decode(
            token, self._key, algorithms=[ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
            options={
                "require": ["sub", "role", "iss", "aud", "iat", "exp"],
                "strict_aud": True,
                # Validar os NumericDates abaixo sem conversões implícitas.
                "verify_iat": False,
                "verify_exp": False,
            },
        )
        iat, exp = claims["iat"], claims["exp"]
        agora = int(datetime.now(UTC).timestamp())
        if type(iat) is not int or type(exp) is not int or not 0 <= iat <= agora < exp:
            raise InvalidTokenError("Instantes inválidos.")
        sub = claims["sub"]
        if not isinstance(sub, str):
            raise InvalidTokenError("Subject inválido.")
        prefixo, _, usuario_id = sub.partition(":")
        try:
            categoria = Categoria(prefixo)
        except ValueError:
            raise InvalidTokenError("Categoria inválida.") from None
        if not id_valido(usuario_id) or claims["role"] != role_da_categoria(categoria):
            raise InvalidTokenError("Identidade inválida.")
        return categoria, int(usuario_id)
