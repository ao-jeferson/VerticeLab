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


if __name__ == "__main__":
    unittest.main()
