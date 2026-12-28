"""Versão do VerticeLab. Atualize VERSION a cada release (docs/RELEASE.md)."""

import os

VERSION = "4.6.0-rc.2"
# Commit usado no build, passado pelo install.sh. Vazio quando a imagem é montada sem ele.
COMMIT = os.getenv("VERTICELAB_COMMIT", "").strip()
