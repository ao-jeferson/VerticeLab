"""Gera a fixture de running_images com o código Python, com o cliente Docker falso (sem daemon)."""
import json, sys
import os, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))
import docker
import app_backup

CASOS = [
    # (ref do compose, RepoDigests, Id, tem descritor)
    ("nginx:1.27", ["nginx@sha256:aaa111", "outro/nginx@sha256:bbb222"], "sha256:img1", False),
    ("nginx:1.27", [], "sha256:img2", True),
    ("nginx:latest", ["nginx@sha256:ccc333"], "sha256:img3", False),
    ("app:v2", [], "sha256:img4", False),
]

class Api:
    def __init__(self, caso):
        self.caso = caso
    def inspect_container(self, _id):
        ref, _, img, tem = self.caso
        attrs = {"Config": {"Image": ref}, "Image": img}
        if tem:
            attrs["ImageManifestDescriptor"] = {"digest": "sha256:x"}
        return attrs
    def inspect_image(self, img):
        ref, digests, _, _ = self.caso
        return {"RepoDigests": digests}

class Cliente:
    def __init__(self, caso):
        self.api = Api(caso)

saidas = []
for caso in CASOS:
    original = docker.from_env
    docker.from_env = lambda caso=caso: Cliente(caso)
    try:
        containers = [{"Id": "c1", "Names": ["/web"], "Labels": {"com.docker.compose.project": "blog", "com.docker.compose.service": "web"}, "Mounts": [], "State": "running"}]
        out = app_backup.running_images("blog", containers)
        saidas.append({"ref": caso[0], "repo_digests": caso[1], "id": caso[2], "tem_descritor": caso[3], "esperado": out["web"]})
    finally:
        docker.from_env = original
print(json.dumps(saidas, indent=2))
