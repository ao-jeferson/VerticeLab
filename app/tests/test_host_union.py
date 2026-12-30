"""python -m unittest discover -s tests (dentro de app/)."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import host_admin
import host_union
from host_helper import Result


def volume(mount, disk, fs="ext4", read_only=False):
    return {"mount": mount, "source": f"/dev/{disk}1", "fs": fs, "disks": [disk], "read_only": read_only,
            "total_gb": 465.8, "used_gb": 1.0, "percent": 0.2}


GOOD = [volume("/srv/disco1", "sda"), volume("/srv/disco2", "sdb")]
SMART_OK = [
    {"name": "sda", "state": "ok", "healthy": True, "reallocated": 0, "pending": 0, "uncorrectable": 0},
    {"name": "sdb", "state": "ok", "healthy": True, "reallocated": 24, "pending": 0, "uncorrectable": 0},
]


class UnionPlanTest(unittest.TestCase):
    def patch_volumes(self, volumes, smart=SMART_OK):
        patchers = [
            mock.patch.object(host_union.host_disks, "host_volumes", return_value=volumes),
            mock.patch.object(host_union.host_disks, "smart_latest", return_value=(0, smart)),
        ]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

    def test_target_must_be_a_plain_path_under_srv_or_mnt(self):
        for target in ("", "/", "/etc", "/srv/../etc", "/srv/a b", "/srv/$(id)", "/srv/x;reboot", "srv/dados"):
            with self.assertRaises(ValueError):
                host_union.plan(["/srv/disco1", "/srv/disco2"], target)

    def test_needs_two_volumes_on_different_disks(self):
        UnionPlanTest.patch_volumes(self, GOOD)
        self.assertFalse(host_union.plan(["/srv/disco1"], "/srv/dados")["can_apply"])
        same_disk = [volume("/srv/a", "sda"), volume("/srv/b", "sda")]
        self.patch_volumes(same_disk)
        result = host_union.plan(["/srv/a", "/srv/b"], "/srv/dados")
        self.assertFalse(result["can_apply"])
        self.assertIn("mesmo disco", " ".join(result["errors"]))

    def test_refuses_system_read_only_unsupported_and_unmounted(self):
        self.patch_volumes([volume("/", "sda"), volume("/srv/disco2", "sdb", fs="vfat"),
                            volume("/srv/ro", "sdc", read_only=True), volume("/data/x", "sdd")])
        errors = " ".join(host_union.plan(["/", "/srv/disco2"], "/srv/dados")["errors"])
        self.assertIn("precisa estar em /srv ou /mnt", errors)  # o sistema, "/", nunca entra
        result = host_union.plan(["/srv/disco2", "/srv/ro"], "/srv/dados")
        self.assertIn("vfat", " ".join(result["errors"]))
        self.assertIn("somente leitura", " ".join(result["errors"]))
        result = host_union.plan(["/data/x", "/srv/disco2"], "/srv/dados")
        self.assertIn("precisa estar em /srv ou /mnt", " ".join(result["errors"]))
        self.assertFalse(host_union.plan(["/srv/disco1", "/srv/ausente"], "/srv/dados")["can_apply"])

    def test_target_cannot_overlap_a_branch_or_be_mounted(self):
        self.patch_volumes(GOOD + [volume("/srv/dados", "sdc")])
        result = host_union.plan(["/srv/disco1", "/srv/disco2"], "/srv/dados")
        self.assertFalse(result["can_apply"])
        result = host_union.plan(["/srv/disco1", "/srv/disco2"], "/srv/disco1/sub")
        self.assertIn("se sobrepõem", " ".join(result["errors"]))

    def test_warns_about_smart_attention_and_no_redundancy(self):
        UnionPlanTest.patch_volumes(self, GOOD)
        result = host_union.plan(["/srv/disco1", "/srv/disco2"], "/srv/dados")
        self.assertTrue(result["can_apply"])
        text = " ".join(result["warnings"])
        self.assertIn("sdb (/srv/disco2) tem sinais de falha: reallocated 24", text)
        self.assertIn("Sem redundância", text)
        self.assertIn("Nada é formatado", result["warnings"][0])
        self.assertIn("fuse.mergerfs", result["command"])

    def test_mount_needs_the_same_plan_token(self):
        UnionPlanTest.patch_volumes(self, GOOD)
        p = mock.patch.object(host_union, "state", return_value={"unions": [], "mergerfs_installed": True})
        p.start()
        self.addCleanup(p.stop)
        result = host_union.plan(["/srv/disco1", "/srv/disco2"], "/srv/dados")
        with mock.patch.object(host_admin, "_on_host", return_value="ok\n") as on_host:
            with self.assertRaises(host_admin.HostError) as ctx:
                host_union.mount("admin", ["/srv/disco1", "/srv/disco2"], "/srv/dados", "errado")
            self.assertEqual(ctx.exception.status, 409)
            on_host.assert_not_called()
            host_union.mount("admin", ["/srv/disco1", "/srv/disco2"], "/srv/dados", result["token"])
            on_host.assert_called_once()
            self.assertEqual(on_host.call_args.args[1:], ("/srv/dados", "/srv/disco1", "/srv/disco2"))

    def test_mount_refuses_an_invalid_plan_before_touching_host(self):
        UnionPlanTest.patch_volumes(self, GOOD)
        p = mock.patch.object(host_union, "state", return_value={"unions": [], "mergerfs_installed": True})
        p.start()
        self.addCleanup(p.stop)
        with mock.patch.object(host_admin, "_on_host") as on_host:
            with self.assertRaises(host_admin.HostError):
                host_union.mount("admin", ["/srv/disco1", "/srv/disco1"], "/srv/dados", "qualquer")
            on_host.assert_not_called()

    def test_unmount_validates_target_and_runs_fixed_script(self):
        with mock.patch.object(host_admin, "_on_host", return_value="ok\n") as on_host:
            with self.assertRaises(ValueError):
                host_union.unmount("admin", "/srv/x;rm -rf /")
            on_host.assert_not_called()
            host_union.unmount("admin", "/srv/dados")
            script, target = on_host.call_args.args[0], on_host.call_args.args[1]
            self.assertIn("umount", script)
            self.assertNotIn("/srv/dados", script)  # o destino vem em $1, nunca no texto do script
            self.assertEqual(target, "/srv/dados")

    def test_every_action_is_audited(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with mock.patch.object(host_admin, "AUDIT_FILE", Path(tmp.name) / "audit.jsonl"), \
                mock.patch.object(host_admin, "_on_host", return_value="ok\n"):
            host_union.unmount("admin", "/srv/dados")
            # audit() devolve o mais novo primeiro.
            statuses = [e["status"] for e in host_admin.audit()]
            self.assertEqual(statuses, ["aceito: /srv/dados", "pedido"])


if __name__ == "__main__":
    unittest.main()


class UnionCandidatesTest(unittest.TestCase):
    def test_marca_elegiveis_e_motivos(self):
        volumes = [
            volume("/srv/disco1", "sda"),
            volume("/mnt/disco2", "sdb"),
            volume("/", "sdc"),
            volume("/srv/ro", "sdd", read_only=True),
            volume("/srv/zfs", "sde", fs="zfs"),
            volume("/srv/unido", "sdf"),
        ]
        unions = [{"sources": ["/srv/unido", "/srv/outro"], "target": "/srv/todos"}]
        rows = {r["mount"]: r for r in host_union.candidates(volumes, unions)}
        self.assertTrue(rows["/srv/disco1"]["eligible"])
        self.assertTrue(rows["/mnt/disco2"]["eligible"])
        self.assertFalse(rows["/"]["eligible"])
        self.assertIn("fora de /srv e /mnt", " ".join(rows["/"]["reasons"]))
        self.assertIn("somente leitura", rows["/srv/ro"]["reasons"])
        self.assertIn("zfs", " ".join(rows["/srv/zfs"]["reasons"]))
        self.assertIn("já faz parte de uma união", rows["/srv/unido"]["reasons"])



class UnionRefusalTest(unittest.TestCase):
    def test_recusa_volume_que_ja_esta_em_outra_uniao(self):
        UnionPlanTest.patch_volumes(self, GOOD)
        result = host_union.plan(["/srv/disco1", "/srv/disco2"], "/srv/todos", unions=[{"sources": ["/srv/disco2", "/srv/x"], "target": "/srv/y"}])
        self.assertFalse(result["can_apply"])
        self.assertTrue(any("já faz parte de outra união" in e for e in result["errors"]))

    def test_recusa_disco_do_sistema(self):
        volumes = [volume("/", "sda"), volume("/srv/disco2", "sda"), volume("/srv/disco3", "sdb")]
        UnionPlanTest.patch_volumes(self, volumes, smart=[])
        result = host_union.plan(["/srv/disco2", "/srv/disco3"], "/srv/todos", unions=[])
        self.assertFalse(result["can_apply"])
        self.assertTrue(any("disco do sistema" in e for e in result["errors"]))


class UnionVolumeShapeTest(unittest.TestCase):
    def test_volume_sem_tamanho_nao_quebra_a_lista(self):
        real_shape = {"mount": "/mnt/tmp-nao-existe", "source": "/dev/x", "fs": "ext4", "disks": ["x"], "read_only": False}
        rows = host_union.candidates([real_shape], [])
        self.assertEqual(rows[0]["mount"], "/mnt/tmp-nao-existe")
        self.assertIsNone(rows[0]["total_gb"])
