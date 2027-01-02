"""Versão do VerticeLab. Atualize VERSION a cada release (docs/RELEASE.md)."""

from __future__ import annotations
import os

VERSION = "4.23.0"
# Commit usado no build, passado pelo install.sh. Vazio quando a imagem é montada sem ele.
COMMIT = os.getenv("VERTICELAB_COMMIT", "").strip()
