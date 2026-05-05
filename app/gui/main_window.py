from __future__ import annotations

from datetime import datetime
import math
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QAbstractSpinBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QDoubleSpinBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.config.store import SettingsStore
from app.gui.calibration_canvas import CalibrationCanvas
from app.models.settings import AppSettings, TriggerZone, WorkspacePoint, WorkspaceQuad
from app.network.lidar_reader import LidarReader
from app.osc_output.sender import OscSender


class MainWindow(QMainWindow):
    lidar_points_received = Signal(object)
    lidar_status_received = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("LACIUDADQUESOMOS")
        self.resize(1480, 900)

        self.settings_path = Path(__file__).resolve().parents[2] / "presets" / "settings.json"
        self.store = SettingsStore(self.settings_path)
        self.settings = self.store.load()
        self.osc_sender = OscSender(self.settings.osc_host, self.settings.osc_port)
        self.lidar_reader = LidarReader(self._forward_lidar_points, self._forward_lidar_status)
        self.lidar_connected = False

        self.pointer_world: tuple[float, float] | None = None
        self.freeze_until = 0.0
        self.pending_digits = ""
        self.next_zone_id = self._compute_next_zone_id()
        self.raw_lidar_points: list[tuple[float, float]] = []
        self.latest_lidar_points: list[tuple[float, float]] = []
        self.latest_lidar_inside_points: list[tuple[float, float]] = []
        self.active_zone_ids: set[int] = set()
        self.blocked_zone_ids: set[int] = set()
        self.zone_visual_until: dict[int, float] = {}
        self.zone_blocked_until: dict[int, float] = {}
        self.show_lidar_rays = False

        self.freeze_timer = QTimer(self)
        self.freeze_timer.setInterval(100)
        self.freeze_timer.timeout.connect(self._refresh_runtime_state)
        self.lidar_points_received.connect(self._handle_lidar_points)
        self.lidar_status_received.connect(self._handle_lidar_status)

        self._build_ui()
        self._apply_settings_to_form()
        self._reload_zone_list()
        self._sync_canvas()
        self._apply_theme()
        self._install_shortcuts()
        self.freeze_timer.start()
        self._append_log("Click: punto | Arrastrar: esquinas | G: guardar | 1..9: guardar por ID | Supr: borrar | Ctrl+S: guardar")

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        self.canvas = CalibrationCanvas()
        self.canvas.point_clicked.connect(self._handle_point_clicked)
        self.canvas.point_hovered.connect(self._handle_point_hovered)
        self.canvas.quad_changed.connect(self._handle_quad_changed)
        self.canvas.zone_selected.connect(self._select_zone)
        layout.addWidget(self.canvas, stretch=1)

        panel = QWidget()
        panel.setFixedWidth(238)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(6)

        self.status_label = QLabel()
        self.pointer_label = QLabel("X -, Y -")
        self.pending_label = QLabel("ID -")

        self.lidar_port_input = QComboBox()
        self.lidar_port_input.setEditable(False)
        self.osc_host_input = QLineEdit()
        self.osc_port_input = QSpinBox()
        self.osc_port_input.setRange(1, 65535)
        self.osc_prefix_input = QLineEdit()
        self.freeze_input = QSpinBox()
        self.freeze_input.setRange(0, 60000)
        self.freeze_input.setSuffix(" ms")
        self.refresh_ports_button = QPushButton("Refresh")
        self.refresh_ports_button.clicked.connect(self._refresh_lidar_ports)
        self.lidar_toggle_button = QPushButton("Connect")
        self.lidar_toggle_button.clicked.connect(self._toggle_lidar)
        self.reset_calibration_button = QPushButton("Reset")
        self.reset_calibration_button.clicked.connect(self._reset_calibration)
        self.rays_toggle_button = QPushButton("Rays")
        self.rays_toggle_button.clicked.connect(self._toggle_lidar_rays)
        self.rotate_left_button = QPushButton("Rot -90")
        self.rotate_left_button.clicked.connect(lambda: self._rotate_lidar(-90))
        self.rotate_right_button = QPushButton("Rot +90")
        self.rotate_right_button.clicked.connect(lambda: self._rotate_lidar(90))
        self.flip_x_button = QPushButton("Flip X")
        self.flip_x_button.clicked.connect(self._flip_lidar_x)
        self.flip_y_button = QPushButton("Flip Y")
        self.flip_y_button.clicked.connect(self._flip_lidar_y)
        self.scale_input = QDoubleSpinBox()
        self.scale_input.setRange(0.05, 20.0)
        self.scale_input.setDecimals(2)
        self.scale_input.setSingleStep(0.05)
        self.scale_input.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.scale_input.valueChanged.connect(self._update_lidar_transform_inputs)
        self.offset_x_input = QSpinBox()
        self.offset_x_input.setRange(-5000, 5000)
        self.offset_x_input.setSingleStep(25)
        self.offset_x_input.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.offset_x_input.valueChanged.connect(self._update_lidar_transform_inputs)
        self.offset_y_input = QSpinBox()
        self.offset_y_input.setRange(-5000, 5000)
        self.offset_y_input.setSingleStep(25)
        self.offset_y_input.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.offset_y_input.valueChanged.connect(self._update_lidar_transform_inputs)
        self.radius_input = QSpinBox()
        self.radius_input.setRange(10, 3000)
        self.radius_input.setSingleStep(10)
        self.radius_input.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.radius_input.valueChanged.connect(self._update_selected_zone_radius)

        lidar_grid = QGridLayout()
        lidar_grid.setContentsMargins(0, 0, 0, 0)
        lidar_grid.setHorizontalSpacing(6)
        lidar_grid.setVerticalSpacing(4)
        lidar_grid.addWidget(QLabel("LIDAR"), 0, 0)
        lidar_grid.addWidget(self.lidar_port_input, 0, 1)
        panel_layout.addLayout(lidar_grid)

        lidar_buttons = QHBoxLayout()
        lidar_buttons.addWidget(self.refresh_ports_button)
        lidar_buttons.addWidget(self.lidar_toggle_button)
        lidar_buttons.addWidget(self.reset_calibration_button)
        lidar_buttons.addWidget(self.rays_toggle_button)
        panel_layout.addLayout(lidar_buttons)

        transform_buttons = QHBoxLayout()
        transform_buttons.addWidget(self.rotate_left_button)
        transform_buttons.addWidget(self.rotate_right_button)
        panel_layout.addLayout(transform_buttons)

        flip_buttons = QHBoxLayout()
        flip_buttons.addWidget(self.flip_x_button)
        flip_buttons.addWidget(self.flip_y_button)
        panel_layout.addLayout(flip_buttons)

        transform_grid = QGridLayout()
        transform_grid.setContentsMargins(0, 0, 0, 0)
        transform_grid.setHorizontalSpacing(6)
        transform_grid.setVerticalSpacing(4)
        transform_grid.addWidget(QLabel("Zoom"), 0, 0)
        transform_grid.addLayout(self._stepper_row(self.scale_input, -0.05, 0.05), 0, 1)
        transform_grid.addWidget(QLabel("Off X"), 1, 0)
        transform_grid.addLayout(self._stepper_row(self.offset_x_input, -25, 25), 1, 1)
        transform_grid.addWidget(QLabel("Off Y"), 2, 0)
        transform_grid.addLayout(self._stepper_row(self.offset_y_input, -25, 25), 2, 1)
        panel_layout.addLayout(transform_grid)

        panel_layout.addWidget(self.status_label)
        panel_layout.addWidget(self.pointer_label)
        panel_layout.addWidget(self.pending_label)
        radius_row = QHBoxLayout()
        radius_row.setContentsMargins(0, 0, 0, 0)
        radius_row.setSpacing(4)
        radius_row.addWidget(QLabel("Radio"))
        radius_row.addLayout(self._stepper_row(self.radius_input, -10, 10))
        panel_layout.addLayout(radius_row)

        self.zone_list = QListWidget()
        self.zone_list.currentItemChanged.connect(self._handle_list_selection)
        panel_layout.addWidget(self.zone_list, stretch=1)

        osc_grid = QGridLayout()
        osc_grid.setContentsMargins(0, 0, 0, 0)
        osc_grid.setHorizontalSpacing(6)
        osc_grid.setVerticalSpacing(4)
        osc_fields = [
            ("OSC", self.osc_host_input),
            ("Port", self.osc_port_input),
            ("Path", self.osc_prefix_input),
            ("Freeze", self.freeze_input),
        ]
        for row, (label_text, widget) in enumerate(osc_fields):
            osc_grid.addWidget(QLabel(label_text), row, 0)
            osc_grid.addWidget(widget, row, 1)
        panel_layout.addLayout(osc_grid)

        self.save_button = QPushButton("Guardar")
        self.save_button.clicked.connect(self._save_settings)
        panel_layout.addWidget(self.save_button)

        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumBlockCount(200)
        panel_layout.addWidget(self.log_output, stretch=1)

        layout.addWidget(panel)

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self._save_settings)
        QShortcut(QKeySequence(Qt.Key_Delete), self, activated=self._delete_selected_zone)
        QShortcut(QKeySequence(Qt.Key_Backspace), self, activated=self._delete_selected_zone)
        QShortcut(QKeySequence("G"), self, activated=self._save_current_point_next_id)
        QShortcut(QKeySequence("R"), self, activated=self._toggle_lidar_rays)

    def _apply_theme(self) -> None:
        self.setStyleSheet(
            """
            QWidget {
                background: #f1f1ee;
                color: #111111;
                font-family: "Segoe UI", sans-serif;
                font-size: 12px;
            }
            QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QListWidget, QPlainTextEdit, QLabel {
                background: #fbfbf9;
                border: 1px solid #d6d6d0;
                padding: 4px;
            }
            QLabel {
                min-height: 16px;
            }
            QPushButton {
                background: #101010;
                color: white;
                border: none;
                padding: 6px;
                min-height: 24px;
            }
            QPushButton[stepper="true"] {
                min-width: 24px;
                max-width: 24px;
                padding: 0px;
            }
            QListWidget::item:selected {
                background: #de5030;
                color: white;
            }
            """
        )

    def _stepper_row(self, spinbox: QAbstractSpinBox, negative_delta: float, positive_delta: float) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        minus_button = QPushButton("-")
        minus_button.setProperty("stepper", True)
        minus_button.clicked.connect(lambda: self._step_spinbox(spinbox, negative_delta))
        plus_button = QPushButton("+")
        plus_button.setProperty("stepper", True)
        plus_button.clicked.connect(lambda: self._step_spinbox(spinbox, positive_delta))
        layout.addWidget(minus_button)
        layout.addWidget(spinbox, stretch=1)
        layout.addWidget(plus_button)
        return layout

    def _step_spinbox(self, spinbox: QAbstractSpinBox, delta: float) -> None:
        if isinstance(spinbox, QDoubleSpinBox):
            spinbox.setValue(spinbox.value() + float(delta))
        elif isinstance(spinbox, QSpinBox):
            spinbox.setValue(spinbox.value() + int(delta))

    def _apply_settings_to_form(self) -> None:
        self.osc_host_input.setText(self.settings.osc_host)
        self.osc_port_input.setValue(self.settings.osc_port)
        self.osc_prefix_input.setText(self.settings.osc_prefix)
        self.freeze_input.setValue(self.settings.freeze_ms)
        self._refresh_lidar_ports()
        if self.settings.lidar_port:
            index = self.lidar_port_input.findText(self.settings.lidar_port)
            if index >= 0:
                self.lidar_port_input.setCurrentIndex(index)
        self.scale_input.blockSignals(True)
        self.scale_input.setValue(self.settings.lidar_scale)
        self.scale_input.blockSignals(False)
        self.offset_x_input.blockSignals(True)
        self.offset_x_input.setValue(int(self.settings.lidar_offset_x))
        self.offset_x_input.blockSignals(False)
        self.offset_y_input.blockSignals(True)
        self.offset_y_input.setValue(int(self.settings.lidar_offset_y))
        self.offset_y_input.blockSignals(False)
        self.radius_input.blockSignals(True)
        self.radius_input.setValue(90)
        self.radius_input.blockSignals(False)
        self._update_status_text("Ready")
        self._update_pending_label()

    def _read_form_settings(self) -> AppSettings:
        prefix = self.osc_prefix_input.text().strip() or "/dispara"
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return AppSettings(
            lidar_port=self.lidar_port_input.currentText().strip(),
            lidar_rotation_deg=self.settings.lidar_rotation_deg,
            lidar_flip_x=self.settings.lidar_flip_x,
            lidar_flip_y=self.settings.lidar_flip_y,
            lidar_scale=self.scale_input.value(),
            lidar_offset_x=float(self.offset_x_input.value()),
            lidar_offset_y=float(self.offset_y_input.value()),
            osc_host=self.osc_host_input.text().strip() or "127.0.0.1",
            osc_port=self.osc_port_input.value(),
            osc_prefix=prefix.rstrip("/") or "/dispara",
            freeze_ms=self.freeze_input.value(),
            workspace_quad=self.settings.workspace_quad,
            trigger_zones=list(self.settings.trigger_zones),
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.text().isdigit():
            self.pending_digits += event.text()
            self._update_pending_label()
            if self.pointer_world is not None and len(self.pending_digits) == 1:
                self._save_current_point_with_id(int(self.pending_digits))
                self.pending_digits = ""
                self._update_pending_label()
            return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.pointer_world is not None:
            zone_id = int(self.pending_digits) if self.pending_digits else self.next_zone_id
            self._save_current_point_with_id(zone_id)
            self.pending_digits = ""
            self._update_pending_label()
            return
        if event.key() == Qt.Key_Escape:
            self.pending_digits = ""
            self._update_pending_label()
            return
        super().keyPressEvent(event)

    def _handle_point_hovered(self, x: float, y: float) -> None:
        self.pointer_label.setText(f"X {x:.1f}, Y {y:.1f}")

    def _handle_point_clicked(self, x: float, y: float) -> None:
        self.pointer_world = (x, y)
        self.canvas.set_pointer(self.pointer_world)
        self.pointer_label.setText(f"X {x:.1f}, Y {y:.1f}")
        self._process_pointer_interaction()

    def _handle_quad_changed(self, quad: WorkspaceQuad) -> None:
        self.settings.workspace_quad = quad
        self._recompute_lidar_display()
        self._sync_canvas()

    def _handle_list_selection(self, current: QListWidgetItem | None, previous: QListWidgetItem | None) -> None:
        del previous
        zone_id = int(current.data(Qt.UserRole)) if current is not None else None
        self.canvas.set_selected_zone_id(zone_id)
        zone = self._find_zone_by_id(zone_id) if zone_id is not None else None
        if zone is not None:
            self.radius_input.blockSignals(True)
            self.radius_input.setValue(int(zone.radius))
            self.radius_input.blockSignals(False)

    def _save_current_point_next_id(self) -> None:
        if self.pointer_world is None:
            return
        self._save_current_point_with_id(self.next_zone_id)

    def _save_current_point_with_id(self, zone_id: int) -> None:
        if self.pointer_world is None:
            return
        zone = self._find_zone_by_id(zone_id)
        if zone is None:
            self.settings.trigger_zones.append(
                TriggerZone(zone_id=zone_id, x=self.pointer_world[0], y=self.pointer_world[1], radius=float(self.radius_input.value()))
            )
            self._append_log(f"Punto {zone_id} guardado")
        else:
            zone.x = self.pointer_world[0]
            zone.y = self.pointer_world[1]
            zone.radius = float(self.radius_input.value())
            self._append_log(f"Punto {zone_id} actualizado")
        self.settings.trigger_zones.sort(key=lambda item: item.zone_id)
        self.next_zone_id = self._compute_next_zone_id()
        self._reload_zone_list()
        self._select_zone(zone_id)
        self._sync_canvas()

    def _delete_selected_zone(self) -> None:
        zone_id = self._current_selected_zone_id()
        if zone_id is None:
            return
        self.settings.trigger_zones = [zone for zone in self.settings.trigger_zones if zone.zone_id != zone_id]
        self.next_zone_id = self._compute_next_zone_id()
        self._reload_zone_list()
        self._sync_canvas()
        self._append_log(f"Punto {zone_id} borrado")

    def _process_pointer_interaction(self) -> None:
        if self.pointer_world is None:
            return
        zone = self._find_zone_at_point(*self.pointer_world)
        if zone is None or monotonic() < self.freeze_until:
            return
        self._trigger_zone(zone.zone_id, "POINT")

    def _trigger_zone(self, zone_id: int, source: str) -> None:
        self.settings = self._read_form_settings()
        self.osc_sender.reconfigure(self.settings.osc_host, self.settings.osc_port)
        address = f"{self.settings.osc_prefix}/{zone_id}"
        try:
            self.osc_sender.send_route(address)
        except OSError as exc:
            self._append_log(f"OSC error: {exc}")
            return
        self.freeze_until = monotonic() + (self.settings.freeze_ms / 1000.0)
        self.zone_visual_until[zone_id] = monotonic() + 0.35
        self._refresh_active_zone_ids()
        self._sync_canvas()
        self._update_status_text(f"{source} {address}")
        self._append_log(f"{source} -> {address}")

    def _save_settings(self) -> None:
        self.settings = self._read_form_settings()
        self.store.save(self.settings)
        self._append_log(f"Config guardada en {self.settings_path}")

    def _refresh_lidar_ports(self) -> None:
        current = self.lidar_port_input.currentText().strip()
        ports = LidarReader.available_ports()
        self.lidar_port_input.clear()
        self.lidar_port_input.addItems(ports)
        if current:
            index = self.lidar_port_input.findText(current)
            if index >= 0:
                self.lidar_port_input.setCurrentIndex(index)

    def _toggle_lidar(self) -> None:
        if self.lidar_connected:
            self.lidar_reader.stop()
            self.lidar_connected = False
            self.lidar_toggle_button.setText("Connect")
            self.canvas.set_lidar_points([])
            self._append_log("LIDAR desconectado")
            return
        port = self.lidar_port_input.currentText().strip()
        if not port:
            self._append_log("No hay puerto LIDAR seleccionado")
            return
        self.settings = self._read_form_settings()
        self.lidar_reader.start(port)
        self.lidar_connected = True
        self.lidar_toggle_button.setText("Disconnect")
        self._append_log(f"Conectando LIDAR en {port}")

    def _forward_lidar_points(self, points: list[tuple[float, float]]) -> None:
        self.lidar_points_received.emit(points)

    def _forward_lidar_status(self, message: str) -> None:
        self.lidar_status_received.emit(message)

    def _handle_lidar_points(self, points: list[tuple[float, float]]) -> None:
        self.raw_lidar_points = points
        self._recompute_lidar_display()

    def _handle_lidar_status(self, message: str) -> None:
        self._append_log(message)
        if message.startswith("LIDAR error"):
            self.lidar_connected = False
            self.lidar_toggle_button.setText("Connect")

    def _reload_zone_list(self) -> None:
        selected = self._current_selected_zone_id()
        self.zone_list.clear()
        for zone in self.settings.trigger_zones:
            item = QListWidgetItem(f"{zone.zone_id:03d}  {zone.x:.0f}, {zone.y:.0f}  r{zone.radius:.0f}")
            item.setData(Qt.UserRole, zone.zone_id)
            self.zone_list.addItem(item)
            if zone.zone_id == selected:
                self.zone_list.setCurrentItem(item)

    def _sync_canvas(self) -> None:
        self.canvas.set_scene(self.settings.workspace_quad, self.settings.trigger_zones)
        self.canvas.set_pointer(self.pointer_world)
        self.canvas.set_freeze_active(monotonic() < self.freeze_until)
        self.canvas.set_lidar_points(self.latest_lidar_points)
        self.canvas.set_lidar_inside_points(self.latest_lidar_inside_points)
        self.canvas.set_active_zone_ids(self.active_zone_ids)
        self.canvas.set_blocked_zone_ids(self.blocked_zone_ids)
        self.canvas.set_show_lidar_rays(self.show_lidar_rays)
        self.canvas.set_lidar_origin(self._lidar_origin_point())

    def _refresh_runtime_state(self) -> None:
        frozen = monotonic() < self.freeze_until
        self.canvas.set_freeze_active(frozen)
        self._refresh_active_zone_ids()
        self._refresh_blocked_zone_ids()
        if frozen:
            self._update_status_text("Freeze")

    def _update_status_text(self, message: str) -> None:
        suffix = ""
        if monotonic() < self.freeze_until:
            suffix = f" | {max(0, int((self.freeze_until - monotonic()) * 1000))} ms"
        self.status_label.setText(f"{message}{suffix}")

    def _update_pending_label(self) -> None:
        self.pending_label.setText(f"ID {self.pending_digits or self.next_zone_id}")

    def _current_selected_zone_id(self) -> int | None:
        current = self.zone_list.currentItem()
        return int(current.data(Qt.UserRole)) if current is not None else None

    def _select_zone(self, zone_id: int) -> None:
        for row in range(self.zone_list.count()):
            item = self.zone_list.item(row)
            if int(item.data(Qt.UserRole)) == zone_id:
                self.zone_list.setCurrentItem(item)
                self.canvas.set_selected_zone_id(zone_id)
                return

    def _compute_next_zone_id(self) -> int:
        existing = {zone.zone_id for zone in self.settings.trigger_zones}
        candidate = 1
        while candidate in existing:
            candidate += 1
        return candidate

    def _find_zone_by_id(self, zone_id: int) -> TriggerZone | None:
        for zone in self.settings.trigger_zones:
            if zone.zone_id == zone_id:
                return zone
        return None

    def _find_zone_at_point(self, x: float, y: float) -> TriggerZone | None:
        for zone in self.settings.trigger_zones:
            if ((x - zone.x) ** 2 + (y - zone.y) ** 2) <= zone.radius * zone.radius:
                return zone
        return None

    def _append_log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_output.appendPlainText(f"[{timestamp}] {message}")

    def _rotate_lidar(self, degrees: int) -> None:
        self.settings.lidar_rotation_deg = (self.settings.lidar_rotation_deg + degrees) % 360
        self._append_log(f"LIDAR rot {self.settings.lidar_rotation_deg}")
        self._recompute_lidar_display()
        self._sync_canvas()

    def _flip_lidar_x(self) -> None:
        self.settings.lidar_flip_x = not self.settings.lidar_flip_x
        self._append_log(f"Flip X {self.settings.lidar_flip_x}")
        self._recompute_lidar_display()
        self._sync_canvas()

    def _flip_lidar_y(self) -> None:
        self.settings.lidar_flip_y = not self.settings.lidar_flip_y
        self._append_log(f"Flip Y {self.settings.lidar_flip_y}")
        self._recompute_lidar_display()
        self._sync_canvas()

    def _update_lidar_transform_inputs(self) -> None:
        self.settings.lidar_scale = self.scale_input.value()
        self.settings.lidar_offset_x = float(self.offset_x_input.value())
        self.settings.lidar_offset_y = float(self.offset_y_input.value())
        self._recompute_lidar_display()
        self._sync_canvas()

    def _update_selected_zone_radius(self, value: int) -> None:
        zone = self._find_zone_by_id(self._current_selected_zone_id() or -1)
        if zone is None:
            return
        zone.radius = float(value)
        self._reload_zone_list()
        self._select_zone(zone.zone_id)
        self._sync_canvas()
        self._append_log(f"Radio {zone.zone_id} -> {value}")

    def _transform_lidar_point(self, x: float, y: float) -> tuple[float, float]:
        if self.settings.lidar_flip_x:
            x = -x
        if self.settings.lidar_flip_y:
            y = -y
        radians = math.radians(self.settings.lidar_rotation_deg)
        rotated_x = (x * math.cos(radians)) - (y * math.sin(radians))
        rotated_y = (x * math.sin(radians)) + (y * math.cos(radians))
        scaled_x = rotated_x * self.settings.lidar_scale
        scaled_y = rotated_y * self.settings.lidar_scale
        return (
            scaled_x + self.settings.lidar_offset_x,
            scaled_y + self.settings.lidar_offset_y,
        )

    def _point_in_workspace(self, point: tuple[float, float]) -> bool:
        x, y = point
        polygon = [(item.x, item.y) for item in self._ordered_workspace_points()]
        inside = False
        count = len(polygon)
        for index in range(count):
            x1, y1 = polygon[index]
            x2, y2 = polygon[(index + 1) % count]
            intersects = ((y1 > y) != (y2 > y)) and (
                x < (x2 - x1) * (y - y1) / max(1e-9, (y2 - y1)) + x1
            )
            if intersects:
                inside = not inside
        return inside

    def _update_active_zones_from_lidar(self) -> None:
        detected_ids: set[int] = set()
        source_points = self.latest_lidar_inside_points or self.latest_lidar_points
        for zone in self.settings.trigger_zones:
            radius_squared = zone.radius * zone.radius
            for x, y in source_points:
                delta_x = x - zone.x
                delta_y = y - zone.y
                if (delta_x * delta_x) + (delta_y * delta_y) <= radius_squared:
                    detected_ids.add(zone.zone_id)
                    break
        now = monotonic()
        if now < self.freeze_until:
            for zone_id in detected_ids:
                self.zone_blocked_until[zone_id] = now + 0.25
            self._refresh_blocked_zone_ids()
            self._refresh_active_zone_ids()
            return

        for zone_id in detected_ids:
            self.zone_visual_until[zone_id] = now + 0.2
        self._refresh_active_zone_ids()
        self._refresh_blocked_zone_ids()
        if detected_ids:
            self._trigger_zone(sorted(detected_ids)[0], "LIDAR")

    def _recompute_lidar_display(self) -> None:
        transformed = [self._transform_lidar_point(x, y) for x, y in self.raw_lidar_points]
        bounded = [point for point in transformed if -5000.0 <= point[0] <= 5000.0 and -5000.0 <= point[1] <= 5000.0]
        inside = [point for point in bounded if self._point_in_workspace(point)]
        self.latest_lidar_points = bounded
        self.latest_lidar_inside_points = inside
        self.canvas.set_lidar_points(self.latest_lidar_points)
        self.canvas.set_lidar_inside_points(self.latest_lidar_inside_points)
        self.canvas.set_lidar_origin(self._lidar_origin_point())
        self._update_status_text(f"LIDAR {len(self.latest_lidar_inside_points)} in / {len(self.latest_lidar_points)} total")
        self._update_active_zones_from_lidar()

    def _reset_calibration(self) -> None:
        self.settings.workspace_quad = WorkspaceQuad(
            top_left=WorkspacePoint(-900.0, 1800.0),
            top_right=WorkspacePoint(900.0, 1800.0),
            bottom_right=WorkspacePoint(900.0, 0.0),
            bottom_left=WorkspacePoint(-900.0, 0.0),
        )
        self.settings.lidar_rotation_deg = 0
        self.settings.lidar_flip_x = False
        self.settings.lidar_flip_y = False
        self.settings.lidar_scale = 1.0
        self.settings.lidar_offset_x = 0.0
        self.settings.lidar_offset_y = 0.0
        self.scale_input.blockSignals(True)
        self.scale_input.setValue(1.0)
        self.scale_input.blockSignals(False)
        self.offset_x_input.blockSignals(True)
        self.offset_x_input.setValue(0)
        self.offset_x_input.blockSignals(False)
        self.offset_y_input.blockSignals(True)
        self.offset_y_input.setValue(0)
        self.offset_y_input.blockSignals(False)
        self._recompute_lidar_display()
        self._sync_canvas()
        self._append_log("Calibracion reseteada")

    def _toggle_lidar_rays(self) -> None:
        self.show_lidar_rays = not self.show_lidar_rays
        self.canvas.set_show_lidar_rays(self.show_lidar_rays)
        self.rays_toggle_button.setText("Rays on" if self.show_lidar_rays else "Rays")
        self._append_log(f"Rays {'on' if self.show_lidar_rays else 'off'}")

    def _refresh_active_zone_ids(self) -> None:
        now = monotonic()
        self.zone_visual_until = {
            zone_id: until
            for zone_id, until in self.zone_visual_until.items()
            if until > now
        }
        self.active_zone_ids = set(self.zone_visual_until.keys())
        self.canvas.set_active_zone_ids(self.active_zone_ids)

    def _refresh_blocked_zone_ids(self) -> None:
        now = monotonic()
        self.zone_blocked_until = {
            zone_id: until
            for zone_id, until in self.zone_blocked_until.items()
            if until > now
        }
        self.blocked_zone_ids = set(self.zone_blocked_until.keys())
        self.canvas.set_blocked_zone_ids(self.blocked_zone_ids)

    def _ordered_workspace_points(self) -> list:
        points = list(self.settings.workspace_quad.points())
        center_x = sum(point.x for point in points) / len(points)
        center_y = sum(point.y for point in points) / len(points)
        return sorted(
            points,
            key=lambda point: math.atan2(point.y - center_y, point.x - center_x),
        )

    def _lidar_origin_point(self) -> tuple[float, float]:
        return self._transform_lidar_point(0.0, 0.0)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.freeze_timer.stop()
        self.lidar_reader.stop()
        super().closeEvent(event)


def run() -> None:
    app = QApplication([])
    window = MainWindow()
    window.show()
    app.exec()
