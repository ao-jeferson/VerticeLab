"""Cada rota do contrato que o Rust declara precisa estar classificada em rotas_liberadas.json.

Liberada: o Rust atende na frente (tem paridade provada).
Pendente: o Rust tem o código, mas o Python responde até haver paridade.

Falha se uma rota que o Rust declara e está no contrato não estiver nas duas listas, se
uma liberada não for declarada pelo Rust, ou se publicar/ação de container entrar na lista
sem decisão explícita.
"""

import glob
import json
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CONTRATO = RAIZ / "docs" / "api-contrato.json"
LISTA = RAIZ / "backend-rs" / "src" / "rotas_liberadas.json"
RUST = RAIZ / "backend-rs" / "src"

# Alteram o servidor: só entram em liberadas com teste de paridade e decisão explícita.
# POST /api/containers/{}/action saiu daqui: paridade provada no job Compose
# do CI (harness confere_containers_action), promovida para liberadas.
PROIBIDAS_SEM_PROVA = {("POST", "/api/publish")}

METODOS = ("get", "post", "put", "patch", "delete")


def normaliza(caminho: str) -> str:
    return re.sub(r":\w+|\{[^}]*\}", "{}", caminho)


def do_contrato() -> set:
    contrato = json.loads(CONTRATO.read_text(encoding="utf-8"))
    ops = set()
    for caminho, item in contrato.get("paths", {}).items():
        for metodo in item:
            if metodo.lower() in METODOS:
                ops.add((metodo.upper(), normaliza(caminho)))
    return ops


def do_rust() -> set:
    rotas = set()
    padrao = re.compile(r'\.route\(\s*"([^"]+)"\s*,((?:[^;])*?)\)\s*(?=\.route|\n\s*\.|;|\})', re.S)
    for arq in glob.glob(str(RUST / "*.rs")):
        for m in padrao.finditer(Path(arq).read_text(encoding="utf-8")):
            for verbo in re.findall(r"\b(get|post|put|patch|delete)\(", m.group(2)):
                rotas.add((verbo.upper(), normaliza(m.group(1))))
    return rotas


class RotasLiberadasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dados = json.loads(LISTA.read_text(encoding="utf-8"))
        cls.liberadas = {(m.upper(), normaliza(p)) for m, p in dados["liberadas"]}
        cls.pendentes = {(m.upper(), normaliza(p)) for m, p in dados["pendentes"]}
        cls.so_no_rust = {(m.upper(), normaliza(p)) for m, p in dados["soNoRust"]}
        cls.sonda = {(m.upper(), normaliza(p)) for m, p in dados["sonda"]}
        cls.contrato = do_contrato()
        cls.rust = do_rust()
        # PROPFIND, HEAD, OPTIONS, PUT, DELETE e MKCOL do /dav não entram no OpenAPI (o FastAPI só lista os métodos padrão).
        # A paridade deles é provada direto no harness; aqui só saem do conjunto que o contrato precisa cobrir.
        cls.pendentes_fora_do_contrato = {
            (m, p) for m, p in cls.pendentes
            if m in ("PROPFIND", "HEAD", "OPTIONS", "PUT", "DELETE", "MKCOL") and p.startswith("/dav/")
        }
        cls.pendentes = cls.pendentes - cls.pendentes_fora_do_contrato

    def test_toda_rota_do_rust_no_contrato_esta_classificada(self):
        declaradas = self.rust & self.contrato
        sem_decisao = declaradas - (self.liberadas | self.pendentes | self.sonda)
        self.assertEqual(
            sorted(sem_decisao), [],
            "Rotas que o Rust declara e não estão em liberadas nem em pendentes",
        )

    def test_liberada_e_declarada_pelo_rust(self):
        # O /dav inteiro é declarado com axum::routing::any, que este leitor não enxerga
        # (nem a escrita PUT/DELETE/MKCOL, nem a leitura GET/HEAD/OPTIONS/PROPFIND).
        # A presença dele no Rust é provada por rota_liberada::dav_portao e pelo harness de paridade.
        dav_via_any = {(m, p) for m in ("GET", "HEAD", "OPTIONS", "PROPFIND", "PUT", "DELETE", "MKCOL")
                       for p in ("/dav/{}", "/dav/{}/{}")}
        # /api/catalog/suggestions é coberto por GET /api/catalog/{} (curinga).
        catalog_suggestions = {("GET", "/api/catalog/suggestions")}
        fantasmas = self.liberadas - self.rust - dav_via_any - catalog_suggestions
        self.assertEqual(sorted(fantasmas), [], "Liberadas que o Rust não declara")

    def test_pendente_e_so_do_contrato(self):
        fora = self.pendentes - self.contrato
        self.assertEqual(sorted(fora), [], "Pendentes que não estão no contrato")

    def test_so_no_rust_e_exatamente_o_que_o_rust_declara_fora_do_contrato(self):
        fora_do_contrato = self.rust - self.contrato
        self.assertEqual(
            sorted(fora_do_contrato - self.so_no_rust), [],
            "Rotas do Rust fora do contrato sem entrar em soNoRust (o Python daria 404)",
        )
        self.assertEqual(sorted(self.so_no_rust - self.rust), [], "soNoRust que o Rust não declara")

    def test_nada_entra_duas_vezes(self):
        self.assertEqual(self.liberadas & self.pendentes, set())
        self.assertEqual(self.liberadas & self.so_no_rust, set())
        self.assertEqual(self.pendentes & self.so_no_rust, set())
        self.assertEqual(self.sonda & (self.liberadas | self.pendentes | self.so_no_rust), set())

    def test_sonda_e_declarada_pelo_rust(self):
        self.assertEqual(sorted(self.sonda - self.rust), [], "Sonda que o Rust não declara")

    def test_publicar_e_acao_de_container_nao_entram_sem_prova(self):
        self.assertEqual(self.liberadas & PROIBIDAS_SEM_PROVA, set())

    def test_inventario_auth_users_promocao_completa(self):
        usuarios_pendentes = {
            ("DELETE", "/api/users/{}"),
            ("GET", "/api/users"),
            ("POST", "/api/users"),
        }
        auth_pendentes = {
            ("GET", "/api/auth/totp"),
            ("POST", "/api/auth/language"),
            ("POST", "/api/auth/login"),
            ("POST", "/api/auth/login/totp"),
            ("POST", "/api/auth/logout"),
            ("POST", "/api/auth/password"),
            ("POST", "/api/auth/recover/confirm"),
            ("POST", "/api/auth/recover/request"),
            ("POST", "/api/auth/totp/disable"),
            ("POST", "/api/auth/totp/enable"),
            ("POST", "/api/auth/totp/setup"),
        }
        # 3 usuarios routes pendentes + 11 auth routes pendentes = 14 total; usuarios await Compose parity proof
        self.assertEqual(len(usuarios_pendentes), 3)
        self.assertEqual(len(auth_pendentes), 11)

        # Usuarios pendentes estão em pendentes até prova de paridade Compose
        self.assertEqual(sorted(usuarios_pendentes - self.pendentes), [])
        # Usuarios pendentes NÃO estão em liberadas
        self.assertEqual(sorted(usuarios_pendentes & self.liberadas), [])

        # Auth pendentes estão em pendentes
        self.assertEqual(sorted(auth_pendentes - self.pendentes), [])
        # Auth pendentes NÃO estão em liberadas
        self.assertEqual(sorted(auth_pendentes & self.liberadas), [])

    def test_sem_duplicatas_dentro_da_mesma_lista(self):
        dados = json.loads(LISTA.read_text(encoding="utf-8"))
        for lista_nome in ["liberadas", "pendentes", "soNoRust", "sonda"]:
            rotas = dados[lista_nome]
            rotas_str = [json.dumps(r) for r in rotas]
            duplicadas = [r for r in rotas_str if rotas_str.count(r) > 1]
            self.assertEqual(
                sorted(set(duplicadas)), [],
                f"{lista_nome}: há duplicatas dentro da mesma lista"
            )


if __name__ == "__main__":
    unittest.main()
