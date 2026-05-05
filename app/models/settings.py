from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(slots=True)
class WorkspacePoint:
    x: float
    y: float

    @classmethod
    def from_dict(cls, payload: dict) -> "WorkspacePoint":
        return cls(
            x=float(payload.get("x", 0.0)),
            y=float(payload.get("y", 0.0)),
        )


@dataclass(slots=True)
class TriggerZone:
    zone_id: int
    x: float
    y: float
    radius: float = 90.0
    label: str = ""

    @classmethod
    def from_dict(cls, payload: dict) -> "TriggerZone":
        return cls(
            zone_id=int(payload.get("zone_id", 1)),
            x=float(payload.get("x", 0.0)),
            y=float(payload.get("y", 0.0)),
            radius=float(payload.get("radius", 90.0)),
            label=str(payload.get("label", "")),
        )


@dataclass(slots=True)
class WorkspaceQuad:
    top_left: WorkspacePoint = field(default_factory=lambda: WorkspacePoint(-900.0, 1800.0))
    top_right: WorkspacePoint = field(default_factory=lambda: WorkspacePoint(900.0, 1800.0))
    bottom_right: WorkspacePoint = field(default_factory=lambda: WorkspacePoint(900.0, 0.0))
    bottom_left: WorkspacePoint = field(default_factory=lambda: WorkspacePoint(-900.0, 0.0))

    @classmethod
    def from_dict(cls, payload: dict) -> "WorkspaceQuad":
        return cls(
            top_left=WorkspacePoint.from_dict(payload.get("top_left", {})),
            top_right=WorkspacePoint.from_dict(payload.get("top_right", {})),
            bottom_right=WorkspacePoint.from_dict(payload.get("bottom_right", {})),
            bottom_left=WorkspacePoint.from_dict(payload.get("bottom_left", {})),
        )

    def points(self) -> list[WorkspacePoint]:
        return [self.top_left, self.top_right, self.bottom_right, self.bottom_left]


@dataclass(slots=True)
class AppSettings:
    lidar_port: str = ""
    lidar_rotation_deg: int = 0
    lidar_flip_x: bool = False
    lidar_flip_y: bool = False
    lidar_scale: float = 1.0
    lidar_offset_x: float = 0.0
    lidar_offset_y: float = 0.0
    osc_host: str = "127.0.0.1"
    osc_port: int = 8000
    osc_prefix: str = "/dispara"
    freeze_ms: int = 1500
    workspace_quad: WorkspaceQuad = field(default_factory=WorkspaceQuad)
    trigger_zones: list[TriggerZone] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> "AppSettings":
        quad_payload = payload.get("workspace_quad", {}) if isinstance(payload, dict) else {}
        if not quad_payload and isinstance(payload, dict) and isinstance(payload.get("bounds"), dict):
            bounds = payload.get("bounds", {})
            quad_payload = {
                "top_left": {"x": float(bounds.get("min_x", -900.0)), "y": float(bounds.get("max_y", 1800.0))},
                "top_right": {"x": float(bounds.get("max_x", 900.0)), "y": float(bounds.get("max_y", 1800.0))},
                "bottom_right": {"x": float(bounds.get("max_x", 900.0)), "y": float(bounds.get("min_y", 0.0))},
                "bottom_left": {"x": float(bounds.get("min_x", -900.0)), "y": float(bounds.get("min_y", 0.0))},
            }
        zones_payload = payload.get("trigger_zones", []) if isinstance(payload, dict) else []
        osc_prefix = str(payload.get("osc_prefix", "/dispara")).strip() if isinstance(payload, dict) else "/dispara"
        if not osc_prefix.startswith("/"):
            osc_prefix = f"/{osc_prefix}"
        return cls(
            lidar_port=str(payload.get("lidar_port", "")),
            lidar_rotation_deg=int(payload.get("lidar_rotation_deg", 0)),
            lidar_flip_x=bool(payload.get("lidar_flip_x", False)),
            lidar_flip_y=bool(payload.get("lidar_flip_y", False)),
            lidar_scale=float(payload.get("lidar_scale", 1.0)),
            lidar_offset_x=float(payload.get("lidar_offset_x", 0.0)),
            lidar_offset_y=float(payload.get("lidar_offset_y", 0.0)),
            osc_host=str(payload.get("osc_host", "127.0.0.1")),
            osc_port=int(payload.get("osc_port", 8000)),
            osc_prefix=osc_prefix.rstrip("/") or "/dispara",
            freeze_ms=int(payload.get("freeze_ms", 1500)),
            workspace_quad=WorkspaceQuad.from_dict(quad_payload),
            trigger_zones=[
                TriggerZone.from_dict(item)
                for item in zones_payload
                if isinstance(item, dict)
            ],
        )
