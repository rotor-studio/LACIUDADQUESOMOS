from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.config.store import SettingsStore
from app.models.settings import AppSettings
from app.network.udp_listener import UdpListener
from app.osc_output.sender import OscSender
from app.utils.randomizer import generate_value


class MainWindow(QMainWindow):
    received_text = Signal(str, tuple)
    error_text = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("LACIUDADQUESOMOS")
        self.resize(1320, 860)

        self.settings_path = Path(__file__).resolve().parents[2] / "presets" / "settings.json"
        self.store = SettingsStore(self.settings_path)
        self.settings = self.store.load()

        self.osc_sender = OscSender(self.settings.osc_host, self.settings.osc_port)
        self.udp_listener = UdpListener(
            self.settings.udp_host,
            self.settings.udp_port,
            self._forward_network_message,
            self._forward_error,
        )
        self.simulation_index = 1
        self.simulation_timer = QTimer(self)
        self.simulation_timer.timeout.connect(self._step_simulation)
        self.simulation_timer.setInterval(self.settings.simulation_interval_ms)
        self.last_active_button: QPushButton | None = None

        self.received_text.connect(self._handle_udp_text)
        self.error_text.connect(self._append_log)

        self._build_ui()
        self._apply_settings_to_form()
        self._apply_theme()
        self.udp_listener.start()
        self._append_log(
            f"Listening UDP on {self.settings.udp_host}:{self.settings.udp_port}"
        )

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(18, 18, 18, 18)

        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(14)

        hero = QFrame()
        hero.setObjectName("heroCard")
        hero_layout = QVBoxLayout(hero)
        title = QLabel("Panel interactivo OSC")
        title.setObjectName("heroTitle")
        subtitle = QLabel("Entrada UDP, salida OSC y simulacion directa para MadMapper")
        subtitle.setObjectName("heroSubtitle")
        hero_layout.addWidget(title)
        hero_layout.addWidget(subtitle)
        left_layout.addWidget(hero)

        grid_group = QGroupBox("Simulador 1..40")
        grid_layout = QGridLayout(grid_group)
        grid_layout.setHorizontalSpacing(10)
        grid_layout.setVerticalSpacing(10)
        self.grid_buttons: dict[int, QPushButton] = {}
        for index in range(1, 41):
            button = QPushButton(f"{index}")
            button.setMinimumHeight(56)
            button.setCheckable(False)
            button.clicked.connect(lambda _checked=False, value=index: self._process_event(value, "SIM"))
            row = (index - 1) // 5
            col = (index - 1) % 5
            grid_layout.addWidget(button, row, col)
            self.grid_buttons[index] = button
        left_layout.addWidget(grid_group, stretch=1)

        sim_group = QGroupBox("Secuencia automatica")
        sim_layout = QHBoxLayout(sim_group)
        self.sequence_start_button = QPushButton("Start")
        self.sequence_stop_button = QPushButton("Stop")
        self.sequence_stop_button.setEnabled(False)
        self.sequence_start_button.clicked.connect(self._start_simulation)
        self.sequence_stop_button.clicked.connect(self._stop_simulation)
        sim_layout.addWidget(self.sequence_start_button)
        sim_layout.addWidget(self.sequence_stop_button)
        left_layout.addWidget(sim_group)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(14)

        config_group = QGroupBox("Configuracion")
        config_layout = QGridLayout(config_group)

        self.udp_host_input = QLineEdit()
        self.udp_port_input = QSpinBox()
        self.udp_port_input.setRange(1, 65535)
        self.osc_host_input = QLineEdit()
        self.osc_port_input = QSpinBox()
        self.osc_port_input.setRange(1, 65535)
        self.osc_prefix_input = QLineEdit()
        self.random_min_input = QSpinBox()
        self.random_min_input.setRange(0, 9999)
        self.random_max_input = QSpinBox()
        self.random_max_input.setRange(0, 9999)
        self.sim_interval_input = QSpinBox()
        self.sim_interval_input.setRange(50, 10000)
        self.sim_interval_input.setSuffix(" ms")

        config_fields = [
            ("UDP host", self.udp_host_input),
            ("UDP port", self.udp_port_input),
            ("OSC host", self.osc_host_input),
            ("OSC port", self.osc_port_input),
            ("OSC prefix", self.osc_prefix_input),
            ("Random min", self.random_min_input),
            ("Random max", self.random_max_input),
            ("Sim interval", self.sim_interval_input),
        ]
        for row, (label_text, widget) in enumerate(config_fields):
            config_layout.addWidget(QLabel(label_text), row, 0)
            config_layout.addWidget(widget, row, 1)

        buttons_row = QHBoxLayout()
        self.apply_button = QPushButton("Apply")
        self.save_button = QPushButton("Save")
        self.test_button = QPushButton("Test 20")
        self.apply_button.clicked.connect(self._apply_runtime_settings)
        self.save_button.clicked.connect(self._save_settings)
        self.test_button.clicked.connect(lambda: self._process_event(20, "TEST"))
        buttons_row.addWidget(self.apply_button)
        buttons_row.addWidget(self.save_button)
        buttons_row.addWidget(self.test_button)
        config_layout.addLayout(buttons_row, len(config_fields), 0, 1, 2)
        right_layout.addWidget(config_group)

        log_group = QGroupBox("Actividad")
        log_layout = QVBoxLayout(log_group)
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")
        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        log_layout.addWidget(self.status_label)
        log_layout.addWidget(self.log_output)
        right_layout.addWidget(log_group, stretch=1)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([820, 500])

        save_action = QAction("Save settings", self)
        save_action.triggered.connect(self._save_settings)
        self.menuBar().addAction(save_action)

    def _apply_theme(self) -> None:
        self.setStyleSheet(
            """
            QWidget {
                background: #f4efe7;
                color: #1c1b1a;
                font-family: "Avenir Next", "Segoe UI", sans-serif;
                font-size: 14px;
            }
            QMainWindow {
                background: #f4efe7;
            }
            QGroupBox {
                background: #fffaf4;
                border: 1px solid #e0d4c4;
                border-radius: 18px;
                margin-top: 14px;
                font-weight: 600;
                padding-top: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 6px;
            }
            #heroCard {
                background: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 1,
                    stop: 0 #1f4037, stop: 1 #99f2c8
                );
                border-radius: 24px;
                padding: 22px;
            }
            #heroTitle {
                color: white;
                font-size: 30px;
                font-weight: 700;
            }
            #heroSubtitle {
                color: rgba(255, 255, 255, 0.88);
                font-size: 15px;
            }
            QPushButton {
                background: #1c6e63;
                color: white;
                border: none;
                border-radius: 14px;
                padding: 12px 16px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: #15584f;
            }
            QPushButton:pressed {
                background: #0e433c;
            }
            QLineEdit, QSpinBox, QPlainTextEdit {
                background: white;
                border: 1px solid #d6c8b8;
                border-radius: 12px;
                padding: 8px 10px;
            }
            #statusLabel {
                background: #efe3d3;
                border-radius: 10px;
                padding: 10px 12px;
                font-weight: 600;
            }
            """
        )

    def _apply_settings_to_form(self) -> None:
        self.udp_host_input.setText(self.settings.udp_host)
        self.udp_port_input.setValue(self.settings.udp_port)
        self.osc_host_input.setText(self.settings.osc_host)
        self.osc_port_input.setValue(self.settings.osc_port)
        self.osc_prefix_input.setText(self.settings.osc_prefix)
        self.random_min_input.setValue(self.settings.random_min)
        self.random_max_input.setValue(self.settings.random_max)
        self.sim_interval_input.setValue(self.settings.simulation_interval_ms)

    def _read_form_settings(self) -> AppSettings:
        prefix = self.osc_prefix_input.text().strip() or "/ruta"
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return AppSettings(
            udp_host=self.udp_host_input.text().strip() or "0.0.0.0",
            udp_port=self.udp_port_input.value(),
            osc_host=self.osc_host_input.text().strip() or "127.0.0.1",
            osc_port=self.osc_port_input.value(),
            osc_prefix=prefix.rstrip("/") or "/ruta",
            random_min=self.random_min_input.value(),
            random_max=self.random_max_input.value(),
            simulation_interval_ms=self.sim_interval_input.value(),
        )

    def _apply_runtime_settings(self) -> None:
        self.settings = self._read_form_settings()
        self.osc_sender.reconfigure(self.settings.osc_host, self.settings.osc_port)
        self.udp_listener.reconfigure(self.settings.udp_host, self.settings.udp_port)
        self.simulation_timer.setInterval(self.settings.simulation_interval_ms)
        self.status_label.setText(
            f"UDP {self.settings.udp_host}:{self.settings.udp_port} | "
            f"OSC {self.settings.osc_host}:{self.settings.osc_port}"
        )
        self._append_log("Runtime settings applied")

    def _save_settings(self) -> None:
        self.settings = self._read_form_settings()
        self.store.save(self.settings)
        self._append_log(f"Settings saved to {self.settings_path}")

    def _forward_network_message(self, text: str, address: tuple[str, int]) -> None:
        self.received_text.emit(text, address)

    def _forward_error(self, message: str) -> None:
        self.error_text.emit(message)

    def _handle_udp_text(self, text: str, address: tuple[str, int]) -> None:
        try:
            number = int(text)
        except ValueError:
            self._append_log(f"Invalid UDP payload from {address[0]}:{address[1]} -> {text!r}")
            return
        self._process_event(number, f"UDP {address[0]}:{address[1]}")

    def _process_event(self, number: int, source: str) -> None:
        if not 1 <= number <= 40:
            self._append_log(f"Ignored out-of-range value from {source}: {number}")
            return
        settings = self._read_form_settings()
        random_value = generate_value(settings.random_min, settings.random_max)
        address = f"{settings.osc_prefix}/{number}/{random_value}"
        try:
            self.osc_sender.send_route(address)
        except OSError as exc:
            self._append_log(f"OSC send error: {exc}")
            return
        self.status_label.setText(f"{source} -> {address}")
        self._flash_button(number)
        self._append_log(f"{source} -> {address}")

    def _flash_button(self, number: int) -> None:
        if self.last_active_button is not None:
            self.last_active_button.setStyleSheet("")
        button = self.grid_buttons[number]
        button.setStyleSheet("background: #ca5a2e;")
        self.last_active_button = button
        QTimer.singleShot(250, lambda: button.setStyleSheet(""))

    def _append_log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_output.appendPlainText(f"[{timestamp}] {message}")

    def _start_simulation(self) -> None:
        self.settings = self._read_form_settings()
        self.simulation_timer.setInterval(self.settings.simulation_interval_ms)
        self.simulation_index = 1
        self.simulation_timer.start()
        self.sequence_start_button.setEnabled(False)
        self.sequence_stop_button.setEnabled(True)
        self._append_log("Automatic sequence started")

    def _stop_simulation(self) -> None:
        self.simulation_timer.stop()
        self.sequence_start_button.setEnabled(True)
        self.sequence_stop_button.setEnabled(False)
        self._append_log("Automatic sequence stopped")

    def _step_simulation(self) -> None:
        self._process_event(self.simulation_index, "AUTO")
        self.simulation_index += 1
        if self.simulation_index > 40:
            self.simulation_index = 1

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.udp_listener.stop()
        self.simulation_timer.stop()
        super().closeEvent(event)


def run() -> None:
    app = QApplication([])
    window = MainWindow()
    window.show()
    app.exec()
