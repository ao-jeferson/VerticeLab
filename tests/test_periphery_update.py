"""Atualização do agente Periphery (infra/periphery/update.sh) com docker simulado.

Confere: sucesso troca a tag e só mexe no serviço do agente; falha de saúde
volta para a tag anterior; versão igual não mexe em nada; segredo do .env
nunca aparece na saída.
"""

import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "infra" / "periphery" / "update.sh"
SEGREDO = "passkey-de-teste-nao-pode-vazar"

DOCKER_FALSO = """#!/bin/sh
echo "$@" >> "$DOCKER_LOG"
if [ "$1" = "inspect" ]; then
  # Saudável só quando a tag gravada no .env é a que o teste marcou boa.
  tag="$(sed -n 's/^PERIPHERY_TAG=//p' "$AGENT_DIR/.env" | tail -n 1)"
  if [ "$tag" = "$TAG_BOA" ]; then echo running; else echo exited; fi
  exit 0
fi
exit 0
"""


class UpdatePeripheryTest(unittest.TestCase):
    def roda(self, alvo, tag_boa):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        agente = base / "agente"
        agente.mkdir()
        (agente / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
        (agente / ".env").write_text(
            f"PERIPHERY_BIND_IP=100.64.0.10\nPERIPHERY_PASSKEY={SEGREDO}\nPERIPHERY_TAG=1.19.5\n",
            encoding="utf-8",
        )
        binario = base / "bin"
        binario.mkdir()
        docker = binario / "docker"
        docker.write_text(DOCKER_FALSO, encoding="utf-8")
        docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
        # curl simulado: responde sempre, a saúde quem decide é o inspect.
        curl = binario / "curl"
        curl.write_text("#!/bin/sh\necho 404\n", encoding="utf-8")
        curl.chmod(curl.stat().st_mode | stat.S_IEXEC)
        log = base / "docker.log"
        env = {
            **os.environ,
            "PATH": f"{binario}:{os.environ['PATH']}",
            "DOCKER_LOG": str(log),
            "AGENT_DIR": str(agente),
            "TAG_BOA": tag_boa,
        }
        # sleep de verdade deixaria o teste da falha lento: encurta pelo PATH.
        sono = binario / "sleep"
        sono.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        sono.chmod(sono.stat().st_mode | stat.S_IEXEC)
        proc = subprocess.run(
            ["sh", str(SCRIPT), alvo, str(agente)],
            capture_output=True, text=True, env=env, timeout=60,
        )
        env_final = (agente / ".env").read_text(encoding="utf-8")
        chamadas = log.read_text(encoding="utf-8") if log.exists() else ""
        self.assertNotIn(SEGREDO, proc.stdout + proc.stderr)
        return proc, env_final, chamadas

    def test_sucesso_troca_a_tag_e_so_o_agente(self):
        proc, env_final, chamadas = self.roda("1.20.0", tag_boa="1.20.0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("result=updated version=1.20.0 previous=1.19.5", proc.stdout)
        self.assertIn("PERIPHERY_TAG=1.20.0", env_final)
        self.assertIn("compose pull komodo-periphery", chamadas)
        self.assertIn("compose up -d komodo-periphery", chamadas)

    def test_falha_de_saude_volta_para_a_anterior(self):
        proc, env_final, _ = self.roda("1.20.0", tag_boa="1.19.5")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("result=rolled_back version=1.19.5", proc.stdout)
        self.assertIn("PERIPHERY_TAG=1.19.5", env_final)

    def test_mesma_versao_nao_mexe(self):
        proc, env_final, chamadas = self.roda("1.19.5", tag_boa="1.19.5")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("result=unchanged", proc.stdout)
        self.assertNotIn("compose", chamadas)
        self.assertIn("PERIPHERY_TAG=1.19.5", env_final)

    def test_versao_invalida_recusa(self):
        proc, _, chamadas = self.roda("1.20.0;rm", tag_boa="1.20.0")
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn("compose", chamadas)


if __name__ == "__main__":
    unittest.main()
