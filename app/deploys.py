"""Apps com deploy em andamento.

Entre o commit no Git e o fim do deploy no Komodo, o container ainda é o antigo. Isso não é drift.
"""
from __future__ import annotations
import threading
import time
from collections import Counter
from contextlib import contextmanager
from typing import Callable


class DeployTracker:
    def __init__(self, is_done: Callable[[str], bool], limit: float = 600, clock: Callable[[], float] = time.monotonic):
        self._is_done = is_done
        self._limit = limit
        self._clock = clock
        self._lock = threading.Lock()
        self._preparing: Counter[str] = Counter()
        self._requested: dict[str, tuple[str, float]] = {}

    @contextmanager
    def preparing(self, name: str):
        """Do commit até o pedido de deploy, com sucesso ou erro."""
        with self._lock:
            self._preparing[name] += 1
        try:
            yield
        finally:
            with self._lock:
                self._preparing[name] -= 1

    def requested(self, name: str, update_id: str) -> None:
        """O Komodo aceitou o deploy, que segue em segundo plano."""
        with self._lock:
            self._requested[name] = (update_id, self._clock())

    def is_running(self, name: str) -> bool:
        with self._lock:
            if self._preparing[name] > 0:
                return True
            entry = self._requested.get(name)
        if entry is None:
            return False
        update_id, since = entry
        if self._clock() - since <= self._limit and not self._is_done(update_id):
            return True
        with self._lock:
            if self._requested.get(name) == entry:
                del self._requested[name]
        return False
