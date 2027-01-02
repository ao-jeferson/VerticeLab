"""Terminal de um container pelo navegador. Quem pode abrir é decidido em main.py.

Do navegador chegam mensagens JSON: {"type": "input", "data": "ls\\r"} e
{"type": "resize", "cols": 80, "rows": 24}. De volta vai o texto do terminal.
"""

from __future__ import annotations
import asyncio
import codecs
import json
import os
import socket
import threading
import time
from pathlib import Path
from typing import Callable

import docker
from fastapi import WebSocket, WebSocketDisconnect

IDLE_LIMIT = 15 * 60
CHECK_EVERY = 5
# bash quando a imagem tem; senão, o sh dela.
SHELL = ["/bin/sh", "-c", "command -v bash >/dev/null 2>&1 && exec bash; exec sh"]


def parse_message(raw: str) -> tuple[str, object]:
    """Valida o que o navegador mandou. Levanta ValueError no que não for entrada nem tamanho."""
    msg = json.loads(raw)
    if not isinstance(msg, dict):
        raise ValueError("mensagem inválida")
    if msg.get("type") == "input" and isinstance(msg.get("data"), str):
        return "input", msg["data"]
    if msg.get("type") == "resize":
        cols, rows = int(msg.get("cols", 0)), int(msg.get("rows", 0))
        if 2 <= cols <= 500 and 1 <= rows <= 300:
            return "resize", (cols, rows)
    raise ValueError("mensagem inválida")


def container_pid(status: str) -> int:
    """PID do processo visto de dentro do container: o último número de NSpid em /proc/<pid>/status."""
    line = next(row for row in status.splitlines() if row.startswith("NSpid:"))
    return int(line.split()[-1])


class Shell:
    """Um shell aberto por `docker exec`. Fechar a conexão não encerra o processo: close() faz isso."""

    def __init__(self, client, container):
        self.api, self.container = client.api, container
        self.exec_id = self.api.exec_create(container.id, SHELL, stdin=True, tty=True, environment={"TERM": "xterm-256color"})["Id"]
        raw = self.api.exec_start(self.exec_id, socket=True, tty=True)
        self.sock = getattr(raw, "_sock", raw)
        self.sock.settimeout(None)

    def resize(self, cols: int, rows: int) -> None:
        try:
            self.api.exec_resize(self.exec_id, height=rows, width=cols)
        except docker.errors.APIError:
            pass  # O shell terminou entre um evento e outro.

    def close(self) -> None:
        try:
            info = self.api.exec_inspect(self.exec_id)
            if info.get("Running") and info.get("Pid"):
                status = Path(os.getenv("HOST_PROC", "/proc"), str(info["Pid"]), "status").read_text()
                self.container.exec_run(["/bin/sh", "-c", f"kill -HUP {container_pid(status)}"])
        except (docker.errors.DockerException, OSError, StopIteration, ValueError) as exc:
            print(f"[terminal] o shell pode ter continuado aberto: {type(exc).__name__}", flush=True)
        finally:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)  # Solta a thread de leitura.
            except OSError:
                pass
            self.sock.close()


async def serve(websocket: WebSocket, shell: Shell, still_allowed: Callable[[], bool]) -> str:
    """Liga o navegador ao shell até um dos lados sair. Devolve o motivo do fim."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=64)
    last_input = time.monotonic()
    stopped = threading.Event()

    def reader() -> None:
        # Espera a fila esvaziar: sem isso, um `cat` de arquivo grande encheria a memória do painel.
        try:
            while not stopped.is_set():
                data = shell.sock.recv(4096)
                asyncio.run_coroutine_threadsafe(queue.put(data), loop).result()
                if not data:
                    return
        except Exception:
            if not stopped.is_set():
                asyncio.run_coroutine_threadsafe(queue.put(b""), loop)

    async def send_output() -> str:
        # Um caractere acentuado pode vir dividido entre duas leituras.
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while data := await queue.get():
            await websocket.send_text(decoder.decode(data))
        return "o shell terminou"

    async def read_input() -> str:
        nonlocal last_input
        try:
            while True:
                kind, value = parse_message(await websocket.receive_text())
                if kind == "input":
                    last_input = time.monotonic()
                    await asyncio.to_thread(shell.sock.sendall, value.encode("utf-8"))
                else:
                    await asyncio.to_thread(shell.resize, *value)
        except (WebSocketDisconnect, OSError):
            return "fechado"
        except ValueError:
            return "mensagem inválida"

    async def watch() -> str:
        while True:
            await asyncio.sleep(CHECK_EVERY)
            if not await asyncio.to_thread(still_allowed):
                return "a sessão do painel terminou"
            if time.monotonic() - last_input > IDLE_LIMIT:
                return f"{IDLE_LIMIT // 60} minutos sem uso"

    threading.Thread(target=reader, daemon=True).start()
    tasks = [asyncio.create_task(job()) for job in (send_output, read_input, watch)]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        ended = done.pop()
        return "fechado" if ended.exception() else ended.result()
    finally:
        stopped.set()
        for task in tasks:
            task.cancel()
        while not queue.empty():
            queue.get_nowait()
        await asyncio.to_thread(shell.close)
