"""Login integrado: a senha do administrador do VerticeLab também em apps com login próprio.

Só os apps listados em LOGIN_VARS recebem a senha, e só a senha: o usuário fica como o app define.
Com `login_mode` "panel", a senha vai ao Komodo como variável secreta (igual às senhas da Loja),
nunca ao compose nem ao Git. Apps fora da lista usam o login próprio, e a tela deve dizer isso.
"""

from __future__ import annotations
import app_options

# app_id -> variáveis do app que recebem a senha do VerticeLab.
LOGIN_VARS: dict[str, tuple[str, ...]] = {
    "grafana": ("GF_SECURITY_ADMIN_PASSWORD",),
    "code-server": ("PASSWORD",),
    "pgadmin": ("PGADMIN_DEFAULT_PASSWORD",),
}


# Apps que não leem a senha de uma variável: a conta é criada pela API de cadastro, logo depois de subir.
# app_id -> porta interna do app (a rede do Docker chama o container pelo nome do app).
REGISTER_APPS: dict[str, int] = {"vikunja": 3456}
REGISTER_PATH = "/api/v1/register"


def supports(app_id: str) -> bool:
    return app_id in LOGIN_VARS or app_id in REGISTER_APPS


# Apps que exigem e-mail além da senha: o e-mail sai do usuário do VerticeLab.
EMAIL_VARS: dict[str, str] = {"pgadmin": "PGADMIN_DEFAULT_EMAIL"}
EMAIL_DOMAIN = "verticelab.local"


def login_email(username: str) -> str:
    """E-mail de login derivado do usuário do VerticeLab. Usuário que já é e-mail vale como está."""
    name = username.strip()
    return name if "@" in name else f"{name}@{EMAIL_DOMAIN}"


def secret_env(app_id: str, password: str, username: str = "") -> list[app_options.EnvVar]:
    """Variáveis com a senha do VerticeLab para o app (secretas), e o e-mail quando o app pede um.

    Recusa app sem suporte, senha vazia ou usuário vazio quando o app precisa de e-mail.
    """
    if not supports(app_id):
        raise ValueError("Este app não tem login que aceite a senha do VerticeLab.")
    if not password:
        raise ValueError("Digite a senha do VerticeLab para usar o login integrado.")
    if app_id in REGISTER_APPS:
        return []  # a conta é criada depois, por create_account
    env = [app_options.EnvVar(name=name, value=password, secret=True) for name in LOGIN_VARS[app_id]]
    if app_id in EMAIL_VARS:
        if not username.strip():
            raise ValueError("Não foi possível montar o e-mail de login do app.")
        env.append(app_options.EnvVar(name=EMAIL_VARS[app_id], value=login_email(username), secret=False))
    return env


def register_url(app_id: str) -> str:
    return f"http://{app_id}:{REGISTER_APPS[app_id]}{REGISTER_PATH}"


def create_account(app_id: str, username: str, password: str, *, attempts: int = 30, wait_s: float = 10.0) -> str:
    """Cria no app a conta do administrador com o mesmo usuário e senha do VerticeLab.

    Tenta de novo enquanto o container sobe. Devolve "" se deu certo, ou o motivo. A senha não é registrada.
    """
    import time

    import httpx

    body = {"username": username.strip(), "email": login_email(username), "password": password}
    last = "o app não respondeu"
    for _ in range(attempts):
        try:
            res = httpx.post(register_url(app_id), json=body, timeout=10.0)
            if res.status_code in (200, 201):
                return ""
            if res.status_code == 400 and "exist" in res.text.lower():
                return ""  # já existe: a conta de antes continua valendo
            last = f"resposta {res.status_code}"
            if res.status_code not in (502, 503, 504):
                return last
        except httpx.HTTPError as exc:
            last = str(exc.__class__.__name__)
        time.sleep(wait_s)
    return f"não criou a conta: {last}"


def mode_of(app_id: str, env_names) -> str:
    """Modo de login de um app já publicado, pelas variáveis que ele tem: "panel" se a senha do VerticeLab está nelas.

    Apps que criam a conta pela API (Vikunja) não deixam variável no compose: aparecem como "own".
    """
    names = set(env_names)
    return "panel" if any(v in names for v in LOGIN_VARS.get(app_id, ())) else "own"
