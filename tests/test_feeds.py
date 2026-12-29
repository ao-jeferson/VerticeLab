"""Feed RSS do Início: python3 -m unittest discover tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import feeds  # noqa: E402
import home_widgets  # noqa: E402
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Blog</title>
<item><title>Primeiro</title><link>https://ex.com/1</link><pubDate>Mon, 28 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Segundo</title><link>https://ex.com/2</link></item></channel></rss>"""
ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Notas</title>
<entry><title>Um</title><link href="https://ex.com/a"/><updated>2026-12-28T10:00:00Z</updated></entry></feed>"""


class Parse(unittest.TestCase):
    def test_rss(self):
        view = feeds._view(RSS, "application/rss+xml")
        self.assertEqual(view["title"], "Blog")
        self.assertEqual([i["title"] for i in view["items"]], ["Primeiro", "Segundo"])
        self.assertIsNotNone(view["items"][0]["at"])
        self.assertIsNone(view["items"][1]["at"])

    def test_atom(self):
        view = feeds._view(ATOM, "application/atom+xml")
        self.assertEqual(view["items"][0]["link"], "https://ex.com/a")

    def test_json_feed(self):
        body = json.dumps({"title": "JS", "items": [{"title": "X", "url": "https://ex.com/x"}]}).encode()
        self.assertEqual(feeds._view(body, "application/feed+json")["items"][0]["link"], "https://ex.com/x")

    def test_invalid(self):
        with self.assertRaises(feeds.FeedError):
            feeds._view(b"<html><body>oi</body></html>", "text/html")
        with self.assertRaises(feeds.FeedError):
            feeds._view(b"{not json", "application/feed+json")

    def test_limits_items(self):
        many = b"<rss><channel><title>T</title>" + b"<item><title>i</title></item>" * 9 + b"</channel></rss>"
        self.assertEqual(len(feeds._view(many, "")["items"]), feeds.MAX_ITEMS)


class Url(unittest.TestCase):
    def test_only_http_urls(self):
        for bad in ("ftp://x.com/rss", "javascript:alert(1)", "https://x.com/a b", "x.com/rss"):
            with self.assertRaises(ValueError):
                home_widgets._url(bad)
        self.assertEqual(home_widgets._url(" https://x.com/rss.xml "), "https://x.com/rss.xml")


class Endpoint(unittest.TestCase):
    def setUp(self):
        import auth as authn
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for obj, name, file in ((authn, "AUTH_FILE", "auth.json"), (authn, "SESSIONS_FILE", "s.json"), (home_widgets, "FILE", "novo/w.json")):
            patcher = mock.patch.object(obj, name, root / file)
            patcher.start()
            self.addCleanup(patcher.stop)
        authn.ensure_auth_store()
        authn.create_first_admin("chefe", "Senha!Teste9")
        authn.create_user("ana", "Senha!Teste9", "user")
        self.ana = TestClient(main.app)
        self.ana.cookies.set(authn.SESSION_COOKIE, authn.create_session("ana"))

    def test_create_and_read(self):
        r = self.ana.post("/api/widgets", json={"kind": "feed", "target": "https://ex.com/rss", "title": "Notícias"})
        self.assertEqual(r.status_code, 200)
        wid = r.json()["id"]
        fake = {"title": "Blog", "items": [{"title": "A", "link": "https://ex.com/a", "at": None}]}
        with mock.patch.object(feeds, "read", mock.AsyncMock(return_value=fake)):
            r = self.ana.get(f"/api/widgets/{wid}/feed")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["items"][0]["title"], "A")

    def test_bad_url_refused(self):
        r = self.ana.post("/api/widgets", json={"kind": "feed", "target": "file:///etc/passwd"})
        self.assertEqual(r.status_code, 400)

    def test_upstream_error_is_502(self):
        wid = self.ana.post("/api/widgets", json={"kind": "feed", "target": "https://ex.com/rss"}).json()["id"]
        with mock.patch.object(feeds, "read", mock.AsyncMock(side_effect=feeds.FeedError("fora do ar"))):
            r = self.ana.get(f"/api/widgets/{wid}/feed")
        self.assertEqual(r.status_code, 502)


if __name__ == "__main__":
    unittest.main()
