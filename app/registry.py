"""Consulta registros de imagens (Docker Hub, ghcr.io e outros) para saber se há versão nova.

Só leitura e sem login: imagem privada aparece como não verificada.
"""

from __future__ import annotations
import hashlib
import re
from urllib.parse import urljoin

import httpx

from image_ref import parse

MANIFESTS = ", ".join((
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
))
VERSION_LABEL = "org.opencontainers.image.version"
MAX_PAGES = 30
# Trocar a versão principal de um banco exige converter os dados. Só atualizar a imagem deixa o app parado.
DATABASES = {"postgres", "postgresql", "pgvector", "pgvecto-rs", "postgis", "timescaledb", "timescaledb-ha", "mariadb", "mysql",
             "mongo", "mongodb", "elasticsearch", "opensearch", "influxdb", "clickhouse-server", "couchdb", "cassandra", "neo4j"}
NUMBER = re.compile(r"\d+")


class RegistryError(RuntimeError):
    pass


def is_database(ref: str) -> bool:
    return parse(ref)["path"].rsplit("/", 1)[-1] in DATABASES


# ---------- comparação de tags ----------

def _numbers(tag: str) -> tuple[int, ...]:
    return tuple(int(n) for n in NUMBER.findall(tag))


def is_exact(tag: str) -> bool:
    """1.2.3 não muda de conteúdo. latest, 16 ou 16.4 apontam para imagens novas com o tempo."""
    return len(_numbers(tag.split("-")[0])) >= 3


def newer_tags(tag: str, tags: list[str]) -> tuple[str, str]:
    """(mais nova da mesma versão principal, mais nova da próxima versão principal), ou vazio.

    Uma versão principal por vez: apps como o Nextcloud não aceitam pular nenhuma.
    Só compara tags escritas do mesmo jeito: 1.2.3-alpine não vira 1.2.4 nem 1.3.0-rc1.
    """
    now = _numbers(tag)
    if not now:
        return "", ""
    shape = NUMBER.sub("#", tag)
    by_date = now[0] >= 2000  # 2024.12 e 2025.1 são a mesma linha de versões.
    names = {}
    for other in tags:
        numbers = _numbers(other)
        # Um salto enorme é outra numeração, como a data da montagem.
        if numbers > now and NUMBER.sub("#", other) == shape and numbers[0] - now[0] <= 10:
            names[numbers] = other
    minor = max((n for n in names if n[0] == now[0] or by_date), default=())
    following = min((n[0] for n in names if n[0] > now[0] and not by_date), default=None)
    major = max((n for n in names if n[0] == following), default=())
    return names.get(minor, ""), names.get(major, "")


# ---------- API do registro ----------

class Registry:
    """Uma consulta por vez. Guarda o token anônimo de cada imagem enquanto existir."""

    def __init__(self, timeout: float = 20):
        self._http = httpx.Client(timeout=timeout, follow_redirects=True)
        self._tokens: dict[tuple[str, str], str] = {}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._http.close()

    def _get(self, image: dict, path: str, method: str = "GET", accept: str = "application/json") -> httpx.Response:
        host = "registry-1.docker.io" if image["host"] == "docker.io" else image["host"]
        # Como o Docker: só o registro da própria máquina fala sem HTTPS.
        scheme = "http" if host.split(":")[0] in ("localhost", "127.0.0.1") else "https"
        url = urljoin(f"{scheme}://{host}/v2/{image['path']}/", path)
        key = (image["host"], image["path"])
        try:
            for attempt in (1, 2):
                headers = {"Accept": accept}
                if key in self._tokens:
                    headers["Authorization"] = f"Bearer {self._tokens[key]}"
                response = self._http.request(method, url, headers=headers)
                if response.status_code != 401 or attempt == 2:
                    break
                self._tokens[key] = self._token(response.headers.get("www-authenticate", ""), image["path"])
        except httpx.HTTPError as exc:
            raise RegistryError(f"não foi possível falar com {image['host']}") from exc
        if response.status_code in (401, 403):
            raise RegistryError(f"{image['host']} não mostra esta imagem: ela é privada ou não existe")
        if response.status_code == 404:
            raise RegistryError(f"{image['host']} não tem mais esta imagem")
        if response.status_code == 429:
            raise RegistryError(f"{image['host']} pediu para esperar, por excesso de consultas")
        if response.status_code >= 400:
            raise RegistryError(f"{image['host']} respondeu com o erro {response.status_code}")
        return response

    def _token(self, challenge: str, path: str) -> str:
        fields = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
        realm = fields.get("realm", "")
        if not challenge.lower().startswith("bearer") or not realm.startswith("https://"):
            raise RegistryError("o registro não mostra esta imagem: ela é privada ou não existe")
        response = self._http.get(realm, params={"service": fields.get("service", ""), "scope": f"repository:{path}:pull"})
        if response.status_code == 429:
            raise RegistryError("o registro pediu para esperar, por excesso de consultas")
        if response.status_code != 200:
            raise RegistryError("o registro não mostra esta imagem: ela é privada ou não existe")
        body = response.json()
        return body.get("token") or body.get("access_token") or ""

    def digest(self, ref: str) -> str:
        """Imagem para a qual a tag aponta agora. Com digest na referência, confere se ele ainda existe."""
        image = parse(ref)
        wanted = image["digest"] or image["tag"]
        response = self._get(image, f"manifests/{wanted}", "HEAD", MANIFESTS)
        found = response.headers.get("docker-content-digest", "")
        if not found:
            body = self._get(image, f"manifests/{wanted}", accept=MANIFESTS).content
            found = f"sha256:{hashlib.sha256(body).hexdigest()}"
        return found

    def tags(self, ref: str) -> list[str]:
        image = parse(ref)
        found: list[str] = []
        path = "tags/list?n=1000"
        for _ in range(MAX_PAGES):
            response = self._get(image, path)
            found += response.json().get("tags") or []
            following = response.links.get("next", {}).get("url")
            if not following:
                break
            path = following
        return found

    def info(self, ref: str, digest: str, arch: str) -> dict:
        """Versão escrita na imagem e tamanho do download, para a arquitetura do servidor."""
        image = parse(ref)
        manifest = self._get(image, f"manifests/{digest}", accept=MANIFESTS).json()
        if "manifests" in manifest:
            options = [m for m in manifest["manifests"] if (m.get("platform") or {}).get("os") == "linux"]
            chosen = next((m for m in options if m["platform"].get("architecture") == arch), None)
            if chosen is None:
                raise RegistryError(f"a versão nova não existe para a arquitetura deste servidor ({arch})")
            manifest = self._get(image, f"manifests/{chosen['digest']}", accept=MANIFESTS).json()
        try:
            config = self._get(image, f"blobs/{manifest['config']['digest']}", accept="*/*").json()
            labels = (config.get("config") or {}).get("Labels") or {}
        except RegistryError:
            labels = {}  # O nome da versão é só informação.
        return {"version": labels.get(VERSION_LABEL, ""), "size": sum(layer["size"] for layer in manifest.get("layers") or [])}
