"""Pastas de dados dos apps: python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_data  # noqa: E402

OLD = """services:
  jellyfin:
    image: x
    volumes:
      - /srv/stacks/jellyfin/data:/data
"""


class Mounts(unittest.TestCase):
    def test_cada_pasta_do_container_ganha_uma_pasta_do_app(self):
        self.assertEqual(
            app_data.mounts("radarr", ["/config", "/downloads"]),
            {"/config": "/srv/stacks/radarr/config", "/downloads": "/srv/stacks/radarr/downloads"},
        )

    def test_nomes_repetidos_nao_dividem_a_mesma_pasta(self):
        got = app_data.mounts("x", ["/a/data", "/b/data"])
        self.assertEqual(sorted(got.values()), ["/srv/stacks/x/a-data", "/srv/stacks/x/b-data"])

    def test_pasta_oculta_fica_visivel_no_servidor(self):
        self.assertEqual(app_data.mounts("n8n", ["/home/node/.n8n"]), {"/home/node/.n8n": "/srv/stacks/n8n/n8n"})

    def test_republicar_mantem_as_pastas_que_ja_existiam(self):
        old = {"/config": "/mnt/hd/jellyfin", "/data": "/srv/stacks/jellyfin/data"}
        self.assertEqual(app_data.mounts("jellyfin", ["/config"], old), old)

    def test_nunca_divide_pasta_com_montagem_antiga(self):
        got = app_data.mounts("uptime-kuma", ["/app/data"], {"/data": "/srv/stacks/uptime-kuma/data"})
        self.assertEqual(got["/app/data"], "/srv/stacks/uptime-kuma/app-data")


class VersionRisk(unittest.TestCase):
    """O que acontece com os dados ao trocar o docker-compose.yml publicado por outro do histórico."""

    def test_dados_so_no_container_somem_na_troca(self):
        self.assertEqual(
            app_data.version_risk(["/app/data"], {"/data": "/s/data"}, {"/data": "/s/data"}, True),
            {"lost": ["/app/data"], "hidden": []},
        )

    def test_versao_antiga_sem_a_pasta_abre_o_app_sem_os_dados(self):
        self.assertEqual(
            app_data.version_risk(["/app/data"], {"/app/data": "/s/app"}, {"/data": "/s/data"}, True),
            {"lost": [], "hidden": ["/app/data"]},
        )

    def test_pasta_montada_nas_duas_versoes_nao_pede_confirmacao(self):
        both = {"/app/data": "/s/app"}
        self.assertIsNone(app_data.version_risk(["/app/data"], both, both, True))

    def test_sem_container_nao_ha_o_que_perder(self):
        self.assertIsNone(app_data.version_risk(["/app/data"], {}, {"/app/data": "/s/app"}, False))


class ReadCompose(unittest.TestCase):
    def test_le_as_montagens_do_servico(self):
        self.assertEqual(app_data.service_mounts(OLD, "jellyfin"), {"/data": "/srv/stacks/jellyfin/data"})

    def test_formato_longo_e_modo(self):
        text = "services:\n  a:\n    volumes:\n      - {type: bind, source: /h, target: /c}\n      - /x:/y:ro\n"
        self.assertEqual(app_data.service_mounts(text, "a"), {"/c": "/h", "/y": "/x"})

    def test_compose_ilegivel_ou_sem_servico(self):
        self.assertEqual(app_data.service_mounts("services: [", "a"), {})
        self.assertEqual(app_data.service_mounts("", "a"), {})


class Unsaved(unittest.TestCase):
    def test_aponta_pastas_que_nao_estao_guardadas(self):
        self.assertEqual(app_data.unsaved(["/config"], {"/data": "/h"}), ["/config"])
        self.assertEqual(app_data.unsaved(["/config"], {"/config": "/h"}), [])

    def test_montagem_da_pasta_mae_ja_guarda(self):
        self.assertEqual(app_data.unsaved(["/data/db"], {"/data": "/h"}), [])

    def test_comandos_param_e_copiam_sem_apagar(self):
        cmds = app_data.copy_commands("jellyfin", ["/config"], {})
        self.assertEqual(cmds, [
            "sudo docker stop jellyfin",
            "sudo mkdir -p /srv/stacks/jellyfin/config",
            "sudo docker cp -a jellyfin:/config/. /srv/stacks/jellyfin/config/",
        ])


class Validate(unittest.TestCase):
    def test_recusa_caminhos_perigosos(self):
        for bad in ["config", "/", "/a/../b", "/a b", "/a:ro", "/etc\n- /:/host", "/proc", "/var/run/docker.sock"]:
            with self.subTest(bad), self.assertRaises(ValueError):
                app_data.clean([bad])

    def test_limpa_barra_final_e_repetidos(self):
        self.assertEqual(app_data.clean(["/config/", "/config", " /data "]), ["/config", "/data"])


if __name__ == "__main__":
    unittest.main()
