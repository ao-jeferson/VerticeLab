"""python -m unittest discover -s tests (dentro de app/)."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import host_admin
from host_helper import Result


class HostAdminTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patcher in (
            mock.patch.object(host_admin, "AUDIT_FILE", Path(tmp.name) / "audit.jsonl"),
            mock.patch.object(host_admin.host_helper, "run", return_value=Result(0, "", "")),
        ):
            started = patcher.start()
            self.addCleanup(patcher.stop)
        self.run_mock = started

    def statuses(self):
        return [entry["status"] for entry in host_admin.audit()]

    def test_invalid_values_never_reach_the_host(self):
        for name in ("", "-a", "a-", "a b", "a;reboot", "$(id)", "a\n", "x" * 64, "ção"):
            with self.assertRaises(ValueError):
                host_admin.set_hostname("admin", name)
        for zone in ("", "../etc/passwd", "America/Sao Paulo", "-x", "UTC\n"):
            with self.assertRaises(ValueError):
                host_admin.set_timezone("admin", zone)
        with self.assertRaises(ValueError):
            host_admin.power("admin", "halt")
        self.run_mock.assert_not_called()
        self.assertEqual(host_admin.audit(), [])

    def test_value_goes_as_argument_not_as_script(self):
        host_admin.set_hostname("admin", "caronte")
        argv = self.run_mock.call_args.args[0]
        self.assertEqual(argv[-1], "caronte")
        self.assertEqual(argv[argv.index("-c") + 1], host_admin.HOSTNAME_SCRIPT)
        self.assertEqual(self.statuses(), ["aceito", "pedido"])

    def test_refusal_is_recorded_with_its_status(self):
        self.run_mock.return_value = Result(75, "", "Há uma atualização em andamento.\n")
        with self.assertRaises(host_admin.HostError) as ctx:
            host_admin.power("admin", "restart")
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(self.statuses(), ["falhou: Há uma atualização em andamento.", "pedido"])

    def test_without_audit_the_action_does_not_run(self):
        with mock.patch.object(host_admin, "_record", side_effect=OSError):
            with self.assertRaises(OSError):
                host_admin.power("admin", "shutdown")
        self.run_mock.assert_not_called()

    def test_docker_cleanup_only_touches_images_and_cache(self):
        client = mock.MagicMock()
        client.images.prune.return_value = {"SpaceReclaimed": 1_500_000_000}
        client.api.prune_builds.return_value = {"SpaceReclaimed": None}
        with mock.patch.object(host_admin.docker, "from_env", return_value=client):
            self.assertEqual(host_admin.clean_docker("admin", False), "1,5 GB liberados")
            client.images.prune.assert_called_with(filters={"dangling": True})
            host_admin.clean_docker("admin", True)
            client.images.prune.assert_called_with(filters={"dangling": False})
        client.volumes.prune.assert_not_called()
        client.containers.prune.assert_not_called()
        self.assertEqual(self.statuses()[0], "aceito: 1,5 GB liberados")

    def test_services_and_restart(self):
        self.run_mock.return_value = Result(
            0,
            "ssh.service loaded active running OpenBSD Secure Shell server\n"
            "docker.service loaded active running Docker Application Container Engine\n"
            "smartd.service loaded failed failed Self Monitoring\n",
            "",
        )
        listed = {s["name"]: s["restartable"] for s in host_admin.services()}
        self.assertEqual(listed, {"smartd.service": True, "docker.service": False, "ssh.service": True})
        for unit in ("docker.service", "sshd.service", "--now", "reboot.target"):
            with self.assertRaises(ValueError):
                host_admin.restart_service("admin", unit)
        self.assertEqual(host_admin.audit(), [])
        host_admin.restart_service("admin", "ssh.service")
        self.assertEqual(self.run_mock.call_args.args[0][-1], "ssh.service")

    def test_logs_reject_options(self):
        for unit in ("--file=/etc/shadow", "a.service --all", "x"):
            with self.assertRaises(ValueError):
                host_admin.logs(unit, False)
        self.run_mock.assert_not_called()

    def test_state(self):
        self.run_mock.return_value = Result(
            0,
            "hostname=caronte\ntimezone=UTC\nos=Debian\nkernel=6.1\nupdate_active=active\nupdate_sub=exited\n"
            "apt=1\nauto=1\nchecked_at=1766700000\npackage=curl\npackage=git\nlog=a=b\n",
            "",
        )
        state = host_admin.state()
        self.assertEqual(state["hostname"], "caronte")
        self.assertFalse(state["reboot_required"])
        self.assertEqual(state["updates"]["packages"], ["curl", "git"])
        self.assertTrue(state["updates"]["automatic"])
        self.assertEqual(state["updates"]["state"], "done")
        self.assertEqual(state["updates"]["log"], ["a=b"])


if __name__ == "__main__":
    unittest.main()
