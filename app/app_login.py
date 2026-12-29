"""Login integrado: a senha do administrador do VerticeLab também em apps com login próprio.

Só os apps listados em LOGIN_VARS recebem a senha, e só a senha: o usuário fica como o app define.
Com `login_mode` "panel", a senha vai ao Komodo como variável secreta (igual às senhas da Loja),
nunca ao compose nem ao Git. Apps fora da lista usam o login próprio, e a tela deve dizer isso.
"""

import app_options

# app_id -> variáveis do app que recebem a senha do VerticeLab.
LOGIN_VARS: dict[str, tuple[str, ...]] = {
    "grafana": ("GF_SECURITY_ADMIN_PASSWORD",),
    "code-server": ("PASSWORD",),
    "pgadmin": ("PGADMIN_DEFAULT_PASSWORD",),
}


def supports(app_id: str) -> bool:
    return app_id in LOGIN_VARS


def secret_env(app_id: str, password: str) -> list[app_options.EnvVar]:
    """Variáveis secretas com a senha do VerticeLab para o app. Recusa app sem suporte ou senha vazia."""
    if not supports(app_id):
        raise ValueError("Este app não tem login que aceite a senha do VerticeLab.")
    if not password:
        raise ValueError("Digite a senha do VerticeLab para usar o login integrado.")
    return [app_options.EnvVar(name=name, value=password, secret=True) for name in LOGIN_VARS[app_id]]
