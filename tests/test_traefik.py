"""O painel do Traefik não pode abrir pelo domínio: python3 -m unittest discover tests"""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import docker
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import infra_apply  # noqa: E402

RULE = "traefik.http.routers.traefik.rule"


class TraefikDashboardTest(unittest.TestCase):
    def close(self, labels, code=0):
        client = mock.Mock()
        if labels is None:
            client.containers.get.side_effect = docker.errors.NotFound("x")
        else:
            client.containers.get.return_value.labels = labels
        done = subprocess.CompletedProcess([], code, "", "sem rede")
        with mock.patch.object(infra_apply.docker, "from_env", return_value=client), \
                mock.patch.object(infra_apply, "run_compose", return_value=done) as compose:
            try:
                return infra_apply.close_traefik_dashboard(), compose
            except RuntimeError as exc:
                return exc, compose

    def test_recreates_only_the_old_route(self):
        closed, compose = self.close({RULE: "Host(`traefik.exemplo.com`)"})
        self.assertTrue(closed)
        compose.assert_called_once_with("up", "-d", "--force-recreate", "--no-deps", "traefik")
        for labels in (None, {}, {RULE: "Path(`/api/http/routers`)"}):
            closed, compose = self.close(labels)
            self.assertFalse(closed)
            compose.assert_not_called()

    def test_reports_a_failed_recreate(self):
        error, _ = self.close({RULE: "Host(`traefik.exemplo.com`)"}, code=1)
        self.assertIn("sem rede", str(error))

    def test_infra_keeps_the_api_internal(self):
        compose = yaml.safe_load((ROOT / "infra/docker-compose.yml").read_text())
        labels = dict(item.split("=", 1) for item in compose["services"]["traefik"]["labels"])
        self.assertEqual(labels["traefik.http.routers.traefik.entrypoints"], "traefik")
        self.assertNotIn("Host", labels[RULE])
        self.assertNotIn("ports", compose["services"]["traefik"])
        static = yaml.safe_load((ROOT / "infra/traefik/traefik.yml").read_text())
        self.assertEqual(static["api"], {"dashboard": False, "insecure": False})

    def test_traefik_auth_uses_the_admin_htpasswd(self):
        # Mesmo arquivo do Kopia: usuário e hash bcrypt da senha do administrador.
        compose = yaml.safe_load((ROOT / "infra/docker-compose.yml").read_text())
        service = compose["services"]["traefik"]
        labels = dict(item.split("=", 1) for item in service["labels"])
        self.assertEqual(labels["traefik.http.middlewares.admin-auth.basicauth.usersfile"], "/etc/traefik/auth/htpasswd")
        self.assertIn("${VERTICELAB_HOST_INFRA}/kopia:/etc/traefik/auth:ro", service["volumes"])
        kopia_mount = "${VERTICELAB_HOST_INFRA}/kopia:/app/auth:ro"
        self.assertIn(kopia_mount, compose["services"]["kopia"]["volumes"])
        # O dashboard segue desligado e sem rota pública.
        self.assertNotIn("admin-auth", labels.get(RULE, ""))
        self.assertNotIn("traefik.http.routers.traefik.middlewares", labels)
        self.assertNotIn("Host", labels[RULE])


if __name__ == "__main__":
    unittest.main()
