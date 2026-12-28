"""python -m unittest discover -s tests (dentro de app/)."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import disk_usage
from host_helper import Result


def container(project, *sources, kind="bind"):
    return {"Names": [f"/{project}"], "Labels": {"com.docker.compose.project": project},
            "Mounts": [{"Type": kind, "Source": s} for s in sources]}


class DiskUsageTest(unittest.TestCase):
    def test_folders_by_app(self):
        roots = disk_usage.folders([
            container("verticelab", "/", "/srv/stacks", "/var/run/docker.sock", "/proc", "/srv/stacks/kopia/config"),
            container("jellyfin", "/srv/stacks/jellyfin", "/mnt/midia", "/etc/localtime"),
            container("radarr", "/mnt/midia/filmes", "/mnt/midia2"),
            container("db", "/var/lib/docker/volumes/db_data/_data", kind="volume"),
        ])
        self.assertEqual(roots, {
            "/srv/stacks/kopia/config": {"verticelab"},
            "/srv/stacks/jellyfin": {"jellyfin"},
            "/mnt/midia": {"jellyfin", "radarr"},
            "/mnt/midia2": {"radarr"},
            "/var/lib/docker/volumes/db_data/_data": {"db"},
        })

    def test_measure(self):
        with mock.patch.object(disk_usage.host_helper, "run") as run:
            run.return_value = Result(1, "4096\t/host/x\n", "du: cannot access\n")
            self.assertEqual(disk_usage.measure("/x"), 4096)
            self.assertEqual(run.call_args.kwargs["volumes"], {"/": {"bind": "/host", "mode": "ro"}})
            run.return_value = Result(1, "", "No such file")
            self.assertIsNone(disk_usage.measure("/x"))
            run.side_effect = TimeoutError
            self.assertIsNone(disk_usage.measure("/x"))

    def test_top_files_only_for_scanned_folders(self):
        disk_usage._state["apps"] = [{"apps": ["jellyfin"], "size": 10, "folders": [{"path": "/srv/stacks/jellyfin", "size": 10}]}]
        try:
            with self.assertRaises(ValueError):
                disk_usage.top_files("/etc")
            with mock.patch.object(disk_usage.host_helper, "run") as run:
                run.return_value = Result(0, "900\t/host/srv/stacks/jellyfin/a.mkv\n300\t/host/srv/stacks/jellyfin/b.db\nxx\tlixo\n", "")
                self.assertEqual(disk_usage.top_files("/srv/stacks/jellyfin"), [
                    {"path": "/srv/stacks/jellyfin/a.mkv", "size": 900},
                    {"path": "/srv/stacks/jellyfin/b.db", "size": 300},
                ])
                argv = run.call_args.args[0]
                self.assertEqual(argv[-2:], ["/srv/stacks/jellyfin", "20"])
                self.assertEqual(run.call_args.kwargs["volumes"], {"/": {"bind": "/host", "mode": "ro"}})
        finally:
            disk_usage._state["apps"] = []


if __name__ == "__main__":
    unittest.main()
