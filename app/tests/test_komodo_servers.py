"""python -m unittest discover -s tests (dentro de app/)."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import komodo_setup

LOCAL = komodo_setup.PERIPHERY_ADDRESS
REMOTE = "https://192.168.1.20:8120"


class FakeClient:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_call(client, kind, type_name, params):
    if type_name == "ListServers":
        return [
            {"id": "s-local", "name": "Este", "info": {"address": LOCAL, "state": "Ok"}},
            {"id": "s-remote", "name": "Outro", "info": {"address": REMOTE, "state": "NotOk"}},
        ]
    if type_name == "ListStacks":
        return [
            {"name": "sonarr", "info": {"server_id": "s-local"}},
            {"name": "backup", "info": {"server_id": "s-remote"}},
            {"name": "Radarr", "info": {"server_id": "s-local"}},
            {"name": "solto", "info": {}},
        ]
    if type_name == "GetSystemStats":
        return {}
    raise AssertionError(type_name)


class ListServersTest(unittest.TestCase):
    def test_apps_grouped_by_server(self):
        with mock.patch.object(komodo_setup, "_ensure_key", return_value=("k", "s")), \
             mock.patch.object(komodo_setup, "_client", return_value=FakeClient()), \
             mock.patch.object(komodo_setup, "_call", side_effect=fake_call):
            servers = komodo_setup.list_servers()
        by_name = {s["name"]: s for s in servers}
        self.assertEqual(by_name["Este"]["apps"], ["Radarr", "sonarr"])
        self.assertEqual(by_name["Outro"]["apps"], ["backup"])
        self.assertTrue(by_name["Este"]["local"])
        self.assertFalse(by_name["Outro"]["local"])

    def test_server_without_apps_gets_empty_list(self):
        def only_empty(client, kind, type_name, params):
            if type_name == "ListStacks":
                return []
            return fake_call(client, kind, type_name, params)

        with mock.patch.object(komodo_setup, "_ensure_key", return_value=("k", "s")), \
             mock.patch.object(komodo_setup, "_client", return_value=FakeClient()), \
             mock.patch.object(komodo_setup, "_call", side_effect=only_empty):
            servers = komodo_setup.list_servers()
        self.assertTrue(all(s["apps"] == [] for s in servers))



def overview_call(client, kind, type_name, params):
    if type_name == "ListAllDockerContainers":
        return [
            {"server_id": "s-local", "name": "a", "state": "running"},
            {"server_id": "s-local", "name": "b", "state": "exited"},
            {"server_id": "s-remote", "name": "c", "state": "running"},
        ]
    return fake_call(client, kind, type_name, params)


class ServersOverviewTest(unittest.TestCase):
    def _run(self, side_effect):
        with mock.patch.object(komodo_setup, "_ensure_key", return_value=("k", "s")), \
             mock.patch.object(komodo_setup, "_client", return_value=FakeClient()), \
             mock.patch.object(komodo_setup, "_call", side_effect=side_effect):
            return {s["name"]: s for s in komodo_setup.servers_overview()}

    def test_offline_server_has_no_usage_and_others_stay(self):
        by_name = self._run(overview_call)
        self.assertTrue(by_name["Este"]["online"])
        self.assertFalse(by_name["Outro"]["online"])
        self.assertIsNone(by_name["Outro"]["cpu_perc"])
        self.assertEqual(by_name["Este"]["containers"], {"total": 2, "running": 1})
        self.assertEqual(by_name["Outro"]["containers"], {"total": 1, "running": 1})
        self.assertEqual(by_name["Este"]["apps"], 2)

    def test_overview_includes_real_disk_and_address(self):
        def with_stats(client, kind, type_name, params):
            if type_name == "GetSystemStats":
                return {"cpu_perc": 12.5, "mem_used_gb": 4.0, "mem_total_gb": 16.0,
                        "disks": [{"mount": "/", "used_gb": 50, "total_gb": 200},
                                  {"mount": "/data", "used_gb": 10, "total_gb": 100}]}
            return overview_call(client, kind, type_name, params)

        by_name = self._run(with_stats)
        self.assertEqual(by_name["Este"]["disk_used_gb"], 60)
        self.assertEqual(by_name["Este"]["disk_total_gb"], 300)
        self.assertEqual(by_name["Outro"]["address"], REMOTE)
        self.assertIsNone(by_name["Outro"]["disk_used_gb"])

    def test_container_count_failure_is_unknown_not_error(self):
        def failing(client, kind, type_name, params):
            if type_name == "ListAllDockerContainers":
                raise komodo_setup.KomodoError("indisponível")
            return fake_call(client, kind, type_name, params)

        by_name = self._run(failing)
        self.assertIsNone(by_name["Este"]["containers"])
        self.assertEqual(len(by_name), 2)


if __name__ == "__main__":
    unittest.main()


class ServerStatsTest(unittest.TestCase):
    def test_stats_for_online_server_only(self):
        def with_stats(client, kind, type_name, params):
            if type_name == "GetSystemStats":
                assert params == {"server": "s-local"}, params
                return {"cpu_perc": 12.5, "mem_used_gb": 4.0, "mem_total_gb": 16.0,
                        "disks": [{"mount": "/", "used_gb": 50, "total_gb": 200},
                                  {"mount": "/data", "used_gb": 10, "total_gb": 100}]}
            return fake_call(client, kind, type_name, params)

        def ok_local_only(client, kind, type_name, params):
            if type_name == "ListServers":
                servers = fake_call(client, kind, type_name, params)
                servers[1]["info"]["state"] = "NotOk"
                servers[0]["info"]["state"] = "Ok"
                return servers
            return with_stats(client, kind, type_name, params)

        with mock.patch.object(komodo_setup, "_ensure_key", return_value=("k", "s")), \
             mock.patch.object(komodo_setup, "_client", return_value=FakeClient()), \
             mock.patch.object(komodo_setup, "_call", side_effect=ok_local_only):
            servers = {s["name"]: s for s in komodo_setup.list_servers()}
        stats = servers["Este"]["stats"]
        self.assertEqual(stats["cpu_perc"], 12.5)
        self.assertEqual(stats["disk_used_gb"], 60)
        self.assertEqual(stats["disk_total_gb"], 300)
        self.assertIsNone(servers["Outro"]["stats"])

    def test_failed_stats_read_gives_none_not_error(self):
        def failing(client, kind, type_name, params):
            if type_name == "GetSystemStats":
                raise komodo_setup.KomodoError("indisponível")
            return fake_call(client, kind, type_name, params)

        with mock.patch.object(komodo_setup, "_ensure_key", return_value=("k", "s")), \
             mock.patch.object(komodo_setup, "_client", return_value=FakeClient()), \
             mock.patch.object(komodo_setup, "_call", side_effect=failing):
            servers = komodo_setup.list_servers()
        self.assertTrue(all(s["stats"] is None for s in servers))
