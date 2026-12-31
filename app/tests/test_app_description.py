import os
import tempfile
import unittest
from unittest import mock

import app_description as d


class Descricao(unittest.TestCase):
    def test_manual_vence(self):
        r = d.resolve("catálogo", {"org.opencontainers.image.description": "label"}, " manual ")
        self.assertEqual(r, {"description": "manual", "description_source": "manual"})

    def test_catalogo_antes_do_rotulo(self):
        r = d.resolve("Do catálogo", {"org.opencontainers.image.description": "label"})
        self.assertEqual(r["description_source"], "catalog")

    def test_rotulo_oci(self):
        r = d.resolve("", {"org.opencontainers.image.description": " Faz  coisas "})
        self.assertEqual(r, {"description": "Faz coisas", "description_source": "label"})

    def test_vazio_honesto(self):
        self.assertEqual(d.resolve("", {}), {"description": "", "description_source": ""})

    def test_manual_ida_e_volta(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": tmp}):
            d.save_manual("booklore", "Biblioteca de livros")
            self.assertEqual(d.load_manual(), {"booklore": "Biblioteca de livros"})
            d.save_manual("booklore", "")
            self.assertEqual(d.load_manual(), {})


if __name__ == "__main__":
    unittest.main()
