"""Boot id no volume: o Python grava e o Rust lê o mesmo valor (ver backend-rs/src/boot_id.rs)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import main  # noqa: E402


class BootIdNoVolume(unittest.TestCase):
    def test_arquivo_tem_o_mesmo_valor_do_processo(self):
        # O processo gravou o arquivo ao importar: o Rust, lendo o arquivo, responde o mesmo boot_id.
        self.assertEqual(main.BOOT_ID_FILE.read_text(encoding="utf-8").strip(), main.BOOT_ID)
        self.assertEqual(len(main.BOOT_ID), 32)

    def test_cada_inicio_grava_valor_novo(self):
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "boot-id"
            with mock.patch.object(main, "BOOT_ID_FILE", arq):
                primeiro = main._grava_boot_id()
                segundo = main._grava_boot_id()
            self.assertNotEqual(primeiro, segundo)
            self.assertEqual(arq.read_text(encoding="utf-8"), segundo)

    def test_sem_volume_nao_quebra(self):
        arq = Path("/nao-existe-\x00/boot-id")
        with mock.patch.object(main, "BOOT_ID_FILE", arq):
            self.assertEqual(len(main._grava_boot_id()), 32)


if __name__ == "__main__":
    unittest.main()
