"""Página de status do Uptime Kuma no Início: python3 -m unittest discover tests"""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import uptime_kuma  # noqa: E402

CONFIG = {"config": {"title": "Geral"}, "publicGroupList": [
    {"name": "Serviços", "monitorList": [{"id": 1, "name": "Site"}, {"id": 2, "name": "Banco"}]}]}
BEATS = {"heartbeatList": {"1": [{"status": 0}, {"status": 1}], "2": [{"status": 0}]},
         "uptimeList": {"1_24": 0.9995, "2_24": 0.5}}


class Api(unittest.TestCase):
    def test_urls_from_status_page(self):
        config, beats = uptime_kuma._api_urls("https://kuma.exemplo.com/status/geral?x=1")
        self.assertEqual(config, "https://kuma.exemplo.com/api/status-page/geral")
        self.assertEqual(beats, "https://kuma.exemplo.com/api/status-page/heartbeat/geral")

    def test_rejects_other_pages(self):
        with self.assertRaises(uptime_kuma.KumaError):
            uptime_kuma._api_urls("https://kuma.exemplo.com/dashboard")
        with self.assertRaises(uptime_kuma.KumaError):
            uptime_kuma._api_urls("https://kuma.exemplo.com/status/")


class Read(unittest.TestCase):
    def test_monitors_status_and_uptime(self):
        fake = mock.AsyncMock(side_effect=[CONFIG, BEATS])
        with mock.patch.object(uptime_kuma, "_get_json", fake), mock.patch.object(uptime_kuma, "_cache", {}):
            view = asyncio.run(uptime_kuma.status("https://kuma.exemplo.com/status/geral"))
        self.assertEqual(view["title"], "Geral")
        self.assertEqual(view["monitors"], [
            {"name": "Site", "status": "up", "uptime": 99.95},
            {"name": "Banco", "status": "down", "uptime": 50.0},
        ])

    def test_cached_within_a_minute(self):
        fake = mock.AsyncMock(side_effect=[CONFIG, BEATS, CONFIG, BEATS])
        url = "https://kuma.exemplo.com/status/geral"
        with mock.patch.object(uptime_kuma, "_get_json", fake), mock.patch.object(uptime_kuma, "_cache", {}):
            asyncio.run(uptime_kuma.status(url))
            asyncio.run(uptime_kuma.status(url))
        self.assertEqual(fake.await_count, 2)


if __name__ == "__main__":
    unittest.main()
