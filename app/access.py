"""Quem pode chamar cada rota da API.

Regra: administrador pode tudo; usuário comum, só o que está em USER_ROUTES. Uma rota nova nasce
fechada para ele. Para abrir, acrescente aqui e confira que a resposta não traz segredo.
As rotas sem login ficam em PUBLIC_PATHS.
"""
import re

PUBLIC_PATHS = {
    "/api/health", "/api/auth/login", "/api/auth/me", "/api/auth/logout",
    # Assistente de primeiro uso: sem login antes da conta do administrador ser criada.
    "/api/setup/status", "/api/setup/account",
    "/api/setup/reset", "/api/setup/public-address",
    "/api/auth/recover/request", "/api/auth/recover/confirm",
    "/api/auth/login/totp",
}

USER_ROUTES = {
    "GET": (
        "/api/system", "/api/system/sensors", "/api/disks/smart",
        "/api/containers", "/api/routes", "/api/shortcuts", "/api/groups",
        "/api/apps", "/api/apps/{}/usage", "/api/apps/{}/gitops", "/api/apps/{}/versions",
        "/api/catalog", "/api/catalog/{}",
        "/api/backups", "/api/app-backups", "/api/app-updates", "/api/history", "/api/activity",
        "/api/alerts", "/api/alerts/history",
        "/api/wallpapers", "/api/wallpapers/{}",
        "/api/notifications/push/key",
        "/api/widgets", "/api/widgets/places", "/api/auth/totp", "/api/widgets/{}/weather", "/api/widgets/{}/feed", "/api/widgets/{}/minecraft", "/api/widgets/{}/trello", "/api/widgets/{}/github", "/api/widgets/{}/uptime-kuma", "/api/widgets/{}/calendar", "/api/widgets/{}/rates", "/api/widgets/{}/vikunja", "/api/home-layout",
    ),
    # Só o que é da própria conta: senha, idioma, papel de parede, widgets e layout do Início e o push deste navegador.
    "POST": ("/api/auth/password", "/api/auth/language", "/api/wallpapers", "/api/notifications/push/subscribe",
             "/api/widgets", "/api/auth/totp/setup", "/api/auth/totp/enable", "/api/auth/totp/disable"),
    "PUT": ("/api/widgets/order", "/api/widgets/{}/place", "/api/widgets/{}/note", "/api/widgets/{}/span", "/api/widgets/{}/tasks", "/api/home-layout"),
    "DELETE": ("/api/wallpapers/{}", "/api/widgets/{}"),
}

_ALLOWED = {
    method: re.compile("|".join(re.escape(p).replace(r"\{\}", "[^/]+") for p in paths))
    for method, paths in USER_ROUTES.items()
}


def user_allowed(method: str, path: str) -> bool:
    """path é o do scope da requisição, o mesmo que escolhe a rota."""
    rule = _ALLOWED.get(method)
    return bool(rule and rule.fullmatch(path))
