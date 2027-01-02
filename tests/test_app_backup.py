"""python -m unittest discover -s tests"""

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import app_backup
import app_folders
import kopia


def container(name, project="", mounts=(), state="running", depends="", network="", service=""):
    labels = {"com.docker.compose.project": project, "com.docker.compose.service": service or name} if project else {}
    if depends:
        labels["com.docker.compose.depends_on"] = depends
    return {
        "Id": f"id-{name}", "Names": [f"/{name}"], "Labels": labels, "State": state, "Image": "img",
        "HostConfig": {"NetworkMode": network},
        "Mounts": [
            {"Type": "volume", "Name": source, "Source": f"/var/lib/docker/volumes/{source}/_data", "Destination": dest, "RW": rw}
            if not source.startswith("/") else {"Type": "bind", "Source": source, "Destination": dest, "RW": rw}
            for source, dest, rw in mounts
        ],
    }


class FoldersTest(unittest.TestCase):
    def test_reads_what_is_really_mounted(self):
        found = app_folders.folders("arr", [
            container("sonarr", "arr", [("/opt/homelab/arr", "/config", True), ("/etc/localtime", "/etc/localtime", False), ("/srv", "/host", True)]),
            container("radarr", "arr", [("/opt/homelab/arr/radarr", "/config", True), ("a" * 64, "/dados", True)]),
        ])
        self.assertEqual([f["path"] for f in found], ["/opt/homelab/arr", f"/var/lib/docker/volumes/{'a' * 64}/_data"])
        self.assertTrue(found[1]["anonymous"])

    def test_says_which_services_are_pinned_to_an_image(self):
        web, db, other = container("web", "x"), container("db", "x"), container("y", "y")
        web["Image"], db["Image"], other["Image"] = "a/b:latest@sha256:" + "1" * 64, "postgres:16", "c@sha256:" + "2" * 64
        self.assertEqual(app_folders.pinned("x", [web, db, other]), ["web"])

    def test_shared_folder_says_with_whom(self):
        apps = [container("a", "a", [("/dados/fotos", "/f", True)]), container("b", "b", [("/dados/fotos/2026", "/f", False)]),
                container("verticelab-kopia", "verticelab", [("/dados/fotos", "/f", False)])]
        self.assertEqual(app_folders.folders("a", apps)[0]["shared_with"], ["b"])

    def test_layer_files_ignores_noise_and_mounts(self):
        changes = [{"Path": p, "Kind": 1} for p in
                   ("/app", "/app/data", "/app/data/gotify.db", "/tmp/x", "/etc/passwd", "/root/.cache/y", "/data", "/app/run.pid")]
        self.assertEqual(app_folders.layer_files(changes, ["/data"]), ["/app/data/gotify.db"])


class PauseTest(unittest.TestCase):
    def test_database_starts_first_and_writers_stop_together(self):
        apps = [
            container("web", "x", [("/d/x", "/data", True)], depends="db:service_healthy:false"),
            container("db", "x", [("/d/db", "/var/lib/postgresql/data", True)]),
            container("sync", "sync", [("/d/x", "/sync", True)]),
            container("leitor", "leitor", [("/d/x", "/ler", False)]),
            container("parado", "x", state="exited"),
        ]
        self.assertEqual([c["Names"][0] for c in app_folders.to_pause("x", ["/d/x"], apps)], ["/db", "/web", "/sync"])

    def test_network_users_stop_and_return_after_the_owner(self):
        apps = [container("torrent", "t", network="container:id-vpn"), container("vpn", "vpn")]
        self.assertEqual([c["Names"][0] for c in app_folders.to_pause("vpn", [], apps)], ["/vpn", "/torrent"])


class MatchTest(unittest.TestCase):
    def folder(self, key, source, service, dest):
        return {"key": key, "kind": "bind", "source": source, "uses": [{"service": service, "dest": dest}]}

    def test_follows_the_path_inside_the_app_then_the_folder(self):
        old = [self.folder("1", "/a", "web", "/data"), self.folder("2", "/b", "web", "/data2")]
        now = [self.folder("9", "/novo", "web", "/data"), self.folder("2", "/b", "web", "/app/data2")]
        pairs, missing = app_folders.match(old, now)
        self.assertEqual([(a["key"], b["key"]) for a, b in pairs], [("1", "9"), ("2", "2")])
        self.assertEqual(missing, [])

    def test_folder_without_a_place_is_reported(self):
        pairs, missing = app_folders.match([self.folder("1", "/a", "web", "/data")], [self.folder("2", "/b", "db", "/x")])
        self.assertEqual((pairs, len(missing)), ([], 1))


class ScheduleTest(unittest.TestCase):
    def state(self, frequency, attempted):
        return {"settings": {"hour": 3, "timezone": "America/Sao_Paulo"}, "apps": {"x": {"frequency": frequency, "attempted_at": attempted.timestamp()}}}

    def test_daily_uses_the_local_hour(self):
        attempted = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)
        before, after = datetime(2026, 12, 26, 5, 59, tzinfo=timezone.utc), datetime(2026, 12, 26, 6, 0, tzinfo=timezone.utc)
        self.assertEqual(app_backup.due(self.state("daily", attempted), before), [])
        self.assertEqual(app_backup.due(self.state("daily", attempted), after), ["x"])
        self.assertEqual(app_backup.due(self.state("off", attempted), after), [])

    def test_weekly_runs_on_sunday(self):
        slot = app_backup.last_slot("weekly", 3, "America/Sao_Paulo", datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc))
        self.assertEqual((slot.weekday(), slot.day, slot.hour), (6, 20, 3))


class SpaceTest(unittest.TestCase):
    def check(self, total, free, saved=()):
        app_backup._check_space(mock.Mock(available=lambda: free), "x", total, [{"size": s} for s in saved])

    def test_refuses_what_does_not_fit(self):
        gib = 1024**3
        self.check(10 * gib, 12 * gib)
        self.check(10 * gib, 2 * gib, saved=[10 * gib])
        for total, free in ((10 * gib, 10 * gib), (None, 100 * gib)):
            with self.assertRaises(app_backup.BackupError):
                self.check(total, free)


class StateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.object(app_backup, "STATE_FILE", Path(tmp.name) / "s.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_failure_keeps_the_last_good_backup(self):
        app_backup._update_app("x", last_ok={"at": "ontem"})
        with mock.patch.object(app_backup, "_backup", side_effect=app_backup.BackupError("sem espaço")):
            with self.assertRaises(app_backup.BackupError):
                app_backup.run_backup("x", "manual")
        view = app_backup.summary("x")
        self.assertEqual((view["last"]["state"], view["last_ok"]), ("failed", {"at": "ontem"}))

    def test_backup_with_a_warning_exists_but_keeps_the_warning(self):
        with mock.patch.object(app_backup, "_backup", return_value=({"id": "1", "size": 1}, "incompleto")):
            app_backup.run_backup("x", "manual")
        view = app_backup.summary("x")
        self.assertEqual((view["last"]["state"], view["last_ok"]["id"]), ("warning", "1"))

    def interrupted(self, done=False, undo=None, journal=True):
        app_backup._update_app("x", last={"state": "ok"}, restored={"state": "ok", "from": "velho"}, restoring={"from": "ontem", "done": done})
        if journal:
            app_backup._update(lambda s: s.update(journal={"app": "x", "stopped": ["1"], "undo": undo}))
        with mock.patch.object(app_backup, "_start", return_value=[]), mock.patch.object(app_backup, "_repository") as repo:
            app_backup.recover()
        app = app_backup._load()["apps"]["x"]
        self.assertEqual((app["last"], app["restoring"], app["restored"]["from"]), ({"state": "ok"}, None, "ontem"))
        self.assertEqual(repo.called, bool(undo))
        return app["restored"]

    def test_interrupted_restore_is_not_shown_as_the_previous_one(self):
        undone = self.interrupted(undo={"root": "k", "folders": []})
        self.assertEqual(undone["state"], "failed")
        self.assertIn("devolvidos", undone["message"])
        for journal in (True, False):
            self.assertIn("Nada foi alterado", self.interrupted(journal=journal)["message"])
            self.assertEqual(self.interrupted(done=True, journal=journal)["state"], "warning")

    def test_interrupted_backup_is_a_failed_backup(self):
        app_backup._update(lambda s: s.update(journal={"app": "x", "stopped": ["1"], "undo": None}))
        with mock.patch.object(app_backup, "_start", return_value=["sem rede"]):
            app_backup.recover()
        self.assertIn("sem rede", app_backup.summary("x")["last"]["message"])

    def test_restore_marks_when_the_data_is_back(self):
        folder = {"key": "k", "kind": "bind", "source": "/d", "path": "/d", "blocked": False, "uses": [{"service": "x", "dest": "/data"}]}
        seen = []
        repo = mock.Mock()
        repo.snapshots.return_value = []
        repo.available.return_value = 1024**4
        repo.snapshot.return_value = {"id": "s", "root": "r"}
        repo.restore.side_effect = lambda *a: seen.append(app_backup._load()["apps"]["x"]["restoring"]["done"])

        def stop(app, paths, containers):
            app_backup._update(lambda s: s.update(journal={"app": app, "stopped": [], "undo": None}))
            return []

        def after(chosen):
            seen.append(app_backup._load()["apps"]["x"]["restoring"]["done"])
            return ""

        with mock.patch.multiple(app_backup, _containers=mock.Mock(return_value=[]), _chosen=mock.Mock(return_value=[folder]),
                                 _repository=mock.Mock(return_value=repo), _probe=mock.Mock(return_value={"k": {"size": 1, "free": 1024**4}}),
                                 _describe=mock.Mock(return_value=""), _stop=stop, _resume=mock.Mock(return_value=[])):
            app_backup.run_restore("x", {"id": "1", "at": "ontem", "size": 1, "root": "a", "info": {"folders": [folder]}}, after)
        self.assertEqual(seen, [False, True])

    def test_finished_restore_leaves_no_marker(self):
        for effect, state in ((None, "ok"), (app_backup.BackupError("x"), "failed")):
            with mock.patch.object(app_backup, "_restore", side_effect=effect, return_value=""):
                try:
                    app_backup.run_restore("x", {"at": "2026-12-26T10:00:00Z"})
                except app_backup.BackupError:
                    pass
            app = app_backup._load()["apps"]["x"]
            self.assertEqual((app["restoring"], app["restored"]["state"]), (None, state))

    def test_half_restored_app_stays_stopped(self):
        app_backup._update(lambda s: s.update(journal={"app": "x", "stopped": ["1"], "undo": {"root": "k", "folders": []}}))
        with mock.patch.object(app_backup, "_start") as start:
            self.assertEqual(app_backup._resume(), [])
        start.assert_not_called()

    def test_key_file_is_private_and_not_in_the_overview(self):
        app_backup._update(lambda s: s["settings"].update(password="segredo"))
        self.assertEqual(app_backup.STATE_FILE.stat().st_mode & 0o777, 0o600)
        with mock.patch.object(app_backup, "_containers", return_value=[]):
            self.assertNotIn("segredo", str(app_backup.overview()))

    def test_backup_folder_cannot_hold_app_data(self):
        for bad in ("/", "/mnt", "/etc/x", "/srv/stacks/a", "/mnt/../srv/stacks"):
            with self.assertRaises(ValueError):
                app_backup.update_settings(3, "America/Sao_Paulo", bad)


class KopiaTest(unittest.TestCase):
    def test_common_errors_are_explained(self):
        self.assertIn("sem espaço", kopia._reason("write: no space left on device"))
        self.assertIn("chave", kopia._reason("open: invalid repository password"))


if __name__ == "__main__":
    unittest.main()


class SameDiskTest(unittest.TestCase):
    """Uma união mergerfs conta todos os discos dos volumes que a formam (Discos: pedido do cartão #8)."""

    VOLUMES = [
        {"mount": "/", "source": "/dev/sda2", "fs": "ext4", "disks": ["sda"]},
        {"mount": "/srv/disco1", "source": "/dev/sdb1", "fs": "ext4", "disks": ["sdb"]},
        {"mount": "/srv/disco2", "source": "/dev/sdc1", "fs": "ext4", "disks": ["sdc"]},
        {"mount": "/srv/uniao", "source": "/srv/disco1:/srv/disco2", "fs": "mergerfs", "disks": []},
    ]

    def test_union_counts_every_branch_disk(self):
        with mock.patch.object(app_backup.host_disks, "install_volumes", return_value=self.VOLUMES):
            self.assertEqual(app_backup._disks_of("/srv/uniao/app"), {"sdb", "sdc"})
            self.assertEqual(app_backup._disks_of("/srv/disco1/backups"), {"sdb"})
            self.assertEqual(app_backup._disks_of("/home/x"), {"sda"})


class MirrorSpaceTest(unittest.TestCase):
    STATE = {"settings": {"mirror": "/mnt/ext", "location": "/srv/backup"}}

    def test_warns_before_copy_when_destination_is_too_small(self):
        with mock.patch.object(app_backup, "_load", return_value=self.STATE), \
                mock.patch.object(app_backup, "mirror_space", return_value=(1 * app_backup.GIB, 5 * app_backup.GIB)), \
                mock.patch.object(app_backup, "_repository") as repo, \
                mock.patch.object(app_backup, "_log"):
            warning = app_backup._mirror()
        repo.assert_not_called()
        self.assertIn("não foi feita", warning)
        self.assertIn("5.0 GB", warning)

    def test_copies_when_it_fits(self):
        with mock.patch.object(app_backup, "_load", return_value=self.STATE), \
                mock.patch.object(app_backup, "mirror_space", return_value=(10 * app_backup.GIB, 5 * app_backup.GIB)), \
                mock.patch.object(app_backup, "_repository") as repo:
            warning = app_backup._mirror()
        repo.return_value.sync_to.assert_called_once_with("/mnt/ext")
        self.assertEqual(warning, "")


class MirrorWithMediaTest(unittest.TestCase):
    """Com mídia, a cópia externa leva os dois repositórios e o tamanho soma os dois.
    Sem mídia, o caminho é o de hoje."""

    STATE = {"settings": {"mirror": "/mnt/ext", "location": "/srv/backup"},
             "media": {"app": {"password": "senha-da-midia"}}}

    def test_sem_midia_nao_mexe_no_caminho_de_hoje(self):
        state = {"settings": {"mirror": "/mnt/ext", "location": "/srv/backup"}}
        with mock.patch.object(app_backup, "_load", return_value=state), \
                mock.patch.object(app_backup, "mirror_space", return_value=(10 * app_backup.GIB, 1)) as space, \
                mock.patch.object(app_backup, "_repository") as repo:
            app_backup._mirror()
        space.assert_called_once_with("/mnt/ext", "/srv/backup", [])
        repo.return_value.sync_to.assert_called_once_with("/mnt/ext")

    def test_copia_os_dois_repositorios_e_soma_o_espaco(self):
        media = app_backup.media_location("/srv/backup", "app")
        with mock.patch.object(app_backup, "_load", return_value=self.STATE), \
                mock.patch.object(app_backup, "mirror_space", return_value=(10 * app_backup.GIB, 5 * app_backup.GIB)) as space, \
                mock.patch.object(app_backup, "_repository") as repo, \
                mock.patch.object(app_backup.kopia, "Repository") as other, \
                mock.patch.object(app_backup, "_update_app"):
            warning = app_backup._mirror()
        space.assert_called_once_with("/mnt/ext", "/srv/backup", [media])
        repo.return_value.sync_to.assert_called_once_with("/mnt/ext")
        other.assert_called_once_with(media, "senha-da-midia")
        other.return_value.sync_to.assert_called_once_with("/mnt/ext/midia/app")
        self.assertEqual(warning, "")

    def test_aviso_quando_os_dois_nao_cabem(self):
        with mock.patch.object(app_backup, "_load", return_value=self.STATE), \
                mock.patch.object(app_backup, "mirror_space", return_value=(1 * app_backup.GIB, 5 * app_backup.GIB)), \
                mock.patch.object(app_backup, "_repository") as repo, \
                mock.patch.object(app_backup, "_log"):
            warning = app_backup._mirror()
        repo.assert_not_called()
        self.assertIn("5.0 GB", warning)


class RecoverUndoTest(unittest.TestCase):
    """Recuperação após queda: diário antigo (sem mídia) volta como antes; diário novo também devolve a mídia."""

    STATE = {"settings": {"location": "/srv/backup", "mirror": ""}, "media": {"app": {"password": "senha-da-midia"}}}

    def test_diario_antigo_sem_midia_so_restaura_o_principal(self):
        undo = {"root": "r1", "folders": [{"key": "a"}]}
        with mock.patch.object(app_backup, "_repository") as repo, \
                mock.patch.object(app_backup.kopia, "Repository") as media:
            app_backup._undo_restore({"settings": self.STATE["settings"]}, undo)
        repo.return_value.restore.assert_called_once_with("r1", [({"key": "a"}, {"key": "a"})])
        media.assert_not_called()

    def test_diario_novo_devolve_principal_e_midia(self):
        undo = {"root": "r1", "folders": [{"key": "a"}],
                "midia": {"app": "app", "root": "r2", "folders": [{"key": "m"}]}}
        with mock.patch.object(app_backup, "_repository") as repo, \
                mock.patch.object(app_backup.kopia, "Repository") as media:
            app_backup._undo_restore(self.STATE, undo)
        repo.return_value.restore.assert_called_once_with("r1", [({"key": "a"}, {"key": "a"})])
        media.assert_called_once_with(app_backup.media_location("/srv/backup", "app"), "senha-da-midia")
        media.return_value.restore.assert_called_once_with("r2", [({"key": "m"}, {"key": "m"})])


class MediaCopyOfTest(unittest.TestCase):
    """Achar a cópia de mídia de um backup principal: sem chave de mídia, não há cópia a procurar."""

    def test_sem_chave_de_midia_nao_procura_nada(self):
        state = {"settings": {"location": "/srv/backup"}, "media": {"app": {"password": ""}}}
        with mock.patch.object(app_backup.kopia, "Repository") as repo:
            self.assertIsNone(app_backup._media_copy_of(state, "app", {"id": "x"}))
        repo.assert_not_called()

    def test_acha_a_copia_ligada_pelo_principal(self):
        state = {"settings": {"location": "/srv/backup"}, "media": {"app": {"password": "senha"}}}
        snaps = [{"id": "m1", "tags": {"principal": "outro"}}, {"id": "m2", "tags": {"principal": "p1"}}]
        with mock.patch.object(app_backup.kopia, "Repository") as repo:
            repo.return_value.snapshots.return_value = snaps
            found = app_backup._media_copy_of(state, "app", {"id": "p1"})
        self.assertEqual(found["id"], "m2")


class MediaPerAppTest(unittest.TestCase):
    """Um repositório de mídia por app: uma falha aponta o app e os outros seguem; app sem chave fica de fora."""

    def test_falha_de_um_app_nao_para_os_outros(self):
        state = {"settings": {"mirror": "/mnt/ext", "location": "/srv/backup"},
                 "media": {"a": {"password": "pa"}, "b": {"password": "pb"}, "c": {"password": ""}}}
        ok, bad = mock.MagicMock(), mock.MagicMock()
        bad.sync_to.side_effect = app_backup.kopia.KopiaError("disco cheio")

        def repo(path, password):
            return bad if "/a" in path else ok

        with mock.patch.object(app_backup, "_load", return_value=state), \
                mock.patch.object(app_backup, "mirror_space", return_value=(10 * app_backup.GIB, 1)), \
                mock.patch.object(app_backup, "_repository"), \
                mock.patch.object(app_backup.kopia, "Repository", side_effect=repo), \
                mock.patch.object(app_backup, "_update_app"), \
                mock.patch.object(app_backup, "_log"):
            warning = app_backup._mirror()
        ok.sync_to.assert_called_once_with("/mnt/ext/midia/b")
        self.assertIn("a (disco cheio)", warning)
        self.assertNotIn("c (", warning)

    def test_app_que_nao_leva_ao_externo_fica_de_fora(self):
        state = {"settings": {"mirror": "/mnt/ext", "location": "/srv/backup"},
                 "media": {"a": {"password": "pa"}, "b": {"password": "pb"}},
                 "apps": {"a": {"externo": False}}}
        self.assertEqual([app for app, _ in app_backup._media_to_mirror(state)], ["b"])
        ok = mock.MagicMock()
        with mock.patch.object(app_backup, "_load", return_value=state), \
                mock.patch.object(app_backup, "mirror_space", return_value=(10 * app_backup.GIB, 1)) as space, \
                mock.patch.object(app_backup, "_repository"), \
                mock.patch.object(app_backup.kopia, "Repository", return_value=ok), \
                mock.patch.object(app_backup, "_update_app"), \
                mock.patch.object(app_backup, "_log"):
            warning = app_backup._mirror()
        self.assertEqual(warning, "")
        ok.sync_to.assert_called_once_with("/mnt/ext/midia/b")
        self.assertEqual(space.call_args[0][2], [app_backup.media_location("/srv/backup", "b")])

    def test_padrao_leva_ao_externo(self):
        state = {"settings": {"location": "/srv/backup"}, "media": {"a": {"password": "pa"}}, "apps": {}}
        self.assertTrue(app_backup._levar_externo(state, "a"))

    def test_app_sem_chave_nao_entra_na_lista(self):
        state = {"settings": {"location": "/srv/backup"}, "media": {"c": {"password": ""}, "b": {"password": "pb"}}}
        self.assertEqual(app_backup._media_apps(state), [("b", app_backup.media_location("/srv/backup", "b"))])


class UpdateMediaTest(unittest.TestCase):
    """Escolha de mídia pela tela: só pasta que entra no backup, e sempre ao menos uma pasta comum."""

    CHOSEN = [
        {"key": "dados", "path": "/a", "included": True, "blocked": False},
        {"key": "midia", "path": "/b", "included": True, "blocked": False},
    ]

    def _update(self, media, externo=None):
        saved = {}
        with mock.patch.object(app_backup, "_containers", return_value=[]), \
                mock.patch.object(app_backup, "resolve", return_value="app"), \
                mock.patch.object(app_backup, "_chosen", return_value=self.CHOSEN), \
                mock.patch.object(app_backup, "_load", return_value={"settings": {}, "apps": {}}), \
                mock.patch.object(app_backup, "_update_app", side_effect=lambda app, **v: saved.update(v)):
            app_backup.update_app("app", None, None, media, externo)
        return saved

    def test_marca_uma_pasta_como_midia(self):
        self.assertEqual(self._update({"/b": True, "/a": False}), {"media": ["midia"]})

    def test_recusa_pasta_que_nao_entra_no_backup(self):
        with self.assertRaises(ValueError):
            self._update({"/zzz": True})

    def test_recusa_marcar_todas_as_pastas(self):
        with self.assertRaises(ValueError):
            self._update({"/a": True, "/b": True})

    def test_grava_a_escolha_de_levar_ao_externo(self):
        self.assertEqual(self._update({"/b": False}, externo=False)["externo"], False)


class MediaWriteTest(unittest.TestCase):
    """Escrita da mídia: sem marcação, nada muda (caminho de hoje). Com marcação, a pasta vai ao repositório próprio."""

    FOLDERS = [{"key": "dados", "path": "/a"}, {"key": "midia", "path": "/b"}]

    def test_sem_marcacao_tudo_fica_no_principal(self):
        main, media = app_backup.split_media("app", self.FOLDERS, {"apps": {"app": {}}})
        self.assertIs(main, self.FOLDERS)
        self.assertEqual(media, [])

    def test_sem_app_no_estado_tambem_fica_igual(self):
        main, media = app_backup.split_media("app", self.FOLDERS, {"apps": {}})
        self.assertIs(main, self.FOLDERS)
        self.assertEqual(media, [])

    def test_pasta_marcada_vai_para_mídia(self):
        state = {"apps": {"app": {"media": ["midia"]}}}
        main, media = app_backup.split_media("app", self.FOLDERS, state)
        self.assertEqual([f["key"] for f in main], ["dados"])
        self.assertEqual([f["key"] for f in media], ["midia"])

    def test_recusa_marcar_todas(self):
        state = {"apps": {"app": {"media": ["dados", "midia"]}}}
        with self.assertRaises(app_backup.BackupError):
            app_backup.split_media("app", self.FOLDERS, state)

    def test_copia_de_midia_sem_pastas_nao_faz_nada(self):
        with mock.patch.object(app_backup, "_ensure_media_repository") as ensure:
            self.assertEqual(app_backup._copy_media("app", [], [], "manual"), "")
        ensure.assert_not_called()

    def test_falha_da_midia_vira_aviso_sem_derrubar_o_backup(self):
        with mock.patch.object(app_backup, "_ensure_media_repository", side_effect=app_backup.kopia.KopiaError("sem espaço")), \
                mock.patch.object(app_backup, "_log"):
            warning = app_backup._copy_media("app", self.FOLDERS[1:], [], "manual")
        self.assertIn("não foi copiada", warning)
        self.assertIn("sem espaço", warning)


class MirrorPreviewTest(unittest.TestCase):
    def test_lists_apps_by_last_good_size_without_target(self):
        state = {"settings": {"mirror": "", "location": "/srv/backup"},
                 "apps": {"a": {"last_ok": {"size": 10}}, "b": {"last_ok": {"size": 30}}, "c": {}}}
        with mock.patch.object(app_backup, "_load", return_value=state):
            preview = app_backup.mirror_preview()
        self.assertEqual([a["app"] for a in preview["apps"]], ["b", "a", "c"])
        self.assertEqual(preview["total"], 40)
        self.assertIsNone(preview["free"])

    def test_reports_why_destination_cannot_be_measured(self):
        state = {"settings": {"mirror": "/mnt/ext", "location": "/srv/backup"}, "apps": {}}
        with mock.patch.object(app_backup, "_load", return_value=state), \
                mock.patch.object(app_backup, "mirror_space", side_effect=OSError("sumiu")):
            preview = app_backup.mirror_preview()
        self.assertIn("sumiu", preview["error"])
