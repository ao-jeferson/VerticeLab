"""Paridade de arquivo: o Python lê o mesmo tests/fixtures/home_widgets_arquivo.json que o Rust lê.

Se o formato mudar de um lado só, um dos dois testes quebra.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import home_widgets  # noqa: E402

FIXTURE = RAIZ / "tests" / "fixtures" / "home_widgets_arquivo.json"


class ParidadeDeArquivo(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.file = self.dir / "home-widgets.json"
        shutil.copy(FIXTURE, self.file)
        self.patch = mock.patch.object(home_widgets, "FILE", self.file)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_python_le_o_arquivo_gravado_pelo_formato_comum(self):
        esperado = json.loads(FIXTURE.read_text(encoding="utf-8"))["conta-exemplo"]
        lidos = home_widgets.read("conta-exemplo")
        self.assertEqual([w["kind"] for w in lidos], [w["kind"] for w in esperado])
        self.assertEqual(lidos, esperado)

    def test_gravacao_preserva_campos_desconhecidos(self):
        dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
        dados["conta-exemplo"][0]["campo_do_futuro"] = "x"
        self.file.write_text(json.dumps(dados), encoding="utf-8")
        home_widgets.set_span("conta-exemplo", dados["conta-exemplo"][0]["id"], 1)
        depois = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(depois["conta-exemplo"][0]["campo_do_futuro"], "x")

    def test_validacao_bate_com_o_fixture_do_rust(self):
        casos = json.loads((RAIZ / "tests" / "fixtures" / "home_widgets_validacao.json").read_text(encoding="utf-8"))["cases"]
        for c in casos:
            with self.subTest(kind=c["kind"], title=c["title"], target=c["target"]):
                if c["ok"]:
                    home_widgets.add("c", c["kind"], title=c["title"], target=c["target"])
                else:
                    with self.assertRaises(ValueError) as ctx:
                        home_widgets.add("c", c["kind"], title=c["title"], target=c["target"])
                    self.assertEqual(str(ctx.exception), c["detail"])


if __name__ == "__main__":
    unittest.main()
