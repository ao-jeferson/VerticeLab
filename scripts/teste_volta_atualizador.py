"""[R12] Prova de volta automática do atualizador, no job docker-rust do CI (containers de verdade).

Como funciona:
- O painel que está no ar é a versão atual do repositório (compose do CI já de pé).
- A "versão falsa" é um nome de tag que o atualizador espera e que o painel nunca vai responder
  (`4.99.0-falsa`). Assim, `_saudavel` nunca vê essa versão e a troca falha de forma real, depois
  do build e do recreate do container, no mesmo caminho que um release ruim seguiria.
- O atualizador então volta sozinho: imagem anterior, banco, dados e compose da versão anterior.

Passos que o CI não cobre e que são simulados aqui, com motivo:
- `_confere_versao_no_codigo`: o app/version.py do repositório não diz a versão falsa, então a
  conferência é pulada. Nada mais do código de volta é desligado.
- `HEALTH_SECONDS`: reduzido para 60 s, só para o teste não esperar 180 s.
- `STATE_FILE` e `BACKUPS`: apontam para pasta temporária, para não gravar no servidor.

Se o teste falhar, o CI mostra o estado e o passo; este arquivo não toca o servidor real.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))

import panel_updater  # noqa: E402

VERSAO_FALSA = "4.99.0-falsa"


def main() -> int:
    antes = subprocess.run(["docker", "inspect", "-f", "{{.Image}}", panel_updater.UI], capture_output=True, text=True).stdout.strip()
    if not antes:
        print("O container do painel não está de pé. Nada a testar.")
        return 1
    versao_em_uso = panel_updater._versao_em_uso()
    print(f"Versão no ar antes do teste: {versao_em_uso}")
    commit = subprocess.run(["git", "-C", str(RAIZ), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    with tempfile.TemporaryDirectory() as pasta_teste:
        backups = Path(pasta_teste) / "backups"
        with mock.patch.object(panel_updater, "STATE_FILE", Path(pasta_teste) / "estado.json"), \
                mock.patch.object(panel_updater, "ESTADO", {}), \
                mock.patch.object(panel_updater, "BACKUPS", backups), \
                mock.patch.object(panel_updater, "HEALTH_SECONDS", 60), \
                mock.patch.object(panel_updater, "_confere_versao_no_codigo", lambda versao: None), \
                mock.patch.object(panel_updater, "_poda_copias", lambda atual: None), \
                mock.patch.object(panel_updater.time, "sleep", lambda s: None), \
                mock.patch.object(panel_updater, "_versao", return_value=VERSAO_FALSA), \
                mock.patch.object(panel_updater, "_versao_em_uso", return_value=versao_em_uso):
            panel_updater.aplica(VERSAO_FALSA, commit)
            estado = dict(panel_updater.ESTADO)

    depois = subprocess.run(["docker", "inspect", "-f", "{{.Image}}", panel_updater.UI], capture_output=True, text=True).stdout.strip()
    versao_depois = panel_updater._versao_em_uso()
    print(json.dumps({"estado": estado.get("estado"), "erro": estado.get("erro", "")[:300], "passos": estado.get("passos", [])[-8:]}, ensure_ascii=False, indent=2))

    falhas = []
    if estado.get("estado") != "revertida":
        falhas.append(f"estado esperado 'revertida', veio {estado.get('estado')!r}")
    if versao_depois != versao_em_uso:
        falhas.append(f"versão depois da volta é {versao_depois!r}, esperava {versao_em_uso!r}")
    if not depois:
        falhas.append("o container do painel não voltou")
    if falhas:
        print("FALHOU: " + "; ".join(falhas))
        return 1
    print("Volta automática provada no CI: versão falsa falhou e o painel voltou à versão anterior.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
