from __future__ import annotations

from pythonosc.udp_client import SimpleUDPClient


class OscSender:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self._client = SimpleUDPClient(host, port)

    def reconfigure(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self._client = SimpleUDPClient(host, port)

    def send_route(self, address: str) -> None:
        # Send a simple trigger with a dummy payload so the OSC packet is valid.
        self._client.send_message(address, 1)
