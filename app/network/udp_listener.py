from __future__ import annotations

import socket
import threading
from typing import Callable


class UdpListener:
    def __init__(
        self,
        host: str,
        port: int,
        on_message: Callable[[str, tuple[str, int]], None],
        on_error: Callable[[str], None],
    ) -> None:
        self.host = host
        self.port = port
        self.on_message = on_message
        self.on_error = on_error
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False

    def start(self) -> None:
        self.stop()
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
            self._socket = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=0.2)
        self._thread = None

    def reconfigure(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self.start()

    def _run(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((self.host, self.port))
            sock.settimeout(0.25)
            self._socket = sock
        except OSError as exc:
            self.on_error(f"UDP bind error on {self.host}:{self.port}: {exc}")
            self._running = False
            sock.close()
            return

        while self._running:
            try:
                payload, address = sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            text = payload.decode("utf-8", errors="ignore").strip()
            if text:
                self.on_message(text, address)

        try:
            sock.close()
        except OSError:
            pass
