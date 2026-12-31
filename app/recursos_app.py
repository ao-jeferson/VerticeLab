"""Papel de cada container de um app e a lista de recursos (sem dependências, para teste direto)."""

ROLE_ORDER = ("app", "banco", "auxiliar", "proxy")
DB_HINTS = ("postgres", "mysql", "mariadb", "redis", "valkey", "mongo", "mssql", "cockroach", "clickhouse", "influxdb")
PROXY_HINTS = ("traefik", "caddy", "nginx-proxy", "haproxy")


def container_role(name: str, app_name: str, service: str, image: str) -> str:
    """Papel de um container dentro do app: o principal, um banco, um proxy ou um auxiliar."""
    if name == app_name or (service and service == app_name):
        return "app"
    ref = f"{service} {image.rsplit('/', 1)[-1]}".lower()
    if any(hint in ref for hint in DB_HINTS):
        return "banco"
    if any(hint in ref for hint in PROXY_HINTS):
        return "proxy"
    return "auxiliar"


def resources(containers: list, name: str) -> list[dict]:
    """Containers do app (o projeto do Compose, mais o de mesmo nome), com papel, na ordem da tela."""
    members = [c for c in containers if c.get("project") == name]
    running = next((c for c in containers if c.get("name") == name), None)
    if running and running not in members:
        members.append(running)
    items = [
        {"name": c["name"], "image": c["image"], "status": c["status"],
         "role": container_role(c["name"], name, c.get("service", ""), c["image"])}
        for c in members
    ]
    return sorted(items, key=lambda c: (ROLE_ORDER.index(c["role"]), c["name"]))


def volumes_do_app(entrada_catalogo: dict | None) -> list | None:
    """Volumes do app pelo catálogo: só para app curado (origin "curado"); None quando não há o campo (como _app_details(...).get("volumes"))."""
    if not entrada_catalogo or entrada_catalogo.get("origin") != "curado":
        return None
    return entrada_catalogo.get("volumes")


def service_images(compose: str) -> dict[str, str]:
    """Imagem de cada serviço do compose (como _app_service_images, sem ler o arquivo)."""
    import yaml

    data = yaml.safe_load(compose) or {}
    services = data.get("services") or {}
    return {svc: str(cfg.get("image", "")) for svc, cfg in services.items() if isinstance(cfg, dict)}


def data_warning(app_id: str, folders: list[str], compose: str | None) -> dict | None:
    """Aviso de dados só dentro do container (como _data_warning do main, com o compose já lido). None sem compose ou sem risco."""
    import app_data

    if compose is None:
        return None
    current = app_data.service_mounts(compose, app_id)
    missing = app_data.unsaved(folders, current)
    if not missing:
        return None
    return {"folders": missing, "commands": app_data.copy_commands(app_id, missing, current)}
