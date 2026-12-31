import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("VERTICELAB_DATA_DIR", tempfile.mkdtemp())

import file_shares
import host_files


class Shares(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        file_shares.DATA_DIR = Path(self.tmp.name)
        file_shares.STATE_FILE = Path(self.tmp.name) / "file-shares.json"
        file_shares.SAMBA_DIR = Path(self.tmp.name) / "samba"
        self.allowed = mock.patch.object(host_files, "allowed", side_effect=lambda p, **k: host_files.clean(p))
        self.allowed.start()

    def tearDown(self):
        self.allowed.stop()
        self.tmp.cleanup()

    def test_webdav_create_auth_revoke(self):
        out = file_shares.create("disco", "/srv/stacks/dados", "webdav", True, "jef", "senha-forte-1")
        self.assertIn("/dav/disco/", out["url"])
        self.assertIsNotNone(file_shares.authenticate("disco", "jef", "senha-forte-1"))
        self.assertIsNone(file_shares.authenticate("disco", "jef", "errada"))
        file_shares.set_enabled("disco", "webdav", False)
        self.assertIsNone(file_shares.authenticate("disco", "jef", "senha-forte-1"))
        file_shares.delete("disco", "webdav")
        self.assertEqual(file_shares.list_shares()["shares"], [])

    def test_generated_password_shown_once_and_not_stored_plain(self):
        out = file_shares.create("fotos", "/mnt/disco/fotos", "webdav", False, "jef", "")
        self.assertTrue(out["generated_password"])
        stored = file_shares.STATE_FILE.read_text()
        self.assertNotIn(out["generated_password"], stored)
        self.assertNotIn("generated_password", file_shares.list_shares()["shares"][0])

    def test_bad_name_and_duplicate(self):
        with self.assertRaises(file_shares.ShareError):
            file_shares.create("Nome Ruim", "/srv/x", "webdav", True, "jef", "senha-forte-1")
        with self.assertRaises(file_shares.ShareError):
            file_shares.create("vertice", "/srv/x", "webdav", True, "jef", "senha-forte-1")
        file_shares.create("dados", "/srv/x", "webdav", True, "jef", "senha-forte-1")
        with self.assertRaises(file_shares.ShareError):
            file_shares.create("dados", "/srv/y", "webdav", True, "jef", "senha-forte-1")

    def test_smb_conf_only_enabled_samba_no_guest(self):
        shares = [
            {"name": "dados", "path": "/srv/dados", "kind": "samba", "read_only": True,
             "enabled": True, "username": "jef", "password_hash": "x"},
            {"name": "web", "path": "/srv/web", "kind": "webdav", "read_only": False,
             "enabled": True, "username": "jef", "password_hash": "x"},
            {"name": "off", "path": "/srv/off", "kind": "samba", "read_only": False,
             "enabled": False, "username": "jef", "password_hash": "x"},
        ]
        conf = file_shares.smb_conf(shares)
        self.assertIn("[dados]", conf)
        self.assertIn("guest ok = no", conf)
        self.assertIn("server min protocol = SMB2", conf)
        self.assertNotIn("[web]", conf)
        self.assertNotIn("[off]", conf)


class Units(unittest.TestCase):
    def test_units_open_and_release_rules(self):
        storage = {"disks": [
            {"device": "/dev/sda", "model": "SSD", "type": "SSD", "mount": "/",
             "volumes": [{"mount": "/", "source": "/dev/sda1", "fs": "ext4", "read_only": False,
                          "total_gb": 100, "used_gb": 40, "free_gb": 60, "percent": 40}]},
            {"device": "/dev/sdb", "model": "HD", "type": "HD", "mount": "/mnt/dados",
             "volumes": [{"mount": "/mnt/dados", "source": "/dev/sdb1", "fs": "xfs", "read_only": False,
                          "total_gb": 1000, "used_gb": 10, "free_gb": 990, "percent": 1}]},
        ]}
        with mock.patch("host_disks.storage", return_value=storage), \
             mock.patch.object(host_files, "roots", return_value=["/srv/stacks"]):
            units = host_files.units()["units"]
        by_mount = {u["mount"]: u for u in units}
        self.assertEqual(by_mount["/"]["open_path"], "/srv/stacks")
        self.assertFalse(by_mount["/"]["can_release"])
        self.assertTrue(by_mount["/mnt/dados"]["can_release"])


if __name__ == "__main__":
    unittest.main()
