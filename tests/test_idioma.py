"""Idiomas da conta: inglês por padrão em conta nova, português em conta antiga. python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import auth  # noqa: E402


class Idioma(unittest.TestCase):
    def test_idiomas_suportados(self):
        self.assertEqual(set(auth.SUPPORTED_LANGUAGES), {"en", "pt-BR", "es"})
        self.assertEqual(auth.DEFAULT_LANGUAGE, "en")

    def test_idioma_invalido_recusado(self):
        with self.assertRaises(ValueError):
            auth.check_language("fr")

    def test_conta_antiga_sem_idioma_fica_em_portugues(self):
        with mock.patch.object(auth, "_read_store", return_value={"users": {"velho": {"role": "admin"}}}):
            users = auth.list_users()
        self.assertEqual(users[0]["language"], "pt-BR")

    def test_usuario_novo_comeca_em_ingles(self):
        store = {"users": {}}
        with mock.patch.object(auth, "_read_store", return_value=store), mock.patch.object(auth, "_write_store"):
            auth.create_user("ana", "senha-forte-1", "user")
        self.assertEqual(store["users"]["ana"]["language"], "en")


if __name__ == "__main__":
    unittest.main()
