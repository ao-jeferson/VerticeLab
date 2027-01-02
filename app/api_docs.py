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

from __future__ import annotations
import json
import re
from pathlib import Path

# Recurso por segmento de caminho: (inglês, português).
RECURSOS = {
    "activity": ("activity history", "histórico de atividades"),
    "authelia": ("single sign-on (Authelia)", "login único (Authelia)"),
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
    "home-integrations": ("home integrations", "integrações da Home"),
    "host": ("host", "servidor"),
    "hosts": ("hosts and host license", "hosts e licença de hosts"),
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
    "tailscale": ("Tailscale host terminal", "terminal de hosts Tailscale"),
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


# Rotas novas só do Rust que ainda não nascem do FastAPI. Entram aqui para o
# Swagger e a referência gerada continuarem completos e bilíngues; o backend
# que responde é marcado por rotas_liberadas.json (soNoRust).
ROTAS_SO_RUST = {
    "/api/home-integrations": {"get": {"summary": "Home integrations / Integrações da Home", "description": "Lists this account integrations without secrets. / Lista as integrações desta conta sem segredos.", "responses": {"200": {"description": "Integrations / Integrações"}}}},
    "/api/home-integrations/{kind}": {
        "put": {"summary": "Save home integration / Salvar integração da Home", "description": "Saves URL, username, parameters and secret on the server. The secret is never returned; empty keeps the saved one. / Salva endereço, usuário, parâmetros e segredo no servidor. O segredo nunca é devolvido; vazio mantém o salvo.", "parameters": [{"name": "kind", "in": "path", "required": True, "schema": {"type": "string"}}], "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["url"], "properties": {"url": {"type": "string"}, "username": {"type": "string"}, "secret": {"type": "string"}, "params": {"type": "object", "additionalProperties": {"type": "string"}}}}}}}, "responses": {"200": {"description": "Saved integration without secret / Integração salva sem segredo"}}},
        "delete": {"summary": "Remove home integration / Remover integração da Home", "description": "Removes this account integration and its secret. / Remove a integração desta conta e seu segredo.", "parameters": [{"name": "kind", "in": "path", "required": True, "schema": {"type": "string"}}], "responses": {"200": {"description": "Removed / Removida"}}},
    },
    "/api/home-integrations/{kind}/test": {"post": {"summary": "Test home integration / Testar integração da Home", "description": "Tests reachability from the server before saving, or the saved integration when URL is empty. / Testa o alcance a partir do servidor antes de salvar, ou a integração salva quando o endereço vem vazio.", "parameters": [{"name": "kind", "in": "path", "required": True, "schema": {"type": "string"}}], "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "properties": {"url": {"type": "string"}, "username": {"type": "string"}, "secret": {"type": "string"}, "params": {"type": "object", "additionalProperties": {"type": "string"}}}}}}}, "responses": {"200": {"description": "Test result / Resultado do teste"}}}},

    "/api/tailscale/hosts": {
        "get": {
            "summary": "Tailnet hosts / Hosts da tailnet",
            "description": "Lists peers reported by the local Tailscale daemon and the panel SSH key status. Admin only. / Lista os peers informados pelo daemon local do Tailscale e a situação da chave SSH do painel. Só administrador.",
            "responses": {"200": {"description": "Tailnet hosts and key status / Hosts da tailnet e situação da chave"}},
        }
    },
    "/api/tailscale/key": {
        "put": {
            "summary": "Save panel SSH key / Guardar chave SSH do painel",
            "description": "Stores an unencrypted private key after panel-password confirmation. The key is never returned. / Guarda uma chave privada sem senha após confirmar a senha do painel. A chave nunca é devolvida.",
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["password", "key"], "properties": {"password": {"type": "string"}, "key": {"type": "string"}}}}}},
            "responses": {"200": {"description": "Public key and fingerprint / Chave pública e impressão digital"}},
        },
        "delete": {
            "summary": "Remove panel SSH key / Remover chave SSH do painel",
            "description": "Removes the stored private and public key after panel-password confirmation. / Remove a chave privada e a pública guardadas após confirmar a senha do painel.",
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["password"], "properties": {"password": {"type": "string"}}}}}},
            "responses": {"200": {"description": "Key status / Situação da chave"}},
        },
    },
    "/api/tailscale/key/generate": {
        "post": {
            "summary": "Generate panel SSH key / Gerar chave SSH do painel",
            "description": "Generates an Ed25519 key in the panel data volume after panel-password confirmation. / Gera uma chave Ed25519 no volume de dados do painel após confirmar a senha do painel.",
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["password"], "properties": {"password": {"type": "string"}}}}}},
            "responses": {"200": {"description": "Public key and fingerprint / Chave pública e impressão digital"}},
        }
    },
    "/api/tailscale/hosts/{id}/ssh": {
        "put": {
            "summary": "Configure host SSH / Configurar SSH do host",
            "description": "Sets the SSH user and port for a current tailnet peer. The destination address always comes from Tailscale status. / Define usuário e porta SSH de um peer atual da tailnet. O endereço de destino sempre vem do estado do Tailscale.",
            "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}],
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["user", "port"], "properties": {"user": {"type": "string"}, "port": {"type": "integer", "minimum": 1, "maximum": 65535}}}}}},
            "responses": {"200": {"description": "Saved / Salvo"}},
        }
    },
    "/api/tailscale/sessions": {
        "get": {
            "summary": "Terminal sessions / Sessões do terminal",
            "description": "Active and recent terminal sessions, without commands or output. Admin only. / Sessões ativas e recentes do terminal, sem comandos nem saída. Só administrador.",
            "responses": {"200": {"description": "Active and recent sessions / Sessões ativas e recentes"}},
        }
    },
    "/api/hosts": {
        "get": {
            "summary": "Hosts, agent and license / Hosts, agente e licença",
            "description": "Lists Komodo hosts with status, apps, containers and Periphery agent version/health, plus the host-count license and the versioned GitOps file state. Missing readings stay empty. Admin only. / Lista os hosts do Komodo com estado, apps, contêineres e versão/saúde do agente Periphery, mais a licença por quantidade de hosts e o estado do arquivo GitOps versionado. Leitura ausente fica vazia. Só administrador.",
            "responses": {"200": {"description": "Hosts, license and GitOps state / Hosts, licença e estado GitOps"}},
        },
        "post": {
            "summary": "Register tailnet host / Cadastrar host da tailnet",
            "description": "Registers a remote Periphery agent by name and tailnet address only (100.64.0.0/10, fd7a:115c:a1e0::/48 or *.ts.net), after preview and confirmation, and versions the host count in verticelab/hosts.json without secrets. Blocked with code license_limit when the plan limit is reached; existing hosts keep working. Admin only. / Cadastra um agente Periphery remoto só com nome e endereço da tailnet (100.64.0.0/10, fd7a:115c:a1e0::/48 ou *.ts.net), após prévia e confirmação, e versiona a quantidade de hosts em verticelab/hosts.json sem segredos. Bloqueado com código license_limit ao atingir o limite do plano; hosts atuais continuam funcionando. Só administrador.",
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["name", "tailnet_address", "confirm"], "properties": {"name": {"type": "string"}, "tailnet_address": {"type": "string"}, "confirm": {"type": "boolean"}}}}}},
            "responses": {"200": {"description": "Registered host / Host cadastrado"}, "403": {"description": "License limit reached / Limite da licença atingido"}},
        },
    },
    "/api/hosts/plan": {
        "post": {
            "summary": "Preview host registration / Prévia do cadastro de host",
            "description": "Validates the tailnet address, checks the license and returns the GitOps file diff before registering. Writes nothing. Admin only. / Valida o endereço da tailnet, confere a licença e devolve o diff do arquivo GitOps antes do cadastro. Não grava nada. Só administrador.",
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["name", "tailnet_address"], "properties": {"name": {"type": "string"}, "tailnet_address": {"type": "string"}}}}}},
            "responses": {"200": {"description": "License verdict and diff / Veredito da licença e diff"}},
        }
    },
    "/api/hosts/license/plan": {
        "post": {
            "summary": "Preview host license / Prévia da licença de hosts",
            "description": "Returns the license verdict for the current host count and the GitOps diff for the new plan/limits. Free up to free_limit (default 3); paid above it, with configurable paid_limit (null means unlimited). Writes nothing. Admin only. / Devolve o veredito da licença para a quantidade atual de hosts e o diff GitOps do novo plano/limites. Gratuito até free_limit (padrão 3); pago acima, com paid_limit configurável (null é sem limite). Não grava nada. Só administrador.",
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["plan", "free_limit"], "properties": {"plan": {"type": "string", "enum": ["free", "paid"]}, "free_limit": {"type": "integer", "minimum": 1}, "paid_limit": {"type": ["integer", "null"], "minimum": 1}}}}}},
            "responses": {"200": {"description": "License verdict and diff / Veredito da licença e diff"}},
        }
    },
    "/api/hosts/license": {
        "put": {
            "summary": "Save host license / Salvar licença de hosts",
            "description": "Saves plan and limits to the versioned GitOps file after preview and confirmation. Hosts above the new limit keep working; only new registrations are blocked. Admin only. / Salva plano e limites no arquivo GitOps versionado após prévia e confirmação. Hosts acima do novo limite continuam funcionando; só cadastros novos ficam bloqueados. Só administrador.",
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["plan", "free_limit", "confirm"], "properties": {"plan": {"type": "string", "enum": ["free", "paid"]}, "free_limit": {"type": "integer", "minimum": 1}, "paid_limit": {"type": ["integer", "null"], "minimum": 1}, "confirm": {"type": "boolean"}}}}}},
            "responses": {"200": {"description": "Saved license / Licença salva"}},
        }
    },
    "/api/hosts/{id}": {
        "delete": {
            "summary": "Remove host / Remover host",
            "description": "Removes a remote host from Komodo and from the versioned file. Refuses the panel host and hosts that still have apps. Containers and folders on that host are not touched. Admin only. / Remove um host remoto do Komodo e do arquivo versionado. Recusa o host principal e hosts que ainda têm apps. Contêineres e pastas daquele host não são tocados. Só administrador.",
            "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}],
            "responses": {"200": {"description": "Removed / Removido"}},
        }
    },
    "/api/hosts/{id}/agent/update": {
        "post": {
            "summary": "Update Periphery agent / Atualizar agente Periphery",
            "description": "Updates only the Periphery agent container on a tailnet host to the Komodo Core version, through a fixed SSH command on the tailnet after panel-password confirmation. Health is checked on that host and it rolls back automatically to the previous version on failure; the result is recorded. Admin only. / Atualiza só o contêiner do agente Periphery num host da tailnet para a versão do Komodo Core, por comando SSH fixo na tailnet após confirmar a senha do painel. A saúde é conferida naquele host e ele volta sozinho para a versão anterior se falhar; o resultado fica registrado. Só administrador.",
            "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}],
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["password", "confirm"], "properties": {"password": {"type": "string"}, "confirm": {"type": "boolean"}}}}}},
            "responses": {"200": {"description": "Update result / Resultado da atualização"}},
        }
    },
    "/api/notifications/push/key": {
        "get": {
            "summary": "Web Push VAPID public key / Chave pública VAPID de Web Push",
            "description": "Generates a VAPID key pair on first request and returns the public key. The private key is stored in notifications.json (mode 600) and never returned. Admin only. / Gera um par de chaves VAPID na primeira solicitação e devolve a chave pública. A chave privada fica guardada em notifications.json (modo 600) e nunca é devolvida. Só administrador.",
            "responses": {"200": {"description": "Public VAPID key / Chave pública VAPID"}},
        }
    },
    "/api/notifications/push/subscribe": {
        "post": {
            "summary": "Register Web Push subscription / Registrar inscrição de Web Push",
            "description": "Adds or replaces a browser push subscription identified by endpoint. The subscription object (with endpoint, keys.p256dh, keys.auth from Push API) replaces any existing subscription with the same endpoint. Admin only. / Adiciona ou substitui uma inscrição de push do navegador identificada pela endpoint. O objeto de inscrição (com endpoint, keys.p256dh, keys.auth da Push API) substitui qualquer inscrição existente com a mesma endpoint. Só administrador.",
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object", "required": ["endpoint", "keys"], "properties": {"endpoint": {"type": "string"}, "keys": {"type": "object", "required": ["p256dh", "auth"], "properties": {"p256dh": {"type": "string"}, "auth": {"type": "string"}}}, "expirationTime": {"type": ["null", "integer"]}}}}}},
            "responses": {"200": {"description": "Subscription registered / Inscrição registrada"}},
        }
    },
    "/api/notifications/test/{channel}": {
        "post": {
            "summary": "Test notification channel / Testar canal de notificações",
            "description": "Sends a test message to the specified notification channel (ntfy, mqtt, push, telegram). Dead push subscriptions (404/410 responses) are removed from the list. Admin only. / Envia uma mensagem de teste para o canal de notificações especificado (ntfy, mqtt, push, telegram). Inscrições de push mortas (respostas 404/410) são removidas da lista. Só administrador.",
            "parameters": [{"name": "channel", "in": "path", "required": True, "schema": {"type": "string", "enum": ["ntfy", "mqtt", "push", "telegram"]}}],
            "responses": {"200": {"description": "Test sent / Teste enviado"}},
        }
    },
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
    for caminho, item in ROTAS_SO_RUST.items():
        destino = esquema.setdefault("paths", {}).setdefault(caminho, {})
        for metodo, operacao in item.items():
            destino.setdefault(metodo, json.loads(json.dumps(operacao)))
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
