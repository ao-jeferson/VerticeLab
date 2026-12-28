"""python -m unittest discover -s tests (dentro de app/)."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import host_admin
from host_helper import Result

SAMPLE = """journal=350000000
apt_cache=12000
autoremove=3
tmp_old=0
failed=1
"""


class HostTuningTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patchers = (
            mock.patch.object(host_admin, "AUDIT_FILE", Path(tmp.name) / "audit.jsonl"),
            mock.patch.object(host_admin.host_helper, "run", return_value=Result(0, SAMPLE, "")),
        )
        for patcher in patchers:
            started = patcher.start()
            self.addCleanup(patcher.stop)
        self.run_mock = started

    def test_report_lists_only_what_is_above_the_limits(self):
        items = host_admin.tuning()
        self.assertEqual([i["id"] for i in items], ["journal", "autoremove", None])
        self.assertTrue(items[0]["apply"])
        self.assertEqual(items[0]["size"], 350000000)
        self.assertFalse(items[2]["apply"])  # serviços com falha: só informa

    def test_report_is_read_only(self):
        host_admin.tuning()
        self.assertEqual(host_admin.audit(), [])
        script = self.run_mock.call_args.args[0][-1]
        self.assertNotIn("vacuum", script)
        self.assertNotIn("autoremove -y", script)

    def test_only_fixed_keys_are_applied(self):
        for key in ("", "journal; reboot", "../x", "$(id)", "failed", "None"):
            with self.assertRaises(ValueError):
                host_admin.apply_tuning("admin", key)
        self.run_mock.assert_not_called()
        self.assertEqual(host_admin.audit(), [])

    def test_apply_runs_the_fixed_script_and_records_it(self):
        self.run_mock.reset_mock()
        host_admin.apply_tuning("admin", "journal")
        argv = self.run_mock.call_args.args[0]
        self.assertEqual(argv[argv.index("-c") + 1], host_admin.TUNING_ACTIONS["journal"][1])
        self.assertIn("journalctl --vacuum-time=14d", argv[argv.index("-c") + 1])
        statuses = [e["status"] for e in host_admin.audit()]
        self.assertEqual(statuses, ["aceito", "pedido"])
        self.assertTrue(all("ajuste do host" in e["action"] for e in host_admin.audit()))

    def test_no_apply_target_touches_docker_or_volumes(self):
        for key, (_, script, _) in host_admin.TUNING_ACTIONS.items():
            self.assertNotIn("docker", script.lower(), key)
            self.assertNotIn("volume", script.lower(), key)


if __name__ == "__main__":
    unittest.main()
