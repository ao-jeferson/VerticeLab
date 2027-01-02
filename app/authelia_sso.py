"""Login único (SSO) com Authelia: plano e aplicação da configuração gerada.

Paridade mínima na frente Python (a que atende hoje) da rota que já existe no
Rust (`backend-rs/src/authelia.rs` + `/api/authelia/plan|apply`): sem isto a
tela de Configurações daria 404 em quem não subiu o profile `rust`. A rota
fica em `pendentes` em rotas_liberadas.json até a paridade ser provada e o
Rust passar a atender na frente.

Regras:
- Sem domínio real, nada é gravado e o painel segue com a senha local.
- O plano mostra diff com segredos e hashes mascarados; segredo nunca vai
  para tela, log ou resposta.
- Aplicar só grava `configuration.yml` e `users_database.yml` dentro do
  diretório do Authelia e os segredos que faltam no `infra/.env`, com
  validação contra path traversal e symlink.
- Aplicar não liga o SSO do painel: `VERTICELAB_SSO=1` continua sendo um
  passo separado e explícito da pessoa (ver docs/sso-authelia.md).
"""

from __future__ import annotations

import base64
import os
import re
import secrets
from pathlib import Path, PurePosixPath

# Mesmo caminho que o publish monta em /etc/authelia para o app authelia do
# catálogo (volumes ["/etc/authelia"] -> /srv/stacks/authelia/authelia).
DEFAULT_AUTHELIA_DIR = "/srv/stacks/authelia/authelia"
DOMAIN_PLACEHOLDER = "seudominio.com"
SECRET_KEYS = ("AUTHELIA_SESSION_SECRET", "AUTHELIA_JWT_SECRET", "AUTHELIA_STORAGE_KEY")
MASK = "<segredo>"
_HASH_RE = re.compile(r"\$scrypt\$[^\s'\"]+")


def authelia_dir() -> str:
    return os.getenv("VL_AUTHELIA_DIR", DEFAULT_AUTHELIA_DIR)


def apply_enabled() -> bool:
    return os.getenv("VL_AUTHELIA_APPLY", "") == "1"


def validate_authelia_dir(raw: str) -> Path:
    """Diretório do Authelia aceito para gravar: absoluto, sem `..`, sem ser a raiz.

    Levanta ValueError com mensagem para a tela. O nome dos arquivos gravados
    é fixo (configuration.yml / users_database.yml), então quem controla o
    diretório não escolhe outro arquivo."""
    path = PurePosixPath((raw or "").strip())
    if not path.is_absolute() or ".." in path.parts or len(path.parts) < 3:
        raise ValueError("Diretório do Authelia inválido: use um caminho absoluto, sem '..'. Nada foi alterado.")
    return Path(str(path))


def _q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def configuration_yaml(domain: str, session: str, jwt: str, storage_key: str) -> str:
    auth_url = f"https://auth.{domain}"
    return (
        "# Gerado pelo VerticeLab. Não edite: a próxima aplicação sobrescreve.\n"
        "server:\n  address: 'tcp://:9091/'\n"
        "log:\n  level: 'info'\n"
        "identity_validation:\n  reset_password:\n"
        f"    jwt_secret: {_q(jwt)}\n"
        "session:\n"
        f"  secret: {_q(session)}\n"
        "  cookies:\n    - name: 'authelia_session'\n"
        f"      domain: {_q(domain)}\n"
        f"      authelia_url: {_q(auth_url)}\n"
        "storage:\n"
        f"  encryption_key: {_q(storage_key)}\n"
        "  local:\n    path: '/etc/authelia/db.sqlite3'\n"
        "notifier:\n  filesystem:\n    filename: '/etc/authelia/notification.txt'\n"
        "authentication_backend:\n  file:\n    path: '/etc/authelia/users_database.yml'\n"
        "access_control:\n  default_policy: 'deny'\n  rules:\n"
        f"    - domain: {_q('*.' + domain)}\n"
        "      policy: 'one_factor'\n"
        f"    - domain: {_q(domain)}\n"
        "      policy: 'one_factor'\n"
    )


def users_yaml(users: list[tuple[str, str, bool]]) -> str:
    out = "# Gerado pelo VerticeLab. Não edite: a próxima aplicação sobrescreve.\nusers:\n"
    for name, hash_, is_admin in users:
        groups = "[admins]" if is_admin else "[]"
        out += (
            f"  {_q(name)}:\n    disabled: false\n    displayname: {_q(name)}\n"
            f"    password: {_q(hash_)}\n    groups: {groups}\n"
        )
    return out


def parse_env(text: str) -> dict:
    env = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"')
    return env


def merge_env(text: str, updates: list[tuple[str, str]]) -> str:
    seen = set()
    out = []
    for line in text.splitlines():
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        match = next((item for item in updates if item[0] == key), None)
        if match:
            seen.add(match[0])
            out.append(f"{match[0]}={match[1]}")
        else:
            out.append(line)
    out += [f"{key}={value}" for key, value in updates if key not in seen]
    return "\n".join(out) + "\n"


def mask(text: str, secrets_: list[str]) -> str:
    for secret in secrets_:
        if secret:
            text = text.replace(secret, MASK)
    return _HASH_RE.sub(MASK, text)


def line_diff(old: str, new: str) -> str:
    old_lines, new_lines = old.splitlines(), new.splitlines()
    old_set, new_set = set(old_lines), set(new_lines)
    return "".join(
        [f"- {line}\n" for line in old_lines if line not in new_set]
        + [f"+ {line}\n" for line in new_lines if line not in old_set]
    )


def _random_secret() -> str:
    return base64.b64encode(secrets.token_bytes(48)).decode("ascii").rstrip("=")


class Plan:
    def __init__(self, domain, files, env_updates, real_configuration, real_users, sso_on):
        self.domain = domain
        self.files = files  # [(caminho, atual mascarado, novo mascarado)]
        self.env_updates = env_updates
        self.real_configuration = real_configuration
        self.real_users = real_users
        self.sso_on = sso_on


def build_plan(directory: str, env_text: str, old_configuration: str, old_users: str,
               users: list[tuple[str, str, bool]]) -> Plan | None:
    """Monta o plano sem gravar nada. None sem domínio real: nada muda."""
    env = parse_env(env_text)
    domain = (env.get("DOMAIN") or "").strip()
    if not domain or domain == DOMAIN_PLACEHOLDER:
        return None
    env_updates: list[tuple[str, str]] = []

    def secret_of(key: str) -> str:
        current = env.get(key) or ""
        if current:
            return current
        value = _random_secret()
        env_updates.append((key, value))
        return value

    session = secret_of("AUTHELIA_SESSION_SECRET")
    jwt = secret_of("AUTHELIA_JWT_SECRET")
    storage_key = secret_of("AUTHELIA_STORAGE_KEY")
    # Segredo que o Traefik põe no pedido ao painel (vl-proxy): nasce aqui se
    # faltar, para o passo de ligar o SSO não travar depois. Só no infra/.env.
    secret_of("VERTICELAB_PROXY_SECRET")
    real_configuration = configuration_yaml(domain, session, jwt, storage_key)
    real_users = users_yaml(users)
    known = [session, jwt, storage_key]
    files = [
        (f"{directory}/configuration.yml", mask(old_configuration, known), mask(real_configuration, known)),
        (f"{directory}/users_database.yml", mask(old_users, known), mask(real_users, known)),
    ]
    return Plan(domain, files, env_updates, real_configuration, real_users,
                sso_on=env.get("VERTICELAB_SSO") == "1")


def _write_private(path: Path, text: str) -> None:
    """Grava 600 de forma atômica, recusando symlink (não segue para fora do diretório)."""
    if path.is_symlink():
        raise ValueError(f"{path.name} é um link simbólico: recusado por segurança. Nada foi alterado.")
    tmp = path.with_name(path.name + ".tmp")
    if tmp.is_symlink():
        tmp.unlink()
    tmp.write_text(text, encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def apply_plan(directory: str, infra_dir: str, plan: Plan) -> None:
    """Grava só os dois arquivos do Authelia e os segredos que faltam no infra/.env."""
    target = validate_authelia_dir(directory)
    infra = validate_authelia_dir(infra_dir) if infra_dir else None
    if infra is None:
        raise ValueError("VERTICELAB_HOST_INFRA ausente: não há infra/.env para gravar. Nada foi alterado.")
    target.mkdir(parents=True, exist_ok=True)
    # Symlink de diretório configurado pela pessoa (ex.: /srv em outro disco) é
    # legítimo; o que se recusa é arquivo symlink, em _write_private, e '..' acima.
    _write_private(target / "configuration.yml", plan.real_configuration)
    _write_private(target / "users_database.yml", plan.real_users)
    env_path = infra / ".env"
    env_text = env_path.read_text(encoding="utf-8") if env_path.is_file() and not env_path.is_symlink() else ""
    if env_path.is_symlink():
        raise ValueError("infra/.env é um link simbólico: recusado por segurança.")
    _write_private(env_path, merge_env(env_text, plan.env_updates))
