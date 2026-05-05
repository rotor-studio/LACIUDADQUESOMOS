from __future__ import annotations

import math
import threading
from typing import Callable

from serial.tools import list_ports

from rplidar import RPLidar


class LidarReader:
    def __init__(
        self,
        on_points: Callable[[list[tuple[float, float]]], None],
        on_status: Callable[[str], None],
    ) -> None:
        self.on_points = on_points
        self.on_status = on_status
        self._thread: threading.Thread | None = None
        self._running = False
        self._port = ""
        self._lidar: RPLidar | None = None

    @staticmethod
    def available_ports() -> list[str]:
        return [port.device for port in list_ports.comports()]

    def start(self, port: str) -> None:
        self.stop()
        self._port = port
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        lidar = self._lidar
        self._lidar = None
        if lidar is not None:
            try:
                lidar.stop()
            except Exception:
                pass
            try:
                lidar.stop_motor()
            except Exception:
                pass
            try:
                lidar.disconnect()
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            if threading.current_thread() is not self._thread:
                self._thread.join(timeout=1.0)
        self._thread = None

    def _run(self) -> None:
        try:
            lidar = RPLidar(self._port)
            self._lidar = lidar
            info = lidar.get_info()
            self.on_status(f"LIDAR conectado {self._port} {info.get('model', '')}")
            try:
                lidar.start_motor()
            except Exception:
                pass
            for scan in lidar.iter_scans(max_buf_meas=1500):
                if not self._running:
                    break
                points: list[tuple[float, float]] = []
                for _quality, angle, distance in scan:
                    if distance <= 0:
                        continue
                    radians = math.radians(angle)
                    x = distance * math.cos(radians)
                    y = distance * math.sin(radians)
                    points.append((x, y))
                if points:
                    self.on_points(points)
        except Exception as exc:
            self.on_status(f"LIDAR error {self._port}: {exc}")
        finally:
            self._running = False
            lidar = self._lidar
            self._lidar = None
            if lidar is not None:
                try:
                    lidar.stop()
                except Exception:
                    pass
                try:
                    lidar.stop_motor()
                except Exception:
                    pass
                try:
                    lidar.disconnect()
                except Exception:
                    pass
