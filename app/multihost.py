"""Containers de outros servidores, vindos do Komodo. Só leitura, sem IP na resposta."""


from __future__ import annotations
def normalize(items: list[dict], server_names: dict[str, str]) -> list[dict]:
    """Transforma a resposta do Komodo (ListAllDockerContainers) numa lista simples.

    `server_names` mapeia id do servidor -> nome. Containers de servidores fora dessa lista
    (por exemplo, o deste host) são deixados de fora."""
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        server_id = str(item.get("server_id") or "")
        if server_id not in server_names:
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        out.append({
            "host": server_names[server_id],
            "server_id": server_id,
            "name": name,
            "image": str(item.get("image") or ""),
            "state": str(item.get("state") or ""),
            "status": str(item.get("status") or ""),
        })
    out.sort(key=lambda c: (c["host"].lower(), c["name"].lower()))
    return out
