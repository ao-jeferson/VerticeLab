"""python -m unittest discover -s tests"""

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import host_disks

GIB = host_disks.GIB


class DisksTest(unittest.TestCase):
    """/sys e /proc montados numa pasta, com os mesmos links do kernel."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sys, self.proc = Path(tmp.name).resolve() / "sys", Path(tmp.name).resolve() / "proc"
        self.usage = host_disks.Background(lambda: {}, 60)
        for name, value in (("SYS", self.sys), ("HOST_PROC", self.proc), ("_usage", self.usage)):
            patcher = mock.patch.object(host_disks, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.minor = 0

    def block(self, name, parent=None, slaves=(), size=2 * 1024**3 // 512, device=True, **files):
        node = self.sys / "devices" / (f"{parent}/{name}" if parent else name)
        node.mkdir(parents=True)
        (node / "size").write_text(str(size))
        for path, text in files.items():
            target = node / path.replace("__", "/")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"{text}\n")
        if parent:
            (node / "partition").write_text("1")
        else:
            (self.sys / "block").mkdir(exist_ok=True)
            (self.sys / "block" / name).symlink_to(node)
            if device:
                (node / "device").mkdir(exist_ok=True)
        for slave in slaves:
            (node / "slaves" / slave).mkdir(parents=True)
        (self.sys / "class/block").mkdir(parents=True, exist_ok=True)
        (self.sys / "class/block" / name).symlink_to(node)
        self.minor += 1
        (self.sys / "dev/block").mkdir(parents=True, exist_ok=True)
        (self.sys / "dev/block" / f"8:{self.minor}").symlink_to(node)
        return f"8:{self.minor}"

    def mounts(self, *lines):
        target = self.proc / "1/mountinfo"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("".join(f"1 0 {mm} / {path} rw - {fs} {src} rw\n" for mm, path, fs, src in lines))

    def set_usage(self, **usage):
        self.usage.value = {("/" + k).replace("_", "/"): v for k, v in usage.items()}
        self.usage._read_at = host_disks.time.time()

    def test_only_physical_disks(self):
        self.block("sda", queue__rotational=1, device__model="WDC WD40")
        self.block("nvme0n1", queue__rotational=0)
        self.block("loop0", device=False)
        self.block("dm-0", device=False)
        self.block("sr0")
        self.block("mmcblk0boot0")
        self.block("sdb", size=0)
        self.assertEqual([(d["device"], d["type"], d["model"]) for d in host_disks.physical_disks()],
                         [("nvme0n1", "NVMe", ""), ("sda", "HD", "WDC WD40")])

    def test_partition_and_lvm_reach_the_disk(self):
        self.block("sda", queue__rotational=0)
        boot = self.block("sda1", parent="sda")
        self.block("sda2", parent="sda")
        root = self.block("dm-0", slaves=["sda2"], device=False)
        self.mounts((boot, "/boot", "ext4", "/dev/sda1"), (root, "/", "ext4", "/dev/mapper/vg-root"),
                    ("0:5", "/run", "tmpfs", "tmpfs"))
        self.set_usage(**{"": [100 * GIB, 40 * GIB, 60 * GIB], "boot": [1 * GIB, 0, 1 * GIB]})
        disk, = host_disks.storage()["disks"]
        self.assertEqual([v["mount"] for v in disk["volumes"]], ["/", "/boot"])
        self.assertEqual((disk["mount"], disk["used_gb"], disk["percent"]), ("/", 40.0, 39.6))
        self.assertEqual(disk["volumes"][0]["percent"], 40.0)

    def test_raid_appears_on_both_disks(self):
        for d in ("sda", "sdb"):
            self.block(d)
            self.block(f"{d}1", parent=d)
        raid = self.block("md0", slaves=["sda1", "sdb1"], device=False)
        self.mounts((raid, "/srv", "ext4", "/dev/md0"))
        disks = host_disks.storage()["disks"]
        self.assertEqual([d["volumes"][0]["disks"] for d in disks], [["sda", "sdb"]] * 2)

    def test_btrfs_with_two_disks(self):
        self.block("sda")
        self.block("sdb")
        for d in ("sda", "sdb"):
            (self.sys / "fs/btrfs/uuid/devices" / d).mkdir(parents=True)
        self.mounts(("0:40", "/data", "btrfs", "/dev/sda"), ("0:41", "/data/sub", "btrfs", "/dev/sda"))
        volume, = host_disks.host_volumes()
        self.assertEqual((volume["mount"], volume["disks"]), ("/data", ["sda", "sdb"]))

    def test_same_filesystem_is_counted_once_and_spaces_are_decoded(self):
        mm = self.block("sda")
        self.mounts((mm, "/mnt/meu\\040disco/sub", "ext4", "/dev/sda"), (mm, "/mnt/meu\\040disco", "ext4", "/dev/sda"))
        self.assertEqual([v["mount"] for v in host_disks.host_volumes()], ["/mnt/meu disco"])

    def test_zfs_pool(self):
        self.mounts(("0:50", "/tank", "zfs", "tank"), ("0:51", "/tank/a", "zfs", "tank/a"))
        self.set_usage(tank=[60 * GIB, 0, 60 * GIB], tank_a=[100 * GIB, 40 * GIB, 60 * GIB])
        pool, = host_disks.storage()["disks"]
        self.assertEqual((pool["type"], pool["used_gb"], pool["total_gb"], pool["percent"]), ("Pool ZFS", 40.0, 100.0, 40.0))

    def test_disk_without_volume_has_no_percent(self):
        self.block("sda")
        self.set_usage()
        disk, = host_disks.storage()["disks"]
        self.assertIsNone(disk["percent"])
        self.assertEqual(host_disks.writable_volumes(), [])


    def test_union_is_one_unit_with_its_source_disks(self):
        self.block("sda")
        self.block("sdb")
        a = self.block("sda1", parent="sda")
        b = self.block("sdb1", parent="sdb")
        self.mounts((a, "/srv/disco1", "ext4", "/dev/sda1"), (b, "/srv/disco2", "ext4", "/dev/sdb1"),
                    ("0:60", "/srv/uniao", "fuse.mergerfs", "/srv/disco1:/srv/disco2"))
        self.set_usage(srv_disco1=[2 * GIB, GIB, GIB], srv_disco2=[2 * GIB, GIB, GIB])
        disks = host_disks.storage()["disks"]
        self.assertEqual([d["mount"] for d in disks], ["/srv/uniao"])
        union = disks[0]
        self.assertEqual((union["type"], union["total_gb"], union["used_gb"]), ("União mergerfs", 4.0, 2.0))
        self.assertEqual((union["volumes"][0]["fs"], union["volumes"][0]["disks"]), ("mergerfs", ["sda", "sdb"]))


class BackgroundTest(unittest.TestCase):
    def test_failure_keeps_last_value(self):
        source = mock.Mock(side_effect=[{"a": 1}, RuntimeError("x")])
        cache = host_disks.Background(source, 60)
        self.assertEqual(cache.get(wait=True), {"a": 1})
        cache._thread.join()
        cache.expire()
        cache.get()
        cache._thread.join()
        self.assertEqual((cache.value, bool(cache.error)), ({"a": 1}, True))


    def test_expire_during_a_read_is_not_lost(self):
        started, release = threading.Event(), threading.Event()

        def read():
            started.set()
            release.wait(5)
            return {}

        cache = host_disks.Background(read, 60)
        cache.get()
        started.wait(5)
        cache.expire()
        release.set()
        cache._thread.join()
        first = cache._thread
        cache.get()
        self.assertIsNot(cache._thread, first)
        cache._thread.join()


def fixture(name):
    """Saída real do smartctl 7.4 em discos emulados pelo QEMU."""
    return json.loads((Path(__file__).parent / "fixtures" / f"smart-{name}.json").read_text())


class SmartTest(unittest.TestCase):
    def test_ata(self):
        smart = host_disks.parse_smart(0, fixture("ata"))
        self.assertEqual((smart["state"], smart["healthy"], smart["temp_c"], smart["reallocated"]), ("ok", True, 31, 0))
        self.assertTrue(smart["test"]["available"])
        self.assertTrue(smart["test"]["last"]["passed"])

    def test_ata_running(self):
        data = fixture("ata")
        data["ata_smart_data"]["self_test"]["status"] = {"value": 246, "remaining_percent": 60}
        test = host_disks.parse_smart(0, data)["test"]
        self.assertEqual((test["running"], test["progress"]), (True, 40))

    def test_nvme(self):
        smart = host_disks.parse_smart(0, fixture("nvme"))
        self.assertEqual((smart["state"], smart["healthy"], smart["wear_percent"]), ("ok", True, 0))
        self.assertFalse(smart["test"]["available"])

    def test_standby(self):
        self.assertEqual(host_disks.parse_smart(host_disks.STANDBY_CODE, {}), {"state": "standby"})

    def test_unknown_usb_is_unsupported_and_open_failure_is_error(self):
        usb = {"smartctl": {"messages": [{"string": "/dev/sdb: Unknown USB bridge [0x1:0x2]"}]}}
        self.assertEqual(host_disks.parse_smart(1, usb)["state"], "unsupported")
        self.assertEqual(host_disks.parse_smart(2, {})["state"], "error")

    def test_virtual_disk_never_starts_a_helper(self):
        disk = {"device": "vda", "type": "Disco virtual", "model": ""}
        with mock.patch.object(host_disks.host_helper, "run") as run:
            self.assertEqual(host_disks._read_disk_smart(disk)["state"], "unsupported")
        run.assert_not_called()

    def test_test_on_unknown_disk_is_refused(self):
        with mock.patch.object(host_disks, "physical_disks", return_value=[]), \
             mock.patch.object(host_disks.host_helper, "run") as run:
            with self.assertRaises(ValueError):
                host_disks.start_test("sda; reboot", "short")
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
