import tempfile
import unittest
from pathlib import Path

import os
os.environ.setdefault("VERTICELAB_DATA_DIR", tempfile.mkdtemp())

import stores  # noqa: E402


class AddTest(unittest.TestCase):
    def test_accepts_public_repo_and_rejects_others(self):
        self.assertEqual(stores.URL_RE.fullmatch("https://github.com/a/b").group(2), "a")
        self.assertIsNone(stores.URL_RE.fullmatch("https://github.com/a/../b"))
        self.assertIsNone(stores.URL_RE.fullmatch("http://github.com/a/b"))


class CasaOSReaderTest(unittest.TestCase):
    def test_reads_main_service_and_drops_build_apps(self):
        root = Path(tempfile.mkdtemp())
        app = root / "Apps" / "Demo"
        app.mkdir(parents=True)
        (app / "docker-compose.yml").write_text(
            """
name: demo
services:
  demo:
    image: example/demo:1.2
    container_name: demo
    ports:
      - target: 8080
        published: "3000"
    volumes:
      - type: bind
        source: /DATA/AppData/$AppID/data
        target: /data
    environment:
      TZ: $TZ
x-casaos:
  main: demo
  port_map: "3000"
  title:
    en_US: Demo
""",
            encoding="utf-8",
        )
        raw = stores._casaos(root, "Demo")
        found = stores.adapt(raw, {"Apps/Demo/docker-compose.yml"}, "https://github.com/x/y/")
        self.assertEqual(found["id"], "demo")
        self.assertEqual(found["port"], 8080)
        self.assertEqual(found["services"]["demo"]["volumes"], ["/srv/stacks/demo/data:/data"])
        self.assertEqual(found["services"]["demo"]["image"], "example/demo:1.2")

    def test_refuses_build_and_unknown_variables(self):
        raw = {"id": "x", "name": "X", "services": {"x": {"image": "a/b:1", "build": "."}}, "main": "x", "port": "80", "known": {}}
        with self.assertRaises(stores.Unfit):
            stores.adapt(raw, set(), "https://github.com/x/y/")
        raw = {"id": "x", "name": "X", "services": {"x": {"image": "a/b:1", "environment": {"K": "${MISTERIO}"}}}, "main": "x", "port": "80", "known": {}}
        with self.assertRaises(stores.Unfit):
            stores.adapt(raw, set(), "https://github.com/x/y/")


if __name__ == "__main__":
    unittest.main()
