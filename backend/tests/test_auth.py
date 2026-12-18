import os
import unittest
from datetime import UTC, datetime
from secrets import token_bytes
from unittest.mock import patch

import jwt
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.auth import consultar_usuario
from app.authorization import (
    decisao_acessivel, documento_acessivel, pedido_acessivel, pedidos_visiveis,
    require_aprovador, require_fornecedor, versao_acessivel,
)
from app.database import engine, get_session
from app.main import app
from app.models import Aprovador, UsuarioFornecedor
from app.security import AUDIENCE, ISSUER, Categoria, Tokens


class ConfiguracaoTest(unittest.TestCase):
    def test_configuracao_e_chave_por_instancia(self):
        with patch.dict(os.environ, {}, clear=True):
            tokens = Tokens()
            token, exp = tokens.emitir(Categoria.APROVADOR, 1)
            self.assertAlmostEqual(exp - datetime.now(UTC).timestamp(), 3600, delta=2)
            self.assertEqual(tokens.validar(token), (Categoria.APROVADOR, 1))
            with self.assertRaises(jwt.InvalidTokenError):
                Tokens().validar(token)

        with patch.dict(os.environ, {"JWT_SECRET_KEY": ""}):
            with self.assertRaises(ValueError):
                Tokens()
        with patch.dict(os.environ, {"JWT_EXPIRATION_MINUTES": "0"}):
            with self.assertRaises(ValueError):
                Tokens()


class AuthTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(app.dependency_overrides.clear)
        self.client = self.enterContext(TestClient(app))
        self.identidades = self.client.get("/auth/demo/users").json()
        self.fornecedores = [i for i in self.identidades if i["categoria"] == "fornecedor"]
        self.aprovador = next(i for i in self.identidades if i["categoria"] == "aprovador")

    def login(self, identidade):
        response = self.client.post("/auth/demo/login", json={
            "id": identidade["id"], "categoria": identidade["categoria"],
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        return response.json()["access_token"]

    def me(self, token=None):
        headers = {} if token is None else {"Authorization": "Bearer " + token}
        return self.client.get("/auth/me", headers=headers)

    def assertUnauthorized(self, response):
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_selecao_e_me(self):
        for identidade in (*self.fornecedores, self.aprovador):
            with self.subTest(categoria=identidade["categoria"]):
                self.assertEqual(set(identidade), {"id", "nome", "categoria", "fornecedor"})
                token = self.login(identidade)
                self.assertEqual(set(jwt.decode(token, options={"verify_signature": False})), {
                    "sub", "role", "iss", "aud", "iat", "exp",
                })
                response = self.me(token)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {
                    **identidade, "role": identidade["categoria"].upper(),
                })

        for body in (
            {"categoria": "admin", "id": "1"},
            {"categoria": "fornecedor", "id": "-1"},
            {"categoria": "fornecedor", "id": "1", "fornecedor_id": 2},
        ):
            self.assertEqual(self.client.post("/auth/demo/login", json=body).status_code, 422)
        self.assertUnauthorized(self.client.post("/auth/demo/login", json={
            "categoria": "aprovador", "id": str(2**63 - 1),
        }))

    def test_bearer_e_claims(self):
        self.assertUnauthorized(self.me())
        token = self.login(self.aprovador)
        header, payload, signature = token.split(".")
        adulterado = ("A" if payload[0] != "A" else "B") + payload[1:]
        self.assertUnauthorized(self.me(f"{header}.{adulterado}.{signature}"))
        now = int(datetime.now(UTC).timestamp())
        claims = {
            "sub": f"aprovador:{self.aprovador['id']}", "role": "APROVADOR",
            "iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + 60,
        }
        key = app.state.tokens._key
        self.assertUnauthorized(self.me(jwt.encode(claims, token_bytes(32), algorithm="HS256")))
        self.assertUnauthorized(self.me(jwt.encode(claims, key, algorithm="HS384")))
        for override in (
            {"iat": now - 60, "exp": now}, {"iat": now + 30}, {"iat": str(now)},
            {"exp": []}, {"iss": "outra-api"}, {"aud": "outro-cliente"},
            {"aud": [AUDIENCE]}, {"role": "FORNECEDOR"}, {"role": "ADMIN"},
            {"sub": "aprovador:01"}, {"sub": "aprovador:9223372036854775808"},
        ):
            with self.subTest(campos=list(override)):
                self.assertUnauthorized(self.me(jwt.encode(claims | override, key, algorithm="HS256")))
        for claim in claims:
            incompleto = {name: value for name, value in claims.items() if name != claim}
            self.assertUnauthorized(self.me(jwt.encode(incompleto, key, algorithm="HS256")))

    def test_indisponibilidade_do_banco(self):
        token = self.login(self.aprovador)
        with patch("app.auth.consultar_usuario", side_effect=OperationalError(None, None, Exception())):
            response = self.me(token)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("www-authenticate", response.headers)

    def test_openapi(self):
        schema = self.client.get("/openapi.json").json()
        self.assertEqual(schema["paths"]["/auth/me"]["get"]["security"], [{"HTTPBearer": []}])
        self.assertEqual(schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"], "bearer")

    @unittest.skipUnless(os.getenv("MOURA_TEST_ISOLATED_DB") == "1", "Exige banco descartável.")
    def test_reconsulta_vinculo_e_identidade_removida(self):
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                with Session(bind=connection) as db:
                    ids = [int(i["id"]) for i in self.fornecedores[:2]]
                    primeiro, segundo = [db.get(UsuarioFornecedor, id) for id in ids]
                    id_teste = 2**63 - 2
                    db.add(Aprovador(id=id_teste, nome="Temporário", email="temporario@example.test"))
                    db.flush()
                    app.dependency_overrides[get_session] = lambda: db

                    token_fornecedor = self.login(self.fornecedores[0])
                    token_aprovador = self.login({"categoria": "aprovador", "id": str(id_teste)})
                    primeiro.fornecedor_id = segundo.fornecedor_id
                    db.delete(db.get(Aprovador, id_teste))
                    db.flush()
                    self.assertEqual(self.me(token_fornecedor).json()["fornecedor"],
                                     self.fornecedores[1]["fornecedor"])
                    self.assertUnauthorized(self.me(token_aprovador))
            finally:
                transaction.rollback()

    def test_isolamento_por_colecao_id_e_historico(self):
        with Session(engine) as db:
            usuarios = [
                consultar_usuario(db, Categoria.FORNECEDOR, int(i["id"]))
                for i in self.fornecedores[:2]
            ]
            aprovador = consultar_usuario(db, Categoria.APROVADOR, int(self.aprovador["id"]))
            self.assertIs(require_aprovador(aprovador), aprovador)
            with self.assertRaises(HTTPException) as erro:
                require_fornecedor(aprovador)
            self.assertEqual(erro.exception.status_code, 403)

            todos = list(db.scalars(pedidos_visiveis(aprovador)))
            self.assertEqual({u.fornecedor_id for u in usuarios}, {p.fornecedor_id for p in todos})
            for usuario in usuarios:
                self.assertIs(require_fornecedor(usuario), usuario)
                with self.assertRaises(HTTPException) as erro:
                    require_aprovador(usuario)
                self.assertEqual(erro.exception.status_code, 403)

                visiveis = list(db.scalars(pedidos_visiveis(usuario)))
                self.assertTrue(visiveis)
                self.assertEqual(set(visiveis), {p for p in todos if p.fornecedor_id == usuario.fornecedor_id})
                for pedido in todos:
                    acessos = [(pedido_acessivel, pedido.n_pedido)]
                    for documento in pedido.documentos:
                        acessos.append((documento_acessivel, documento.id))
                        for versao in documento.versoes:
                            acessos.append((versao_acessivel, versao.id))
                            if versao.decisao:
                                acessos.append((decisao_acessivel, versao.decisao.id))
                    for acessar, id in acessos:
                        self.assertIsNotNone(acessar(db, aprovador, id))
                        if pedido.fornecedor_id == usuario.fornecedor_id:
                            self.assertIsNotNone(acessar(db, usuario, id))
                        else:
                            with self.assertRaises(HTTPException) as erro:
                                acessar(db, usuario, id)
                            self.assertEqual(erro.exception.status_code, 404)

            for acessar, id in (
                (pedido_acessivel, "inexistente"), (documento_acessivel, -1),
                (versao_acessivel, -1), (decisao_acessivel, -1),
            ):
                with self.assertRaises(HTTPException) as erro:
                    acessar(db, aprovador, id)
                self.assertEqual(erro.exception.status_code, 404)
