"""python -m unittest discover tests (dentro de app/)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import multihost


class NormalizeTest(unittest.TestCase):
    def test_keeps_only_listed_servers_and_sorts_by_host(self):
        items = [
            {"server_id": "s2", "name": "immich", "image": "immich:1", "state": "running", "status": "Up"},
            {"server_id": "local", "name": "traefik", "state": "running"},
            {"server_id": "s1", "name": "kopia", "state": "exited"},
        ]
        out = multihost.normalize(items, {"s1": "Dell", "s2": "IdeaPad"})
        self.assertEqual([c["host"] for c in out], ["Dell", "IdeaPad"])
        self.assertEqual(out[1]["image"], "immich:1")

    def test_drops_items_without_name_or_wrong_shape(self):
        items = ["x", {"server_id": "s1", "name": "  "}, {"server_id": "s1", "name": "ok"}]
        out = multihost.normalize(items, {"s1": "Dell"})
        self.assertEqual([c["name"] for c in out], ["ok"])

    def test_empty_input(self):
        self.assertEqual(multihost.normalize(None, {"s1": "Dell"}), [])
        self.assertEqual(multihost.normalize([], {}), [])


if __name__ == "__main__":
    unittest.main()
