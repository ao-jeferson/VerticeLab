"""Widget do Trello: o ID da lista é conferido, a chave vem do módulo de credenciais e o navegador não a recebe.

Rodar dentro de app/: python -m unittest discover -s tests
"""

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import home_widgets
import trello

LIST = "5f0c1a2b3c4d5e6f7a8b9c0d"


class CheckListIdTest(unittest.TestCase):
    def test_aceita_id_de_24_hex(self):
        self.assertEqual(trello.check_list_id(f"  {LIST} "), LIST)

    def test_recusa_outros_textos(self):
        for bad in ("", "abc", LIST + "0", "5F0C1A2B3C4D5E6F7A8B9C0D", "../../x"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                trello.check_list_id(bad)


class CardsTest(unittest.TestCase):
    def test_sem_credenciais_nao_chama_o_servico(self):
        with mock.patch.object(trello.credentials, "reveal", return_value=""), \
                mock.patch.object(trello.httpx, "AsyncClient") as client:
            with self.assertRaises(trello.TrelloError) as ctx:
                asyncio.run(trello.cards(LIST))
        self.assertIn("Chaves e credenciais", str(ctx.exception))
        client.assert_not_called()


class HomeWidgetTrelloTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(home_widgets, "FILE", Path(self.dir.name) / "home-widgets.json")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.dir.cleanup()

    def test_guarda_so_o_id_da_lista(self):
        item = home_widgets.add("ana", "trello", "Tarefas", LIST)
        self.assertEqual(item["kind"], "trello")
        self.assertEqual(item["target"], LIST)
        self.assertEqual(item["title"], "Tarefas")
        self.assertNotIn("key", str(item).lower())

    def test_id_invalido_nao_grava(self):
        with self.assertRaises(ValueError):
            home_widgets.add("ana", "trello", "Tarefas", "nao-e-id")
        self.assertEqual(home_widgets.read("ana"), [])


if __name__ == "__main__":
    unittest.main()
