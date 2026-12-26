"""Ícones dos apps, com o catálogo do repositório: python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import app_icons  # noqa: E402
import catalog  # noqa: E402

APPS = catalog.parse(catalog.BUNDLED.read_bytes())
DETAILS = {k: a for k, a in APPS.items() if a["origin"] == "curado"}
IDS = catalog.icon_ids(catalog.BUNDLED.read_bytes())
KNOWN = app_icons.by_image(DETAILS)


class Icons(unittest.TestCase):
    def icon(self, name, image):
        return app_icons.icon_id(name, image, IDS, KNOWN)

    def test_imagens_com_nome_diferente_do_catalogo(self):
        for image, icon in {
            "adguard/adguardhome:latest": "adguard-home",
            "docker.io/adguard/adguardhome@sha256:abc": "adguard-home",
            "ghcr.io/dgtlmoon/changedetection.io:0.50": "changedetection",
            "jgraph/drawio": "draw-io",
            "ghcr.io/moghtech/komodo-core:1.19.5": "komodo",
            "ghcr.io/moghtech/komodo-periphery:1.19.5": "komodo",
            "ghcr.io/immich-app/immich-server:v1": "immich",
            "postgres:16-alpine": "postgresql",
            "mongo:7": "mongodb",
            "registry.local:5000/jellyfin/jellyfin:10": "jellyfin",
        }.items():
            self.assertEqual(self.icon("qualquer-nome", image), icon, image)

    def test_todo_app_conferido_acha_o_proprio_icone(self):
        for app_id, details in DETAILS.items():
            self.assertEqual(self.icon(app_id, details["image"]), app_id)
            self.assertIn(self.icon("outro", details["image"]), IDS, app_id)

    def test_sem_app_no_catalogo_usa_o_nome_da_imagem(self):
        self.assertEqual(self.icon("sem-app-aqui", "minha/coisa-propria:1"), "coisa-propria")
        self.assertEqual(self.icon("sem-app-aqui", ""), "docker")


if __name__ == "__main__":
    unittest.main()
