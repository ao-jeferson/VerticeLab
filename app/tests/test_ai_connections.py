"""python -m unittest discover -s tests (dentro de app/). [IA]"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ai_connections as conns
import ai_providers as providers
from ai_providers import ConfigError

SECRET = "sk-teste-segredo-12345"


def _responder(status=200, body=None, error=None, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(request)
        if error is not None:
            raise error
        return httpx.Response(status, json=body if body is not None else {"data": []})
    return handler


class ProvidersTest(unittest.TestCase):
    def use(self, handler):
        providers._transport = httpx.MockTransport(handler)
        self.addCleanup(setattr, providers, "_transport", None)

    def test_openai_lists_sorted_models_with_bearer(self):
        seen = []
        self.use(_responder(body={"data": [{"id": "qwen"}, {"id": "llama"}, {"id": "llama"}]}, seen=seen))
        state, _, models = providers.list_models("openai", "http://192.168.0.10:1234/v1", SECRET)
        self.assertEqual(state, providers.LIGADO)
        self.assertEqual(models, ["llama", "qwen"])
        self.assertEqual(str(seen[0].url), "http://192.168.0.10:1234/v1/models")
        self.assertEqual(seen[0].headers["authorization"], f"Bearer {SECRET}")

    def test_openai_without_key_sends_no_auth_header(self):
        seen = []
        self.use(_responder(seen=seen))
        providers.list_models("openai", "http://ollama:11434/v1")
        self.assertNotIn("authorization", seen[0].headers)

    def test_anthropic_uses_native_headers_and_strips_v1(self):
        seen = []
        self.use(_responder(body={"data": [{"id": "claude-x"}]}, seen=seen))
        state, _, models = providers.list_models("anthropic", "https://api.anthropic.com/v1", SECRET)
        self.assertEqual(state, providers.LIGADO)
        self.assertEqual(models, ["claude-x"])
        self.assertEqual(str(seen[0].url), "https://api.anthropic.com/v1/models?limit=100")
        self.assertEqual(seen[0].headers["x-api-key"], SECRET)
        self.assertEqual(seen[0].headers["anthropic-version"], providers.ANTHROPIC_VERSION)

    def test_anthropic_without_key_is_refused_before_any_request(self):
        seen = []
        self.use(_responder(seen=seen))
        state, _, _ = providers.list_models("anthropic", "", "")
        self.assertEqual(state, providers.RECUSADA)
        self.assertEqual(seen, [])

    def test_status_mapping(self):
        cases = [
            (401, providers.RECUSADA),
            (404, providers.RECUSADA),
            (400, providers.RECUSADA),
            (503, providers.INDISPONIVEL),
            (429, providers.INDISPONIVEL),
        ]
        for code, expected in cases:
            with self.subTest(code=code):
                self.use(_responder(status=code))
                self.assertEqual(providers.list_models("openai", "http://h:1/v1")[0], expected)

    def test_network_errors_map_to_states(self):
        self.use(_responder(error=httpx.ConnectError("recusada")))
        self.assertEqual(providers.list_models("openai", "http://h:1/v1")[0], providers.INDISPONIVEL)
        self.use(_responder(error=httpx.ReadTimeout("demorou")))
        self.assertEqual(providers.list_models("openai", "http://h:1/v1")[0], providers.SEM_RESPOSTA)

    def test_unexpected_body_is_refused(self):
        self.use(_responder(body={"outra": 1}))
        self.assertEqual(providers.list_models("openai", "http://h:1/v1")[0], providers.RECUSADA)

    def test_url_rules(self):
        for bad in ("ftp://h", "h:1/v1", "http://", "http://user:senha@h/v1", "http://h:99999/v1"):
            with self.subTest(url=bad), self.assertRaises(ConfigError):
                providers.normalize_base_url("openai", bad)
        self.assertEqual(providers.normalize_base_url("openai", " http://h:1/v1/ "), "http://h:1/v1")
        self.assertEqual(providers.normalize_base_url("anthropic", ""), providers.ANTHROPIC_BASE)


class ConnectionsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for name, value in (("CONFIG_FILE", self.dir / "ai-connections.json"), ("KEYS_FILE", self.dir / "ai-keys.json")):
            patcher = mock.patch.object(conns, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.dict(conns._status, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        providers._transport = httpx.MockTransport(_responder(body={"data": [{"id": "m1"}]}))
        self.addCleanup(setattr, providers, "_transport", None)

    def files_text(self):
        return "".join(p.read_text(encoding="utf-8") for p in self.dir.iterdir())

    def test_key_is_stored_apart_with_private_mode_and_never_returned(self):
        created = conns.create({"name": "LM Studio", "kind": "openai", "base_url": "http://h:1234/v1", "api_key": SECRET})
        self.assertTrue(created["has_key"])
        self.assertNotIn(SECRET, json.dumps(conns.public_view()))
        self.assertNotIn(SECRET, (self.dir / "ai-connections.json").read_text(encoding="utf-8"))
        self.assertEqual((self.dir / "ai-keys.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.dir / "ai-connections.json").stat().st_mode & 0o777, 0o600)

    def test_update_keeps_key_when_absent_and_removes_on_empty(self):
        conn = conns.create({"name": "OpenAI", "kind": "openai", "base_url": "https://api.openai.com/v1", "api_key": SECRET})
        kept = conns.update(conn["id"], {"name": "OpenAI casa", "model": "gpt-x"})
        self.assertTrue(kept["has_key"])
        self.assertEqual(kept["model"], "gpt-x")
        removed = conns.update(conn["id"], {"api_key": ""})
        self.assertFalse(removed["has_key"])

    def test_anthropic_needs_a_key(self):
        with self.assertRaises(ConfigError):
            conns.create({"name": "Claude", "kind": "anthropic", "base_url": "", "api_key": ""})

    def test_delete_removes_connection_and_key(self):
        conn = conns.create({"name": "Local", "kind": "openai", "base_url": "http://h:1/v1", "api_key": SECRET})
        conns.delete(conn["id"])
        self.assertEqual(conns.public_view()["connections"], [])
        self.assertNotIn(SECRET, self.files_text())
        with self.assertRaises(KeyError):
            conns.delete(conn["id"])

    def test_limit_of_connections(self):
        for i in range(conns.MAX_CONNECTIONS):
            conns.create({"name": f"c{i}", "kind": "openai", "base_url": "http://h:1/v1"})
        with self.assertRaises(ConfigError):
            conns.create({"name": "extra", "kind": "openai", "base_url": "http://h:1/v1"})

    def test_check_reports_ligado_with_models(self):
        conn = conns.create({"name": "Local", "kind": "openai", "base_url": "http://h:1/v1"})
        view = conns.check(conn["id"])
        self.assertEqual(view["state"], providers.LIGADO)
        self.assertEqual(view["models"], ["m1"])
        self.assertIsNotNone(view["checked_at"])

    def test_failure_backs_off_and_success_resets_it(self):
        conn = conns.create({"name": "Local", "kind": "openai", "base_url": "http://h:1/v1"})
        providers._transport = httpx.MockTransport(_responder(error=httpx.ConnectError("x")))
        first = conns.check(conn["id"])
        self.assertEqual(first["state"], providers.INDISPONIVEL)
        second = conns.check(conn["id"])
        self.assertEqual(second["state"], providers.INDISPONIVEL)
        self.assertEqual(conns._status[conn["id"]]["failures"], 2)
        self.assertEqual(conns._delay(providers.INDISPONIVEL, 1), conns.CHECK_INTERVAL)
        self.assertEqual(conns._delay(providers.INDISPONIVEL, 2), conns.CHECK_INTERVAL * 2)
        self.assertEqual(conns._delay(providers.INDISPONIVEL, 50), conns.RETRY_MAX)
        providers._transport = httpx.MockTransport(_responder())
        self.assertEqual(conns.check(conn["id"])["state"], providers.LIGADO)
        self.assertEqual(conns._status[conn["id"]]["failures"], 0)

    def test_check_due_runs_new_and_overdue_only(self):
        conn = conns.create({"name": "Local", "kind": "openai", "base_url": "http://h:1/v1"})
        self.assertEqual(conns.check_due(now=1000.0), [conn["id"]])
        self.assertEqual(conns.check_due(now=1000.0 + 1), [])
        later = conns._status[conn["id"]]["next_at"]
        self.assertEqual(conns.check_due(now=later + 1), [conn["id"]])

    def test_editing_a_connection_clears_its_old_state(self):
        conn = conns.create({"name": "Local", "kind": "openai", "base_url": "http://h:1/v1"})
        conns.check(conn["id"])
        conns.update(conn["id"], {"base_url": "http://outro:1/v1"})
        self.assertEqual(conns.public_view()["connections"][0]["state"], "nao_verificado")


if __name__ == "__main__":
    unittest.main()
