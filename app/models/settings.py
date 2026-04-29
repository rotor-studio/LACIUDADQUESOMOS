from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(slots=True)
class AppSettings:
    udp_host: str = "0.0.0.0"
    udp_port: int = 5005
    osc_host: str = "127.0.0.1"
    osc_port: int = 8000
    osc_prefix: str = "/ruta"
    random_min: int = 1
    random_max: int = 5
    simulation_interval_ms: int = 500

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> "AppSettings":
        allowed = {field.name for field in cls.__dataclass_fields__.values()}
        filtered = {key: value for key, value in payload.items() if key in allowed}
        return cls(**filtered)
