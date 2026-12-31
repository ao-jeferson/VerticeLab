"""Documentação da API em inglês e português (Swagger/OpenAPI).

O contrato gerado pelo FastAPI é enriquecido aqui: cada operação ganha
descrição nos dois idiomas, a etiqueta do grupo nos dois idiomas, o esquema
de sessão por cookie, as respostas 401/403 e a marca de qual backend atende
a rota hoje (Rust liberado, Rust pendente, só Rust ou Python), lida de
backend-rs/src/rotas_liberadas.json quando o arquivo existe ao lado do app.

A página do Swagger fica em /api/docs e o esquema em /api/openapi.json,
atrás da sessão de administrador. Os endereços públicos padrão do FastAPI
(/docs, /redoc, /openapi.json) ficam desligados.
"""

import json
import re
from pathlib import Path

# Recurso por segmento de caminho: (inglês, português).
RECURSOS = {
    "activity": ("activity history", "histórico de atividades"),
    "admin": ("administration", "administração"),
    "ai": ("AI connections", "conexões de IA"),
    "alerts": ("alerts", "alertas"),
    "app-backups": ("app backups", "cópias dos apps"),
    "app-updates": ("app updates", "atualizações de apps"),
    "apps": ("apps", "apps"),
    "auth": ("authentication", "autenticação"),
    "backups": ("backups", "cópias de segurança"),
    "catalog": ("app catalog", "catálogo de apps"),
    "cloudflare": ("Cloudflare", "Cloudflare"),
    "config": ("configuration", "configuração"),
    "containers": ("containers", "contêineres"),
    "credentials": ("credentials", "credenciais"),
    "deploys": ("deployments", "implantações"),
    "disks": ("disks", "discos"),
    "dns": ("DNS", "DNS"),
    "docs": ("API documentation", "documentação da API"),
    "files": ("files", "arquivos"),
    "dav": ("WebDAV drive", "disco WebDAV"),
    "gitops": ("GitOps state", "estado GitOps"),
    "groups": ("groups", "grupos"),
    "history": ("history", "histórico"),
    "home-layout": ("home layout", "layout do Início"),
    "host": ("host", "servidor"),
    "komodo": ("Komodo", "Komodo"),
    "metrics": ("metrics", "métricas"),
    "networks": ("networks", "redes"),
    "notifications": ("notifications", "notificações"),
    "openapi.json": ("OpenAPI schema", "esquema OpenAPI"),
    "publish": ("publishing", "publicação"),
    "routes": ("routes", "rotas"),
    "setup": ("first-run setup", "instalação inicial"),
    "shortcuts": ("shortcuts", "atalhos"),
    "smart": ("SMART disk health", "saúde SMART dos discos"),
    "system": ("system status", "estado do sistema"),
    "todos": ("to-do items", "tarefas"),
    "users": ("users", "usuários"),
    "volumes": ("volumes", "volumes"),
    "wallpapers": ("wallpapers", "papéis de parede"),
    "weather": ("weather", "clima"),
    "widgets": ("widgets", "widgets"),
}

VERBOS = {
    "get": ("Reads", "Lê"),
    "post": ("Creates or runs", "Cria ou executa"),
    "put": ("Replaces or updates", "Substitui ou atualiza"),
    "patch": ("Updates part of", "Atualiza parte de"),
    "delete": ("Removes", "Remove"),
    "head": ("Reads headers of", "Lê os cabeçalhos de"),
    "options": ("Lists methods for", "Lista os métodos de"),
    "propfind": ("Lists (WebDAV)", "Lista (WebDAV)"),
    "mkcol": ("Creates a folder in", "Cria uma pasta em"),
}

BACKENDS = {
    "liberadas": ("Rust (parity proven)", "Rust (paridade provada)"),
    "pendentes": ("Python (Rust port pending parity)", "Python (porte Rust aguardando paridade)"),
    "soNoRust": ("Rust only", "só Rust"),
    "sonda": ("Rust (health probe)", "Rust (sonda de saúde)"),
    "python": ("Python", "Python"),
}


def _recurso(caminho: str) -> tuple:
    segmentos = [s for s in caminho.split("/") if s and not s.startswith("{")]
    for seg in reversed(segmentos):
        if seg in RECURSOS:
            return RECURSOS[seg]
    nome = segmentos[-1].replace("-", " ") if segmentos else "panel"
    return (nome, nome)


def _grupo(caminho: str) -> str:
    segmentos = [s for s in caminho.split("/") if s and not s.startswith("{")]
    if segmentos and segmentos[0] == "api" and len(segmentos) > 1:
        return segmentos[1]
    return segmentos[0] if segmentos else "panel"


def _normaliza(caminho: str) -> str:
    return re.sub(r":\w+|\{[^}]*\}", "{}", caminho)


def _backends() -> dict:
    """Mapa (método, caminho normalizado) -> chave de BACKENDS."""
    mapa = {}
    candidatos = [
        Path(__file__).resolve().parent.parent / "backend-rs" / "src" / "rotas_liberadas.json",
        Path("/app/backend-rs/src/rotas_liberadas.json"),
    ]
    for arquivo in candidatos:
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for chave in ("liberadas", "pendentes", "soNoRust", "sonda"):
            for metodo, caminho in dados.get(chave, []):
                mapa[(metodo.upper(), _normaliza(caminho))] = chave
        break
    return mapa


def enriquece(esquema: dict, versao: str) -> dict:
    """Devolve o OpenAPI com descrições em inglês e português. Não altera a entrada."""
    esquema = json.loads(json.dumps(esquema))
    info = esquema.setdefault("info", {})
    info["title"] = "VerticeLab API"
    info["version"] = versao
    info["description"] = (
        "**English:** REST API of the VerticeLab homelab panel. Sign in through the panel first; "
        "every `/api/` route needs the session cookie, and administration routes need an admin account. "
        "Each operation states which backend answers it today (Rust with proven parity, Python, or Rust only), "
        "because the panel is migrating from Python to Rust route by route.\n\n"
        "**Português:** API REST do painel de homelab VerticeLab. Entre pelo painel antes; "
        "toda rota `/api/` exige o cookie de sessão, e rotas de administração exigem conta de administrador. "
        "Cada operação diz qual backend responde hoje (Rust com paridade provada, Python ou só Rust), "
        "porque o painel está migrando de Python para Rust rota a rota."
    )
    componentes = esquema.setdefault("components", {})
    componentes.setdefault("securitySchemes", {})["sessionCookie"] = {
        "type": "apiKey",
        "in": "cookie",
        "name": "vl_session",
        "description": "Panel session cookie / Cookie de sessão do painel.",
    }
    backends = _backends()
    grupos = {}
    for caminho, item in esquema.get("paths", {}).items():
        grupo = _grupo(caminho)
        en, pt = RECURSOS.get(grupo, (grupo.replace("-", " "), grupo.replace("-", " ")))
        grupos[grupo] = f"{en} / {pt}"
        recurso_en, recurso_pt = _recurso(caminho)
        for metodo, operacao in item.items():
            if metodo.lower() not in VERBOS or not isinstance(operacao, dict):
                continue
            verbo_en, verbo_pt = VERBOS[metodo.lower()]
            backend = backends.get((metodo.upper(), _normaliza(caminho)), "python")
            backend_en, backend_pt = BACKENDS[backend]
            original = (operacao.get("description") or "").strip()
            descricao = (
                f"**English:** {verbo_en} {recurso_en}. Backend today: {backend_en}.\n\n"
                f"**Português:** {verbo_pt} {recurso_pt}. Backend hoje: {backend_pt}."
            )
            if original:
                descricao += f"\n\n{original}"
            operacao["description"] = descricao
            operacao["tags"] = [grupo]
            operacao["x-verticelab-backend"] = backend
            if caminho.startswith("/api/"):
                operacao["security"] = [{"sessionCookie": []}]
                respostas = operacao.setdefault("responses", {})
                respostas.setdefault("401", {"description": "Not signed in / Sem sessão"})
                respostas.setdefault("403", {"description": "Admin only, or password change required / Só administrador, ou troca de senha pendente"})
    esquema["tags"] = [
        {"name": nome, "description": grupos[nome]} for nome in sorted(grupos)
    ]
    return esquema
