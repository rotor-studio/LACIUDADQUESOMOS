from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from app.models.settings import TriggerZone, WorkspacePoint, WorkspaceQuad


class CalibrationCanvas(QWidget):
    point_clicked = Signal(float, float)
    point_hovered = Signal(float, float)
    quad_changed = Signal(object)
    zone_selected = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(900, 760)
        self._quad = WorkspaceQuad()
        self._zones: list[TriggerZone] = []
        self._pointer: tuple[float, float] | None = None
        self._selected_zone_id: int | None = None
        self._freeze_active = False
        self._lidar_points: list[tuple[float, float]] = []
        self._lidar_inside_points: list[tuple[float, float]] = []
        self._active_zone_ids: set[int] = set()
        self._blocked_zone_ids: set[int] = set()
        self._show_lidar_rays = False
        self._lidar_origin: tuple[float, float] = (0.0, 0.0)
        self._drag_corner_name: str | None = None
        self._corner_radius_px = 11.0
        self._view_bounds = (-900.0, 900.0, 0.0, 1800.0)

    def set_scene(self, quad: WorkspaceQuad, zones: list[TriggerZone]) -> None:
        self._quad = quad
        self._zones = zones
        self.update()

    def set_pointer(self, point: tuple[float, float] | None) -> None:
        self._pointer = point
        self.update()

    def set_selected_zone_id(self, zone_id: int | None) -> None:
        self._selected_zone_id = zone_id
        self.update()

    def set_freeze_active(self, active: bool) -> None:
        self._freeze_active = active
        self.update()

    def set_lidar_points(self, points: list[tuple[float, float]]) -> None:
        self._lidar_points = points
        self.update()

    def set_lidar_inside_points(self, points: list[tuple[float, float]]) -> None:
        self._lidar_inside_points = points
        self.update()

    def set_active_zone_ids(self, zone_ids: set[int]) -> None:
        self._active_zone_ids = set(zone_ids)
        self.update()

    def set_blocked_zone_ids(self, zone_ids: set[int]) -> None:
        self._blocked_zone_ids = set(zone_ids)
        self.update()

    def set_show_lidar_rays(self, visible: bool) -> None:
        self._show_lidar_rays = visible
        self.update()

    def set_lidar_origin(self, origin: tuple[float, float]) -> None:
        self._lidar_origin = origin
        self.update()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self.setFocus()
        world = self._view_to_world(event.position())
        if world is None:
            return
        corner_name = self._corner_at(world)
        if corner_name is not None:
            self._drag_corner_name = corner_name
            self.update()
            return
        zone_id = self._zone_at(world[0], world[1])
        if zone_id is not None:
            self.zone_selected.emit(zone_id)
            self.update()
            return
        self.point_clicked.emit(world[0], world[1])
        self.update()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        world = self._view_to_world(event.position())
        if world is None:
            return
        if self._drag_corner_name is not None:
            self._set_corner(self._drag_corner_name, WorkspacePoint(world[0], world[1]))
            self.quad_changed.emit(self._quad)
            self.update()
            return
        self.point_hovered.emit(world[0], world[1])

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        del event
        self._drag_corner_name = None
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # type: ignore[override]
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#f2f2f0"))

        content_rect = self.rect().adjusted(24, 24, -24, -24)
        painter.setPen(QPen(QColor("#d0d0cc"), 1.0))
        painter.setBrush(QColor("#fbfbf9"))
        painter.drawRect(content_rect)

        self._paint_grid(painter, content_rect)

        quad_points = [self._world_to_view(point.x, point.y) for point in self._ordered_quad_points()]
        quad_polygon = QPolygonF(quad_points)
        painter.setBrush(QColor(20, 20, 20, 10))
        painter.setPen(QPen(QColor("#101010"), 2.0))
        painter.drawPolygon(quad_polygon)

        outside_path = QPainterPath()
        outside_path.addRect(content_rect)
        quad_path = QPainterPath()
        quad_path.addPolygon(quad_polygon)
        outside_path = outside_path.subtracted(quad_path)
        painter.fillPath(outside_path, QColor(16, 16, 16, 28))

        painter.setPen(Qt.NoPen)
        if self._show_lidar_rays:
            origin = self._world_to_view(self._lidar_origin[0], self._lidar_origin[1])
            painter.setPen(QPen(QColor(120, 120, 120, 30), 1.0))
            for x, y in self._lidar_points:
                point = self._world_to_view(x, y)
                painter.drawLine(origin, point)
            painter.setPen(QPen(QColor(0, 170, 255, 80), 1.0))
            for x, y in self._lidar_inside_points:
                point = self._world_to_view(x, y)
                painter.drawLine(origin, point)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#101010"))
            painter.drawEllipse(origin, 4.0, 4.0)
            painter.setPen(Qt.NoPen)
        for x, y in self._lidar_points:
            point = self._world_to_view(x, y)
            painter.setBrush(QColor(140, 140, 140, 45))
            painter.drawEllipse(point, 1.8, 1.8)
        painter.setBrush(QColor(0, 170, 255, 220))
        for x, y in self._lidar_inside_points:
            point = self._world_to_view(x, y)
            painter.drawEllipse(point, 2.7, 2.7)

        for zone in self._zones:
            center = self._world_to_view(zone.x, zone.y)
            radius_px = self._world_radius_to_view(zone.radius)
            zone_rect = QRectF(center.x() - radius_px, center.y() - radius_px, radius_px * 2.0, radius_px * 2.0)
            is_active = zone.zone_id in self._active_zone_ids
            is_blocked = zone.zone_id in self._blocked_zone_ids
            if is_active:
                fill_color = QColor("#2ca36a")
                stroke = "#1c7c50"
                fill_alpha = 180
            elif is_blocked:
                fill_color = QColor("#ef8a17")
                stroke = "#c96d08"
                fill_alpha = 185
            else:
                fill_color = QColor("#de5030")
                stroke = "#de5030" if zone.zone_id == self._selected_zone_id else "#6b6b66"
                fill_alpha = 140 if zone.zone_id == self._selected_zone_id else 72
            painter.setBrush(QColor(fill_color.red(), fill_color.green(), fill_color.blue(), fill_alpha))
            painter.setPen(QPen(QColor(stroke), 2.0))
            painter.drawEllipse(zone_rect)
            if zone.zone_id == self._selected_zone_id:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor("#101010"), 1.0, Qt.DashLine))
                painter.drawEllipse(zone_rect.adjusted(-6, -6, 6, 6))
            painter.setPen(QColor("#111111"))
            painter.drawText(zone_rect.adjusted(0, 0, 0, 0), Qt.AlignCenter, f"{zone.zone_id}\n{int(zone.radius)}")

        corner_names = ["top_left", "top_right", "bottom_right", "bottom_left"]
        short_labels = {"top_left": "1", "top_right": "2", "bottom_right": "3", "bottom_left": "4"}
        for name, point in zip(corner_names, self._quad.points()):
            corner = self._world_to_view(point.x, point.y)
            painter.setBrush(QColor("#101010" if name != self._drag_corner_name else "#de5030"))
            painter.setPen(QPen(QColor("white"), 1.5))
            painter.drawEllipse(corner, self._corner_radius_px, self._corner_radius_px)
            painter.setPen(QColor("#101010"))
            painter.drawText(QRectF(corner.x() + 12, corner.y() - 12, 28, 24), Qt.AlignLeft | Qt.AlignVCenter, short_labels[name])

        if self._pointer is not None:
            pointer = self._world_to_view(self._pointer[0], self._pointer[1])
            painter.setBrush(QColor("#101010"))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(pointer, 6, 6)

        if self._freeze_active:
            painter.setPen(QPen(QColor("#101010"), 2.0, Qt.DashLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawPolygon(quad_polygon)

    def _paint_grid(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(QPen(QColor("#e7e7e2"), 1.0))
        for index in range(1, 8):
            x = rect.left() + (rect.width() * index / 8.0)
            y = rect.top() + (rect.height() * index / 8.0)
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

    def _corner_at(self, world: tuple[float, float]) -> str | None:
        for name, point in zip(
            ["top_left", "top_right", "bottom_right", "bottom_left"],
            self._quad.points(),
        ):
            if ((world[0] - point.x) ** 2 + (world[1] - point.y) ** 2) <= 10000.0:
                return name
        return None

    def _zone_at(self, x: float, y: float) -> int | None:
        for zone in self._zones:
            if ((x - zone.x) ** 2 + (y - zone.y) ** 2) <= zone.radius * zone.radius:
                return zone.zone_id
        return None

    def _set_corner(self, name: str, point: WorkspacePoint) -> None:
        setattr(self._quad, name, point)

    def _ordered_quad_points(self) -> list[WorkspacePoint]:
        points = list(self._quad.points())
        center_x = sum(point.x for point in points) / len(points)
        center_y = sum(point.y for point in points) / len(points)
        return sorted(
            points,
            key=lambda point: math.atan2(point.y - center_y, point.x - center_x),
        )

    def _world_bounds(self) -> tuple[float, float, float, float]:
        return self._view_bounds

    def _scene_rect(self) -> QRectF:
        return QRectF(self.rect().adjusted(40, 40, -40, -40))

    def _world_to_view(self, x: float, y: float) -> QPointF:
        min_x, max_x, min_y, max_y = self._world_bounds()
        scene_rect = self._scene_rect()
        normalized_x = (x - min_x) / (max_x - min_x)
        normalized_y = (y - min_y) / (max_y - min_y)
        return QPointF(
            scene_rect.left() + normalized_x * scene_rect.width(),
            scene_rect.bottom() - normalized_y * scene_rect.height(),
        )

    def _view_to_world(self, point: QPointF) -> tuple[float, float] | None:
        scene_rect = self._scene_rect()
        if not scene_rect.contains(point):
            return None
        min_x, max_x, min_y, max_y = self._world_bounds()
        normalized_x = (point.x() - scene_rect.left()) / scene_rect.width()
        normalized_y = (scene_rect.bottom() - point.y()) / scene_rect.height()
        return (
            min_x + normalized_x * (max_x - min_x),
            min_y + normalized_y * (max_y - min_y),
        )

    def _world_radius_to_view(self, radius: float) -> float:
        min_x, max_x, _, _ = self._world_bounds()
        scene_rect = self._scene_rect()
        return max(10.0, radius * scene_rect.width() / max(1.0, (max_x - min_x)))
