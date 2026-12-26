"""Conferência do docker-compose.yml e das imagens da Loja: python3 -m unittest discover tests"""
import json
import sys
import unittest
from pathlib import Path

import docker

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import compose_check  # noqa: E402

GOOD = """services:
  memos:
    image: neosmemo/memos:stable
    container_name: memos
    volumes:
      - /srv/stacks/memos/data:/var/opt/memos
"""


class Check(unittest.TestCase):
    def errors(self, text):
        return compose_check.check(text, "memos")["errors"]

    def test_arquivo_certo_nao_tem_erro_nem_aviso(self):
        self.assertEqual(compose_check.check(GOOD, "memos"), {"errors": [], "warnings": []})

    def test_erro_de_sintaxe_diz_a_linha(self):
        problem = self.errors(GOOD.replace("container_name: memos", "container_name: memos: x"))[0]
        self.assertEqual(problem["line"], 4)

    def test_chave_repetida_e_erro(self):
        problem = self.errors(GOOD + "    image: outra:1\n")[0]
        self.assertEqual(problem["line"], 7)
        self.assertIn("duas vezes", problem["message"])

    def test_estrutura_que_o_painel_exige(self):
        for text in ("", "a: 1", "services:", "- a", "services:\n  memos:\n"):
            self.assertTrue(self.errors(text), text)
        self.assertIn("se chamar memos", self.errors(GOOD.replace("  memos:", "  outro:"))[0]["message"])
        self.assertIn("container_name", self.errors(GOOD.replace("container_name: memos", "restart: always"))[0]["message"])
        self.assertIn("image", self.errors(GOOD.replace("image: neosmemo/memos:stable", "build: ."))[0]["message"])

    def test_volume_sem_pasta_do_servidor_vira_aviso(self):
        text = GOOD.replace("/srv/stacks/memos/data:", "dados:") + "volumes:\n  dados:\n"
        self.assertEqual(len(compose_check.check(text, "memos")["warnings"]), 1)

    def test_ancora_do_yaml_continua_valendo(self):
        self.assertEqual(self.errors("x-a: &a\n  restart: always\nservices:\n  memos:\n    <<: *a\n    image: a:1\n    container_name: memos\n"), [])


class LowDisk(unittest.TestCase):
    def test_avisa_abaixo_de_3_gb(self):
        usage = lambda mb: type("Usage", (), {"free": mb * 1024**2})()  # noqa: E731
        self.assertEqual(compose_check.low_disk(usage(3072)), "")
        self.assertIn("770 MB", compose_check.low_disk(usage(770)))
        self.assertIn("2,0 GB", compose_check.low_disk(usage(2048)))


class FakeImages:
    def __init__(self, error=None):
        self.error = error

    def get(self, image):
        raise docker.errors.ImageNotFound("não está no servidor")

    def get_registry_data(self, image):
        if self.error:
            raise self.error


class ImageState(unittest.TestCase):
    def state(self, error=None, image="alist:latest"):
        client = type("Client", (), {"images": FakeImages(error)})()
        return compose_check.image_state(client, image)["state"]

    def test_estado_no_registro(self):
        self.assertEqual(self.state(), "ok")
        self.assertEqual(self.state(docker.errors.APIError("x", explanation="pull access denied for alist, repository does not exist")), "missing")
        self.assertEqual(self.state(docker.errors.NotFound("x", explanation="manifest unknown")), "missing")

    def test_falha_de_rede_nao_acusa_a_imagem(self):
        self.assertEqual(self.state(docker.errors.APIError("x", explanation="dial tcp: i/o timeout")), "unknown")
        self.assertEqual(self.state(TimeoutError()), "unknown")
        self.assertEqual(self.state(image="${IMAGEM}"), "unknown")


class CatalogImages(unittest.TestCase):
    def test_todo_app_conferido_tem_imagem_com_tag_e_existe_no_indice(self):
        images = json.loads((APP / "data/app-images.json").read_text(encoding="utf-8"))
        index = {row[1].lower() for row in json.loads((APP / "data/selfhst-index.json").read_text(encoding="utf-8"))}
        details = json.loads((APP / "data/app-details.json").read_text(encoding="utf-8"))
        for ref, app in images.items():
            self.assertRegex(app["image"], r"^[a-z0-9./_-]+:[\w.-]+$", ref)
            self.assertTrue(all(v.startswith("/") for v in app.get("volumes", [])), ref)
        self.assertLessEqual(set(images), index)
        self.assertFalse(set(images) & set(details))
        self.assertEqual(images["alist"]["image"], "xhofe/alist:latest")
        self.assertEqual(images["amutorrent"]["image"], "g0t3nks/amutorrent:latest")


if __name__ == "__main__":
    unittest.main()
