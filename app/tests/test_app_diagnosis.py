"""Rodar em app/: python -m unittest discover tests"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app_diagnosis as d  # noqa: E402


def facts(**over):
    base = {"name": "affine", "exists": True, "status": "running", "health": None, "exit_code": None,
            "restart_count": 0, "finished": False, "expects_route": False, "route": None,
            "port_open": True, "update_available": False}
    base.update(over)
    return base


def ids(result):
    return [c["id"] for c in result["causes"]]


class DiagnoseTest(unittest.TestCase):
    def test_app_saudavel_nao_tem_causa(self):
        r = d.diagnose(facts(route={"found": True, "ok": True, "code": 200}, expects_route=True))
        self.assertEqual((r["state"], r["causes"]), ("ok", []))

    def test_sem_container(self):
        r = d.diagnose(facts(exists=False, status=""))
        self.assertEqual(ids(r), ["missing"])
        self.assertEqual(r["state"], "problem")

    def test_parado_com_codigo_de_saida(self):
        r = d.diagnose(facts(status="exited", exit_code=137, port_open=None))
        self.assertEqual(ids(r), ["stopped"])
        self.assertIn("137", r["causes"][0]["evidence"])

    def test_tarefa_terminada_nao_e_problema(self):
        r = d.diagnose(facts(status="exited", exit_code=0, finished=True, port_open=None))
        self.assertEqual(r["state"], "ok")

    def test_loop_de_reinicio(self):
        r = d.diagnose(facts(status="restarting", restart_count=0))
        self.assertIn("restart_loop", ids(r))
        r = d.diagnose(facts(restart_count=d.RESTART_LOOP))
        self.assertIn("restart_loop", ids(r))

    def test_healthcheck_falhando(self):
        self.assertIn("unhealthy", ids(d.diagnose(facts(health="unhealthy"))))

    def test_porta_recusada_so_com_container_rodando(self):
        self.assertIn("port_closed", ids(d.diagnose(facts(port_open=False))))
        self.assertNotIn("port_closed", ids(d.diagnose(facts(status="exited", exit_code=1, port_open=False))))

    def test_porta_inalcancavel_nao_vira_causa(self):
        self.assertEqual(d.diagnose(facts(port_open=None))["state"], "ok")

    def test_rota_ausente_quando_o_app_espera_dominio(self):
        self.assertIn("route_missing", ids(d.diagnose(facts(expects_route=True, route=None))))
        self.assertNotIn("route_missing", ids(d.diagnose(facts(expects_route=False, route=None))))

    def test_rota_com_502_aponta_app_sem_resposta(self):
        r = d.diagnose(facts(expects_route=True, route={"found": True, "ok": False, "code": 502}))
        self.assertEqual(ids(r), ["route_unreachable"])
        self.assertIn("502", r["causes"][0]["evidence"])

    def test_rota_sem_resposta_nenhuma(self):
        r = d.diagnose(facts(expects_route=True, route={"found": True, "ok": False, "code": 0}))
        self.assertEqual(ids(r), ["route_unreachable"])

    def test_rota_404(self):
        r = d.diagnose(facts(expects_route=True, route={"found": True, "ok": False, "code": 404}))
        self.assertEqual(ids(r), ["route_404"])

    def test_versao_nova_e_so_aviso(self):
        r = d.diagnose(facts(update_available=True))
        self.assertEqual((r["state"], ids(r)), ("attention", ["update"]))

    def test_ordem_da_mais_grave_para_a_menos(self):
        r = d.diagnose(facts(health="unhealthy", port_open=False, update_available=True))
        self.assertEqual(ids(r), ["unhealthy", "port_closed", "update"])

    def test_rotulo_sem_dominio_nao_conta_como_rota(self):
        labels = {"traefik.http.routers.komodo.rule": "Host(`komodo.`)"}
        self.assertFalse(d._rule_domains(labels))
        self.assertTrue(d._rule_domains({"traefik.http.routers.a.rule": "Host(`a.exemplo.com`)"}))


class ProbePortTest(unittest.TestCase):
    attrs = {"Config": {"ExposedPorts": {"8080/tcp": {}}}}

    def test_sem_porta_exposta(self):
        self.assertIsNone(d.probe_port({}, {"net": {"IPAddress": "172.18.0.2"}}))

    def test_sem_ip_nenhum(self):
        self.assertIsNone(d.probe_port(self.attrs, {"net": {"IPAddress": ""}}))

    def test_conexao_aceita(self):
        conn = mock.MagicMock()
        with mock.patch.object(d.socket, "create_connection", return_value=conn) as cc:
            self.assertTrue(d.probe_port(self.attrs, {"net": {"IPAddress": "172.18.0.2"}}))
        cc.assert_called_once_with(("172.18.0.2", 8080), timeout=d.PORT_TIMEOUT)

    def test_recusada_vira_falso(self):
        with mock.patch.object(d.socket, "create_connection", side_effect=ConnectionRefusedError()):
            self.assertIs(d.probe_port(self.attrs, {"net": {"IPAddress": "172.18.0.2"}}), False)

    def test_inalcancavel_vira_none(self):
        with mock.patch.object(d.socket, "create_connection", side_effect=TimeoutError()):
            self.assertIsNone(d.probe_port(self.attrs, {"net": {"IPAddress": "172.18.0.2"}}))


if __name__ == "__main__":
    unittest.main()


class EnrichedTest(unittest.TestCase):
    def test_oom_e_achado_critico_com_fonte_e_acoes_em_ordem_de_risco(self):
        r = d.diagnose(facts(status="exited", exit_code=137, oom_killed=True, port_open=None))
        oom = [c for c in r["causes"] if c["id"] == "oom"][0]
        self.assertEqual((oom["severity"], oom["source"]), ("critical", "docker"))
        risks = [a["risk"] for a in oom["actions"]]
        self.assertEqual(risks, sorted(risks, key={"safe": 0, "medium": 1, "destructive": 2}.get))

    def test_erro_do_log_vira_achado_com_fonte_log_e_ultima_linha(self):
        problem = {"id": "permissao", "titulo": "Sem permissão", "explicacao": "Pasta do root.",
                   "passos": [{"onde": "recriar", "texto": "Recriar."}]}
        r = d.diagnose(facts(status="exited", exit_code=1, port_open=None,
                             log_problems=[problem], last_error="Permission denied: /data"))
        cause = [c for c in r["causes"] if c["id"] == "log_permissao"][0]
        self.assertEqual(cause["source"], "log")
        self.assertIn("Permission denied", cause["evidence"])
        self.assertEqual(cause["actions"][0]["target"], "logs")
        self.assertTrue(cause["actions"][-1]["confirm"])

    def test_dependencia_parada_e_pressao_de_memoria(self):
        r = d.diagnose(facts(dependencies=[{"name": "app-db", "service": "db", "status": "exited"}],
                             resources={"cpu_percent": 10.0, "memory_percent": 95.0}))
        self.assertIn("dependency_down", ids(r))
        mem = [c for c in r["causes"] if c["id"] == "memory_pressure"][0]
        self.assertEqual((mem["level"], mem["source"]), ("attention", "stats"))

    def test_sem_leitura_nao_inventa_achado(self):
        r = d.diagnose(facts(networks=None, resources=None, dependencies=[], log_problems=[]))
        self.assertEqual(r["state"], "ok")
        r = d.diagnose(facts(networks=[]))
        self.assertIn("no_network", ids(r))

    def test_fatos_resumidos_vao_na_resposta(self):
        r = d.diagnose(facts(image="affine:1.0", image_version="1.0",
                             mounts=[{"type": "volume", "source": "dados", "destination": "/data", "rw": True}]))
        self.assertEqual(r["facts"]["image"], "affine:1.0")
        self.assertEqual(r["facts"]["mounts"][0]["destination"], "/data")

    def test_ultima_linha_de_erro_ignora_cor_e_linha_comum(self):
        logs = "subiu ok\n\x1b[31mFATAL: password authentication failed\x1b[0m\npronto\n"
        self.assertEqual(d._last_error_line(logs), "FATAL: password authentication failed")
        self.assertEqual(d._last_error_line("tudo certo\n"), "")
