"""python -m unittest discover -s tests"""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import files_agent
import host_files
from host_files import FilesError


class PolicyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (
            mock.patch.object(host_files, "ROOTS_FILE", Path(tmp.name) / "roots.json"),
            mock.patch.dict(os.environ, {"VERTICELAB_HOST_INFRA": "/opt/verticelab/infra"}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def refused(self, code, fn, *args, **kwargs):
        with self.assertRaises(FilesError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, args)

    def test_only_inside_released_folders(self):
        self.assertEqual(str(host_files.allowed("/srv/stacks//arr/./a.yml")), "/srv/stacks/arr/a.yml")
        for path in ("/etc/passwd", "/srv", "/srv/stacks-old/a", "/opt/homelab/apps"):
            self.refused("outside", host_files.allowed, path)
        for path in ("", "srv/stacks", "/srv/stacks/../../etc", "/srv/stacks/a\0b", "/srv/stacks/a\nb"):
            self.refused("bad_path", host_files.allowed, path)
        self.refused("outside", host_files.allowed, "/srv/stacks", inside=True)

    def test_secrets_and_platform_data(self):
        for path in ("arr/.env", "arr/.ENV.local", "arr/stack.env", "app/.git/config", "x/privkey.pem", "komodo/mongo", "kopia"):
            self.refused("protected", host_files.allowed, f"/srv/stacks/{path}")
        for path in ("arr/.env.example", "arr/environment.yml", "komodo-extra/a"):
            host_files.allowed(f"/srv/stacks/{path}")

    def test_install_folder(self):
        self.assertTrue(host_files.is_protected(PurePosixPath("/opt/verticelab/app/main.py")))
        with mock.patch.dict(os.environ, {"VERTICELAB_HOST_INFRA": "/srv/stacks/infra"}):
            self.assertTrue(host_files.is_protected(PurePosixPath("/srv/stacks/infra/x")))
            self.assertFalse(host_files.is_protected(PurePosixPath("/srv/stacks/arr")))

    def test_set_roots(self):
        with mock.patch.object(host_files, "_call") as call:
            self.assertEqual(host_files.set_roots([" /opt/homelab/apps/ ", "/srv/stacks"]), ["/opt/homelab/apps", "/srv/stacks"])
            self.assertEqual(call.call_count, 1)  # só a pasta nova é conferida
            for path in ("/etc/x", "/home/ana/docker", "/srv", "/var/lib/docker"):
                self.refused("bad_root", host_files.set_roots, [path])
            self.refused("protected", host_files.set_roots, ["/opt/verticelab/infra"])
            call.side_effect = FilesError("link")
            self.refused("link", host_files.set_roots, ["/opt/atalho"])
        self.assertEqual(host_files.roots(), ["/opt/homelab/apps", "/srv/stacks"])


    def test_folders_that_cannot_move(self):
        host_files.ROOTS_FILE.write_text('["/opt", "/srv/stacks", "/srv/stacks/arr/config"]')
        with mock.patch.object(host_files, "_call") as call:
            self.refused("outside", host_files.delete, "/srv/stacks")
            self.refused("protected", host_files.delete, "/srv/stacks/arr")  # contém uma pasta liberada
            self.refused("protected", host_files.delete, "/opt/verticelab")
            for name in ("../x", "a/b"):
                with self.assertRaises(FilesError):
                    host_files.rename("/srv/stacks/a", name)
            self.refused("protected", host_files.rename, "/srv/stacks/a", ".env")
            call.assert_not_called()
            self.assertEqual(host_files.rename("/srv/stacks/a", "b"), "/srv/stacks/b")

    def test_image_type_comes_from_content(self):
        with mock.patch.object(host_files, "_call") as call:
            call.return_value = ({}, b"\x89PNG\r\n\x1a\nxx")
            self.assertEqual(host_files.image("/srv/stacks/a.jpg")[1], "image/png")
            call.return_value = ({}, b"<html><script>")
            self.refused("not_image", host_files.image, "/srv/stacks/a.png")


class AgentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name)
        self.root = self.top / "root"
        (self.root / "app").mkdir(parents=True)
        (self.root / "app/a.yml").write_text("um\n")
        (self.top / "segredo").write_text("x")
        (self.root / "link").symlink_to(self.top)
        (self.root / "app/link").symlink_to(self.top / "segredo")
        patch = mock.patch.object(files_agent, "MOUNT", str(self.root))
        patch.start()
        self.addCleanup(patch.stop)

    def call(self, op, path, body=b"", **request):
        source = io.BytesIO(json.dumps({"op": op, "parts": path.split("/"), "limit": 100, **request}).encode() + b"\n" + body)
        out = io.BytesIO()
        with mock.patch.object(sys, "stdin", mock.Mock(buffer=source)), mock.patch.object(sys, "stdout", mock.Mock(buffer=out)):
            files_agent.main()
        head, _, data = out.getvalue().partition(b"\n")
        return json.loads(head), data

    def test_links_are_refused(self):
        for op, path in (("read", "link/segredo"), ("read", "app/link"), ("list", "link"), ("write", "app/link"), ("create", "link/novo")):
            reply, _ = self.call(op, path, size=0, version=None, kind="file")
            self.assertEqual(reply["error"], "link", (op, path))
        self.assertEqual((self.top / "segredo").read_text(), "x")
        self.assertFalse((self.top / "novo").exists())

    def test_write_only_over_the_version_read(self):
        reply, data = self.call("read", "app/a.yml")
        self.assertEqual(data, b"um\n")
        inode = (self.root / "app/a.yml").stat().st_ino
        self.assertNotIn("error", self.call("write", "app/a.yml", b"dois", size=4, version=reply["version"])[0])
        self.assertEqual(self.call("write", "app/a.yml", b"tres", size=4, version=reply["version"])[0]["error"], "changed")
        self.assertEqual((self.root / "app/a.yml").read_text(), "dois")
        self.assertEqual((self.root / "app/a.yml").stat().st_ino, inode)

    def test_disk_full_keeps_the_old_content(self):
        real, calls = files_agent.write_all, []

        def full_once(fd, data):
            calls.append(data)
            if len(calls) == 1:
                os.write(fd, data[:2])
                raise OSError(28, "No space left on device")
            real(fd, data)

        with mock.patch.object(files_agent, "write_all", full_once):
            reply, _ = self.call("write", "app/a.yml", b"conteudo", size=8, version=None)
        self.assertEqual(reply["error"], "no_space")
        self.assertEqual((self.root / "app/a.yml").read_text(), "um\n")

    def test_special_and_large_files(self):
        os.mkfifo(self.root / "fifo")
        (self.root / "grande").write_bytes(b"x" * 101)
        self.assertEqual(self.call("read", "fifo")[0]["error"], "not_file")
        self.assertEqual(self.call("read", "grande")[0]["error"], "too_big")

    def test_upload(self):
        self.assertEqual(self.call("upload", "app/novo.bin", b"\0abc", size=4, overwrite=False)[0], {})
        self.assertEqual((self.root / "app/novo.bin").read_bytes(), b"\0abc")
        self.assertEqual(self.call("upload", "app/novo.bin", b"x", size=1, overwrite=False)[0]["error"], "exists")
        self.assertEqual(self.call("upload", "app/link", b"x", size=1, overwrite=True)[0]["error"], "not_file")
        (self.root / "app/a.yml").chmod(0o640)
        self.assertEqual(self.call("upload", "app/a.yml", b"dois", size=4, overwrite=True)[0], {})
        self.assertEqual((self.root / "app/a.yml").stat().st_mode & 0o777, 0o640)

    def test_interrupted_upload_leaves_nothing(self):
        before = sorted(os.listdir(self.root / "app"))
        self.assertEqual(self.call("upload", "app/a.yml", b"xx", size=9, overwrite=True)[0]["error"], "incomplete")
        self.assertEqual((self.root / "app/a.yml").read_text(), "um\n")
        self.assertEqual(sorted(os.listdir(self.root / "app")), before)

    def test_download(self):
        self.assertEqual(self.call("download", "app/a.yml"), ({"size": 3}, b"um\n"))
        self.assertEqual(self.call("download", "app/link")[0]["error"], "link")

    def test_rename_never_replaces(self):
        (self.root / "app/b.yml").write_text("b")
        self.assertEqual(self.call("rename", "app/a.yml", name="b.yml")[0]["error"], "exists")
        self.assertEqual(self.call("rename", "app/a.yml", name="c.yml")[0], {})
        self.assertEqual((self.root / "app/c.yml").read_text(), "um\n")

    def test_delete_does_not_follow_links(self):
        self.assertEqual(self.call("delete", "app/link")[0], {})
        (self.root / "app/fora").symlink_to(self.top / "alvo")
        (self.top / "alvo").mkdir()
        (self.top / "alvo/x").write_text("x")
        self.assertEqual(self.call("delete", "app")[0], {})
        self.assertFalse((self.root / "app").exists())
        self.assertTrue((self.top / "alvo/x").exists())
        self.assertTrue((self.top / "segredo").exists())

    def test_delete_refuses_mounted_folder(self):
        with mock.patch.object(files_agent, "mounted_inside", return_value=True):
            self.assertEqual(self.call("delete", "app")[0]["error"], "mounted")
        self.assertTrue((self.root / "app/a.yml").exists())

    def test_create_never_replaces(self):
        self.assertEqual(self.call("create", "app/a.yml", kind="file")[0]["error"], "exists")
        self.assertEqual(self.call("create", "app/novo", kind="dir")[0], {})
        self.assertTrue((self.root / "app/novo").is_dir())


if __name__ == "__main__":
    unittest.main()
