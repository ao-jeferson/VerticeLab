"""[R12] Volta automática do atualizador do painel, com o Docker e o Git trocados por simulações.

Cobre a decisão de `aplica`: se o painel novo não responde com a versão nova depois da troca,
a volta à versão anterior é chamada com a imagem antiga, e o estado fica como `revertida`.
Se a volta também falha, o estado fica como `falhou_reverter`. Antes da troca, nada é revertido.

Limite: isto não roda containers de verdade. A prova com Docker real (versão falsa que falha,
no job `docker-rust` do CI) ainda não existe e fica como pendência.
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))

import panel_updater  # noqa: E402


class _Resultado:
    def __init__(self, stdout: str = "", returncode: int = 0, stderr: str = ""):
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr


def _run_simulado(cmd, **_kwargs):
    if "rev-parse" in cmd and "--short" in cmd:
        return _Resultado("abc1234\n")
    if cmd[:2] == ["docker", "inspect"]:
        return _Resultado("sha256:imagem-antiga\n")
    return _Resultado("")


class RollbackDoAtualizadorTest(unittest.TestCase):
    def _executa(self, saudavel, reverte_side_effect=None, compose_config_ok=True):
        """Roda `aplica` com a troca simulada. `saudavel` é a sequência de respostas do health."""
        pasta = Path(tempfile.mkdtemp()) / "copia"
        compose = mock.Mock()

        def _compose_simulado(*args, **_kwargs):
            if args[:1] == ("config",) and not compose_config_ok:
                return _Resultado("", 1, "erro no compose")
            return _Resultado("")

        compose.side_effect = _compose_simulado
        reverte = mock.Mock(side_effect=reverte_side_effect)
        with tempfile.TemporaryDirectory() as estado_dir, \
                mock.patch.object(panel_updater, "STATE_FILE", Path(estado_dir) / "estado.json"), \
                mock.patch.object(panel_updater, "ESTADO", {}), \
                mock.patch.object(panel_updater, "_versao", return_value="4.99.0"), \
                mock.patch.object(panel_updater, "_versao_em_uso", return_value="4.98.0"), \
                mock.patch.object(panel_updater, "_containers", return_value={"app-a"}), \
                mock.patch.object(panel_updater, "_run", side_effect=_run_simulado), \
                mock.patch.object(panel_updater, "_compose", compose), \
                mock.patch.object(panel_updater, "_confere_versao_no_codigo"), \
                mock.patch.object(panel_updater, "_copia"), \
                mock.patch.object(panel_updater, "_poda_copias"), \
                mock.patch.object(panel_updater, "_saudavel", side_effect=saudavel), \
                mock.patch.object(panel_updater, "_reverte", reverte), \
                mock.patch.object(panel_updater, "BACKUPS", Path(estado_dir) / "backups"), \
                mock.patch.object(panel_updater.time, "sleep"), \
                mock.patch("builtins.print"):
            panel_updater.aplica("v4.99.0", "0000000aaaa")
            return dict(panel_updater.ESTADO), reverte

    def test_versao_nova_nao_responde_e_volta_para_a_anterior(self):
        # a versão nova não responde; a volta checa só a versão anterior (segunda resposta)
        estado, reverte = self._executa(saudavel=[False, True])
        self.assertEqual(estado["estado"], "revertida")
        reverte.assert_called_once()
        args = reverte.call_args.args
        self.assertEqual(args[1], "sha256:imagem-antiga")
        self.assertEqual(args[3], "4.98.0")

    def test_volta_tambem_falha_deixa_estado_falhou_reverter(self):
        def _volta_falha(*_a, **_k):
            raise panel_updater.Falha("o painel anterior também não respondeu")

        estado, reverte = self._executa(saudavel=[False, False], reverte_side_effect=_volta_falha)
        self.assertEqual(estado["estado"], "falhou_reverter")
        reverte.assert_called_once()

    def test_versao_nova_respondendo_conclui_sem_volta(self):
        estado, reverte = self._executa(saudavel=[True])
        self.assertEqual(estado["estado"], "concluida")
        reverte.assert_not_called()

    def test_falha_antes_da_troca_nao_reverte(self):
        estado, reverte = self._executa(saudavel=[True], compose_config_ok=False)
        self.assertEqual(estado["estado"], "falhou")
        reverte.assert_not_called()


if __name__ == "__main__":
    unittest.main()
