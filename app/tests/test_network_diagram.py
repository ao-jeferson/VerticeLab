"""python -m unittest discover -s tests (dentro de app/)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import network_diagram as nd


def dev(i, kind="computer", parent="", ip="", name=None):
    return {"id": i, "name": name or i, "kind": kind, "ip": ip, "parent": parent, "note": ""}


class NetworkDiagramTest(unittest.TestCase):
    def test_accepts_tree_and_cleans_fields(self):
        out = nd.validate([dev("modem1", "modem"), dev("router1", "router", "modem1", "192.168.0.1")])
        self.assertEqual(out[1]["ip"], "192.168.0.1")

    def test_rejects_unknown_kind_bad_ip_and_missing_parent(self):
        with self.assertRaises(nd.DiagramError):
            nd.validate([dev("a1", "toaster")])
        with self.assertRaises(nd.DiagramError):
            nd.validate([dev("a1", ip="999.1.1.1")])
        with self.assertRaises(nd.DiagramError):
            nd.validate([dev("a1", parent="zzz9999")])

    def test_rejects_cycles_and_self_parent(self):
        with self.assertRaises(nd.DiagramError):
            nd.validate([dev("aaaaaa", parent="aaaaaa")])
        with self.assertRaises(nd.DiagramError):
            nd.validate([dev("aaaaaa", parent="bbbbbb"), dev("bbbbbb", parent="aaaaaa")])

    def test_rejects_too_many_and_duplicates(self):
        with self.assertRaises(nd.DiagramError):
            nd.validate([dev(f"d{i:05d}x") for i in range(nd.MAX_DEVICES + 1)])
        with self.assertRaises(nd.DiagramError):
            nd.validate([dev("aaaaaa"), dev("aaaaaa")])

    def test_group_and_speed(self):
        out = nd.validate([dict(dev("modem1", "modem"), group="LAN", speed="1G")])
        self.assertEqual((out[0]["group"], out[0]["speed"]), ("LAN", "1G"))
        with self.assertRaises(nd.DiagramError):
            nd.validate([dict(dev("modem1"), speed="999G")])
        with self.assertRaises(nd.DiagramError):
            nd.validate([dict(dev("modem1"), group="x" * 21)])

    def test_port_and_trunk(self):
        out = nd.validate([dict(dev("pc1000", "computer"), port="5", trunk=True)])
        self.assertEqual((out[0]["port"], out[0]["trunk"]), (5, True))
        self.assertIsNone(nd.validate([dev("pc1000")])[0]["port"])
        with self.assertRaises(nd.DiagramError):
            nd.validate([dict(dev("pc1000"), port="0")])
        with self.assertRaises(nd.DiagramError):
            nd.validate([dict(dev("pc1000"), port="abc")])

    def test_position_is_optional_and_bounded(self):
        out = nd.validate([dict(dev("pc1000"), x="120.456", y=40)])
        self.assertEqual((out[0]["x"], out[0]["y"]), (120.5, 40.0))
        self.assertIsNone(nd.validate([dev("pc1000")])[0]["x"])
        with self.assertRaises(nd.DiagramError):
            nd.validate([dict(dev("pc1000"), x=99999)])

    def test_load_returns_empty_on_broken_json(self):
        self.assertEqual(nd.load("{não é json"), [])
        self.assertEqual(nd.load(None), [])



if __name__ == "__main__":
    unittest.main()
