"""Documentação da API bilíngue e protegida; harness de paridade (parte pura)."""

import importlib.util
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import api_docs  # noqa: E402
import main  # noqa: E402


def _carrega_script(nome):
    caminho = RAIZ / "scripts" / nome
    spec = importlib.util.spec_from_file_location(nome.replace("-", "_").removesuffix(".py"), caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class ApiDocsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.esquema = main.app.openapi()

    def test_toda_operacao_tem_descricao_em_ingles_e_portugues(self):
        for caminho, item in self.esquema["paths"].items():
            for metodo, operacao in item.items():
                if metodo not in api_docs.VERBOS:
                    continue
                descricao = operacao.get("description", "")
                self.assertIn("**English:**", descricao, f"{metodo} {caminho}")
                self.assertIn("**Português:**", descricao, f"{metodo} {caminho}")
                self.assertIn("x-verticelab-backend", operacao, f"{metodo} {caminho}")

    def test_swagger_so_atras_da_sessao(self):
        caminhos = {getattr(r, "path", "") for r in main.app.routes}
        self.assertIn("/api/docs", caminhos)
        self.assertIn("/api/openapi.json", caminhos)
        # Endereços públicos padrão do FastAPI desligados.
        self.assertNotIn("/docs", caminhos)
        self.assertNotIn("/redoc", caminhos)
        self.assertNotIn("/openapi.json", caminhos)
        # /api/docs não está nas rotas de conta comum: só administrador.
        import access

        self.assertFalse(access.user_allowed("GET", "/api/docs"))
        self.assertFalse(access.user_allowed("GET", "/api/openapi.json"))

    def test_backend_marca_rota_liberada_e_pendente(self):
        liberada = self.esquema["paths"]["/api/containers"]["get"]
        self.assertEqual(liberada["x-verticelab-backend"], "liberadas")
        conferencias = self.esquema["paths"]["/api/host/conferencias"]["get"]
        self.assertEqual(conferencias["x-verticelab-backend"], "liberadas")
        pendente = self.esquema["paths"]["/api/auth/login"]["post"]
        self.assertEqual(pendente["x-verticelab-backend"], "pendentes")

    def test_referencia_gerada_bate_com_os_arquivos(self):
        gerar = _carrega_script("gerar-docs-api.py")
        contrato = json.loads((RAIZ / "docs" / "api-contrato.json").read_text(encoding="utf-8"))
        esquema = api_docs.enriquece(contrato, contrato.get("info", {}).get("version", ""))
        for idioma, textos in gerar.TEXTOS.items():
            arquivo = RAIZ / "docs" / textos["arquivo"]
            self.assertTrue(arquivo.exists(), f"docs/{textos['arquivo']} não existe; rode scripts/gerar-docs-api.py")
            self.assertEqual(
                arquivo.read_text(encoding="utf-8"), gerar.gera(esquema, idioma),
                f"docs/{textos['arquivo']} velho; rode scripts/gerar-docs-api.py",
            )


class ParidadeHttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness = _carrega_script("paridade-http.py")

    def test_mascara_campo_volatil_e_ordena_lista(self):
        a = {"containers": [{"name": "b", "cpu_percent": 1}, {"name": "a", "cpu_percent": 2}]}
        b = {"containers": [{"name": "a", "cpu_percent": 9}, {"name": "b", "cpu_percent": 8}]}
        self.assertEqual(self.harness.diferencas(
            self.harness.mascara(a), self.harness.mascara(b)), [])

    def test_mascara_nao_esconde_serie_de_metricas(self):
        # cpu/memory são nomes de métrica: a série é comparada inteira. [R3]
        a = {"start": 1, "end": 100, "step": 300,
             "series": {"cpu": {"points": [[1, 10.0, 5.0, 20.0]], "avg": 10.0}}}
        b = {"start": 1, "end": 101, "step": 300,
             "series": {"cpu": {"points": [[1, 11.0, 5.0, 20.0]], "avg": 11.0}}}
        self.assertTrue(self.harness.diferencas(
            self.harness.mascara(a), self.harness.mascara(b)))
        c = {"apps": [{"app": "wiki", "memory": {"avg": 1.0}}]}
        d = {"apps": [{"app": "wiki", "memory": {"avg": 2.0}}]}
        self.assertTrue(self.harness.diferencas(
            self.harness.mascara(c), self.harness.mascara(d)))

    def test_mascara_serie_de_rede_sem_contar_itens(self):
        # /api/network: cada lado amostra desde a subida; 9 x 10 itens não é
        # divergência. Vazia x cheia e forma errada continuam divergindo.
        a = {"history": [{"t": 1, "rx": 10, "tx": 5}] * 9}
        b = {"history": [{"t": 2, "rx": 20, "tx": 7}] * 10}
        self.assertEqual(self.harness.diferencas(
            self.harness.mascara(a), self.harness.mascara(b)), [])
        self.assertTrue(self.harness.diferencas(
            self.harness.mascara({"history": []}), self.harness.mascara(b)))
        c = {"history": [{"t": 1, "rx": 10}]}
        self.assertTrue(self.harness.diferencas(
            self.harness.mascara(c), self.harness.mascara(b)))

    def test_suggestions_sorteio_compara_forma_nao_apps(self):
        # Sorteio: apps diferentes com a mesma forma passam; forma errada reprova.
        def corpo(ids):
            return json.dumps({"apps": [
                {"id": i, "description": "d", "suggest": True, "installed": False,
                 "port": 8080, "volumes": []} for i in ids]})
        ok, _ = self.harness.confere_suggestions(
            "/api/catalog/suggestions?count=2", corpo(["a", "b"]), corpo(["c", "d"]))
        self.assertTrue(ok)
        ruim = json.dumps({"apps": [
            {"id": "a", "description": "", "suggest": True, "installed": False,
             "port": 8080, "volumes": []}]})
        ok, detalhe = self.harness.confere_suggestions(
            "/api/catalog/suggestions?count=2", corpo(["a", "b"]), ruim)
        self.assertFalse(ok)
        self.assertIn("esperado 2", detalhe)

    def test_diferenca_aponta_o_campo(self):
        diffs = self.harness.diferencas({"x": 1, "y": {"z": 2}}, {"x": 1, "y": {"z": 3, "w": 4}})
        self.assertTrue(any("$.y.z" in d for d in diffs))
        self.assertTrue(any("$.y.w" in d for d in diffs))


if __name__ == "__main__":
    unittest.main()
