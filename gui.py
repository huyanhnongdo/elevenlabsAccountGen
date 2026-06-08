"""
ElevenLabs Account Generator — PySide6 GUI

DISCLAIMER: This software is for EDUCATIONAL PURPOSES ONLY.
The author assumes no liability for misuse. Use at your own risk.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QFont, QTextCursor, QColor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QTabWidget, QWidget, QVBoxLayout, QHBoxLayout,
    QFormLayout, QGroupBox, QLineEdit, QComboBox, QSpinBox, QPushButton,
    QTextEdit, QTableWidget, QTableWidgetItem, QHeaderView, QLabel,
    QProgressBar, QCheckBox, QFileDialog, QMessageBox, QScrollArea,
    QFrame,
)

# ---------------------------------------------------------------------------
# Load config.toml
# ---------------------------------------------------------------------------
from config import (
    CAPTCHA_PROVIDER, CAPTCHA_API_KEY,
    DONGVANFB_API_KEY, DONGVANFB_ACCOUNT_TYPE,
    GRAPH_EMAIL, GRAPH_CLIENT_ID, GRAPH_REFRESH_TOKEN,
    DEFAULT_PASSWORD, MAX_WORKERS,
    EMAIL_VERIFY_MODE, LOG_LEVEL, PROXY_LIST,
    save_config,
)

# ---------------------------------------------------------------------------
# Global font setup
# ---------------------------------------------------------------------------

FONT_FAMILY = "SF Pro Display" if sys.platform == "darwin" else "Segoe UI"
FONT_MONO = "SF Mono" if sys.platform == "darwin" else "Cascadia Code"


def make_font(size: int, bold: bool = False, mono: bool = False) -> QFont:
    family = FONT_MONO if mono else FONT_FAMILY
    f = QFont(family, size)
    f.setBold(bold)
    return f


# ---------------------------------------------------------------------------
# Color theme (GitHub Dark)
# ---------------------------------------------------------------------------

C = {
    "bg":           "#0D1117",
    "surface":      "#161B22",
    "surface2":     "#21262D",
    "border":       "#30363D",
    "text":         "#E6EDF3",
    "text_dim":     "#8B949E",
    "accent":       "#58A6FF",
    "green":        "#3FB950",
    "red":          "#F85149",
    "yellow":       "#D29922",
    "white":        "#F0F6FC",
}

THEME = f"""
    QMainWindow, QWidget {{
        background-color: {C['bg']};
        color: {C['text']};
    }}
    QGroupBox {{
        border: 1px solid {C['border']};
        border-radius: 8px;
        margin-top: 16px;
        padding: 20px 16px 12px 16px;
        font-size: 15px;
        font-weight: bold;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 8px;
        color: {C['accent']};
    }}
    QLineEdit, QSpinBox, QComboBox {{
        background: {C['surface']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        padding: 8px 10px;
        color: {C['text']};
        font-size: 14px;
        min-height: 20px;
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 1px solid {C['accent']};
    }}
    QComboBox::drop-down {{
        border: none;
        padding-right: 8px;
    }}
    QComboBox QAbstractItemView {{
        background: {C['surface']};
        color: {C['text']};
        selection-background-color: {C['accent']};
        selection-color: {C['white']};
        font-size: 14px;
        padding: 4px;
    }}
    QPushButton {{
        background: {C['surface2']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        padding: 10px 20px;
        color: {C['text']};
        font-size: 14px;
        font-weight: bold;
    }}
    QPushButton:hover {{
        background: {C['border']};
    }}
    QPushButton:pressed {{
        background: {C['accent']};
    }}
    QPushButton#btnStart {{
        background: {C['green']};
        border: none;
        color: #000;
        font-weight: bold;
        font-size: 16px;
        padding: 12px 32px;
    }}
    QPushButton#btnStart:hover {{ background: #2EA043; }}
    QPushButton#btnStop {{
        background: {C['red']};
        border: none;
        color: #FFF;
        font-weight: bold;
        font-size: 16px;
        padding: 12px 32px;
    }}
    QPushButton#btnStop:hover {{ background: #D0353F; }}
    QTabWidget::pane {{
        border: 1px solid {C['border']};
        border-radius: 6px;
        background: {C['bg']};
    }}
    QTabBar::tab {{
        background: {C['surface']};
        padding: 10px 28px;
        border: 1px solid {C['border']};
        border-bottom: none;
        color: {C['text_dim']};
        font-size: 15px;
        font-weight: bold;
        margin-right: 2px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
    }}
    QTabBar::tab:selected {{
        background: {C['bg']};
        color: {C['accent']};
        border-bottom: 2px solid {C['accent']};
    }}
    QCheckBox {{
        color: {C['text']};
        font-size: 15px;
        spacing: 8px;
    }}
    QCheckBox::indicator {{
        width: 20px;
        height: 20px;
        border: 2px solid {C['border']};
        border-radius: 4px;
        background: {C['surface']};
    }}
    QCheckBox::indicator:checked {{
        background: {C['accent']};
        border-color: {C['accent']};
    }}
    QProgressBar {{
        border: 1px solid {C['border']};
        border-radius: 6px;
        text-align: center;
        background: {C['surface']};
        font-size: 13px;
        font-weight: bold;
        min-height: 24px;
    }}
    QProgressBar::chunk {{
        background: {C['accent']};
        border-radius: 5px;
    }}
    QScrollBar:vertical {{
        background: {C['bg']};
        width: 10px;
        border-radius: 5px;
    }}
    QScrollBar::handle:vertical {{
        background: {C['border']};
        border-radius: 5px;
        min-height: 30px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    QStatusBar {{
        background: {C['surface']};
        color: {C['text_dim']};
        font-size: 13px;
    }}
    QHeaderView::section {{
        background: {C['surface2']};
        color: {C['text']};
        padding: 8px 10px;
        border: none;
        border-right: 1px solid {C['border']};
        border-bottom: 1px solid {C['border']};
        font-size: 14px;
        font-weight: bold;
    }}
    QTableWidget {{
        background: {C['surface']};
        color: {C['text']};
        gridline-color: {C['border']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        font-size: 13px;
    }}
    QTableWidget::item {{
        padding: 6px 10px;
    }}
    QTableWidget::item:selected {{
        background: {C['accent']};
        color: {C['white']};
    }}
    QScrollArea {{
        border: none;
    }}
"""


# ---------------------------------------------------------------------------
# QHandler — bridges logging to QTextEdit
# ---------------------------------------------------------------------------

class QLogHandler(logging.Handler):
    def __init__(self, signal: Signal):
        super().__init__()
        self.signal = signal
        self.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

    def emit(self, record):
        msg = self.format(record)
        level = record.levelno
        if level >= logging.ERROR:
            color = C["red"]
        elif level >= logging.WARNING:
            color = C["yellow"]
        elif level >= logging.INFO:
            color = C["green"]
        else:
            color = C["text_dim"]
        self.signal.emit(msg, color)


# ---------------------------------------------------------------------------
# Worker thread
# ---------------------------------------------------------------------------

class GeneratorWorker(QThread):
    log_signal = Signal(str, str)
    progress_signal = Signal(int, int, int, int)
    account_signal = Signal(dict)
    finished_signal = Signal()
    error_signal = Signal(str)

    def __init__(self, gen, mode, emails, count, password):
        super().__init__()
        self.gen = gen
        self.mode = mode
        self.emails = emails
        self.count = count
        self.password = password

    def stop(self):
        from client import SHUTDOWN
        SHUTDOWN.set()

    def run(self):
        import logging as _logging
        log = _logging.getLogger("elevenlabs")
        handler = QLogHandler(self.log_signal)
        log.addHandler(handler)
        log.setLevel(_logging.INFO)

        import client as _client
        with _client.COUNTER_LOCK:
            _client.SUCCESS_COUNT = 0
            _client.FAIL_COUNT = 0
            _client.TOTAL_ATTEMPTED = 0
        _client.SHUTDOWN.clear()

        start = time.time()
        try:
            if self.mode == "auto-buy":
                results = self.gen.generate(count=self.count, password=self.password)
            else:
                results = self.gen.generate(emails=self.emails, password=self.password)
        except Exception as e:
            self.error_signal.emit(str(e))
            log.removeHandler(handler)
            return

        elapsed = int(time.time() - start)
        with _client.COUNTER_LOCK:
            s, f, t = _client.SUCCESS_COUNT, _client.FAIL_COUNT, _client.TOTAL_ATTEMPTED
        self.progress_signal.emit(s, f, t, elapsed)

        for r in results:
            created = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            self.account_signal.emit({
                "email": r.email,
                "password": r.password,
                "api_key": r.extra.get("api_key", ""),
                "api_key_hashed": r.extra.get("api_key_hashed", ""),
                "id_token": r.id_token,
                "refresh_token": r.refresh_token,
                "local_id": r.local_id,
                "status": "OK" if r.success else f"FAIL: {r.error}",
                "created_at": created,
            })

        self.finished_signal.emit()
        log.removeHandler(handler)


# ---------------------------------------------------------------------------
# Config Tab — scrollable form
# ---------------------------------------------------------------------------

class ConfigTab(QScrollArea):
    test_reg_signal = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        self.setWidget(container)
        layout = QVBoxLayout(container)
        layout.setSpacing(12)
        layout.setContentsMargins(8, 8, 8, 8)

        # ---- Captcha ----
        gb = QGroupBox("Captcha")
        form = QFormLayout(gb)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.captcha_provider = QComboBox()
        self.captcha_provider.addItems(["ezcaptcha"])
        self.captcha_key = QLineEdit()
        self.captcha_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.captcha_key.setPlaceholderText("Nhập API key...")
        self.captcha_key.setMinimumWidth(350)
        form.addRow("Provider:", self.captcha_provider)
        form.addRow("API Key:", self.captcha_key)
        layout.addWidget(gb)

        # ---- DongVanFB ----
        gb = QGroupBox("Auto-buy Outlook (DongVanFB)")
        form = QFormLayout(gb)
        form.setSpacing(10)
        self.auto_buy = QCheckBox("Bật auto-buy (tự động mua Outlook về reg)")
        self.auto_buy.toggled.connect(self._toggle_auto_buy)
        self.dvfb_key = QLineEdit()
        self.dvfb_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.dvfb_key.setPlaceholderText("Nhập DongVanFB API key...")
        dvfb_row = QHBoxLayout()
        dvfb_row.addWidget(self.dvfb_key, stretch=1)
        self.btn_balance = QPushButton("  Check số dư")
        self.btn_balance.setMaximumWidth(150)
        self.btn_balance.clicked.connect(self._check_balance)
        dvfb_row.addWidget(self.btn_balance)

        self.outlook_type = QComboBox()
        self.outlook_type.addItems([
            "outlook_new (50đ)", "hotmail_new (50đ)",
            "outlook_domain_new (50đ)", "outlook_trusted (450đ)",
            "hotmail_trusted (450đ)",
        ])
        self.buy_count = QSpinBox()
        self.buy_count.setRange(1, 1000)
        self.buy_count.setValue(5)
        form.addRow(self.auto_buy)
        form.addRow("API Key:", dvfb_row)
        form.addRow("Loại mail:", self.outlook_type)
        form.addRow("Số lượng:", self.buy_count)
        layout.addWidget(gb)

        # ---- Generator ----
        gb = QGroupBox("Generator Settings")
        form = QFormLayout(gb)
        form.setSpacing(10)
        self.workers = QSpinBox()
        self.workers.setRange(1, 50)
        self.workers.setValue(3)
        self.password = QLineEdit()
        self.password.setPlaceholderText("Để trống để tạo mật khẩu ngẫu nhiên")
        self.proxy_list = QTextEdit()
        self.proxy_list.setMaximumHeight(90)
        self.proxy_list.setPlaceholderText("http://user:pass@host:port   (mỗi dòng 1 proxy)")
        self.proxy_list.setFont(make_font(13, mono=True))

        proxy_row = QHBoxLayout()
        proxy_row.addWidget(self.proxy_list, stretch=1)
        btn_load_proxy = QPushButton("  Load file")
        btn_load_proxy.clicked.connect(self._load_proxy_file)
        btn_load_proxy.setMaximumWidth(120)
        proxy_row.addWidget(btn_load_proxy)

        form.addRow("Workers:", self.workers)
        form.addRow("Password:", self.password)
        form.addRow("Proxies:", proxy_row)
        layout.addWidget(gb)

        # ---- Test Register (1 account, manual verify) ----
        gb = QGroupBox("Test Register (1 tài khoản — nhập email + paste link verify)")
        form = QFormLayout(gb)
        form.setSpacing(10)
        self.test_email = QLineEdit()
        self.test_email.setPlaceholderText("email@domain.com")
        self.test_email.setMinimumWidth(300)
        row = QHBoxLayout()
        self.btn_test_reg = QPushButton("  REG NGAY")
        self.btn_test_reg.setObjectName("btnStart")
        self.btn_test_reg.setMinimumHeight(40)
        self.btn_test_reg.setMinimumWidth(160)
        self.btn_test_reg.clicked.connect(self._test_reg)
        row.addWidget(self.test_email)
        row.addWidget(self.btn_test_reg)
        row.addStretch()
        form.addRow("Email:", row)
        layout.addWidget(gb)

        # ---- Buttons ----
        btn_layout = QHBoxLayout()
        btn_load = QPushButton("  Load config")
        btn_load.clicked.connect(self.load_env)
        btn_save = QPushButton("  Save config")
        btn_save.clicked.connect(self.save_env)
        btn_layout.addWidget(btn_load)
        btn_layout.addWidget(btn_save)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        layout.addStretch()
        self.load_env()

    def _load_proxy_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Chọn file proxy", "", "Text files (*.txt);;All files (*)")
        if not path:
            return
        try:
            with open(path, "r") as f:
                content = f.read()
            self.proxy_list.setPlainText(content.strip())
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Không đọc được file: {e}")

    def _check_balance(self):
        key = self.dvfb_key.text().strip()
        if not key:
            QMessageBox.critical(self, "Lỗi", "Nhập API key trước")
            return
        try:
            from dongvanfb import DongVanFB
            api = DongVanFB(key)
            bal = api.balance()
            self.btn_balance.setText(f"  Số dư: {bal:,}đ")
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", str(e))

    def _toggle_auto_buy(self, checked):
        for w in [self.buy_count, self.dvfb_key, self.outlook_type]:
            w.setEnabled(checked)
        self.btn_balance.setEnabled(True)

    def _test_reg(self):
        email = self.test_email.text().strip()
        if not email or "@" not in email:
            QMessageBox.critical(self, "Lỗi", "Vui lòng nhập email hợp lệ")
            return
        self.test_reg_signal.emit(email)

    def load_env(self):
        """Load values from config.toml via config.py."""
        # Re-import to pick up fresh file changes
        import config as _cfg
        import importlib
        importlib.reload(_cfg)

        self.captcha_key.setText(_cfg.CAPTCHA_API_KEY)
        idx = self.captcha_provider.findText(_cfg.CAPTCHA_PROVIDER)
        if idx >= 0:
            self.captcha_provider.setCurrentIndex(idx)
        self.dvfb_key.setText(_cfg.DONGVANFB_API_KEY)
        self.workers.setValue(_cfg.MAX_WORKERS)
        pwd = _cfg.DEFAULT_PASSWORD
        self.password.setText("" if pwd == "gl#+1[rGeUYL;4FD" else pwd)
        self.proxy_list.setPlainText("\n".join(_cfg.PROXY_LIST) if _cfg.PROXY_LIST else "")

    def save_env(self):
        proxies = [p.strip() for p in self.proxy_list.toPlainText().splitlines() if p.strip()]
        save_config({
            "captcha": {
                "provider": self.captcha_provider.currentText(),
                "api_key": self.captcha_key.text(),
            },
            "dongvanfb": {
                "api_key": self.dvfb_key.text(),
                "account_type": self.outlook_type.currentText().split(" (")[0],
            },
            "graph": {
                "email": "",
                "client_id": "",
                "refresh_token": "",
            },
            "generator": {
                "default_password": self.password.text(),
                "max_workers": self.workers.value(),
                "email_verify_mode": "manual",
                "log_level": "INFO",
                "proxies": proxies,
            },
        })
        QMessageBox.information(self, "Saved", "Đã lưu config vào config.toml")

    def get_config(self) -> dict:
        proxies = [p.strip() for p in self.proxy_list.toPlainText().splitlines() if p.strip()]
        otype = self.outlook_type.currentText().split(" (")[0]
        return {
            "auto_buy": self.auto_buy.isChecked(),
            "captcha_provider": self.captcha_provider.currentText(),
            "captcha_key": self.captcha_key.text(),
            "dvfb_key": self.dvfb_key.text(),
            "outlook_type": otype,
            "buy_count": self.buy_count.value(),
            "workers": self.workers.value(),
            "password": self.password.text(),
            "proxies": proxies,
            "test_email": self.test_email.text().strip(),
        }


# ---------------------------------------------------------------------------
# Log Widget
# ---------------------------------------------------------------------------

class LogWidget(QTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFont(make_font(13, mono=True))
        self.document().setMaximumBlockCount(5000)
        self.setStyleSheet(f"""
            QTextEdit {{
                background-color: {C['surface']};
                color: {C['text']};
                border: 1px solid {C['border']};
                border-radius: 6px;
            }}
        """)

    def append_colored(self, text: str, color: str):
        escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.append(f'<span style="color:{color};">{escaped}</span>')


# ---------------------------------------------------------------------------
# Accounts Table
# ---------------------------------------------------------------------------

class AccountsTable(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        self.stats_bar = QLabel("Đã tạo: 0  |  Thành công: 0  |  Thất bại: 0")
        self.stats_bar.setFont(make_font(15, bold=True))
        self.stats_bar.setStyleSheet(f"color: {C['text']};")
        layout.addWidget(self.stats_bar)

        self._cols = ["email", "password", "api_key", "id_token", "refresh_token",
                      "local_id", "created_at", "status"]
        self._col_labels = ["Email", "Password", "API Key", "ID Token", "Refresh Token",
                            "Local ID", "Created", "Status"]

        self.table = QTableWidget()
        self.table.setColumnCount(len(self._cols))
        self.table.setHorizontalHeaderLabels(self._col_labels)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        h.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        h.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setColumnWidth(0, 200)
        self.table.setColumnWidth(1, 120)
        self.table.setColumnWidth(2, 160)
        self.table.setColumnWidth(3, 200)
        self.table.setColumnWidth(4, 200)
        self.table.setColumnWidth(5, 200)
        self.table.setColumnWidth(6, 130)
        self.table.setColumnWidth(7, 100)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setFont(make_font(13))
        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        btn_json = QPushButton("  Export JSON")
        btn_json.clicked.connect(self.export_json)
        btn_csv = QPushButton("  Export CSV")
        btn_csv.clicked.connect(self.export_csv)
        btn_txt = QPushButton("  Export TXT")
        btn_txt.clicked.connect(self.export_txt)
        btn_clear = QPushButton("  Clear")
        btn_clear.clicked.connect(self._clear)
        btn_layout.addWidget(btn_json)
        btn_layout.addWidget(btn_csv)
        btn_layout.addWidget(btn_txt)
        btn_layout.addWidget(btn_clear)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def _clear(self):
        self.table.setRowCount(0)
        self.stats_bar.setText("Đã tạo: 0  |  Thành công: 0  |  Thất bại: 0")

    def add_account(self, data: dict):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, key in enumerate(self._cols):
            val = data.get(key, "")
            # Truncate long fields for display
            if key in ("id_token", "refresh_token") and len(val) > 40:
                val = val[:40] + "..."
            item = QTableWidgetItem(val)
            item.setFont(make_font(13))
            if key == "status":
                ok = data.get("status", "").startswith("OK")
                item.setForeground(QColor(C["green"] if ok else C["red"]))
            if key in ("api_key", "id_token", "refresh_token"):
                item.setToolTip(data.get(key, ""))
            self.table.setItem(row, col, item)
        self.table.scrollToBottom()

        ok_count = sum(1 for r in range(self.table.rowCount())
                       if self.table.item(r, len(self._cols) - 1).text().startswith("OK"))
        fail_count = self.table.rowCount() - ok_count
        self.stats_bar.setText(
            f"Đã tạo: {self.table.rowCount()}  |  "
            f"Thành công: {ok_count}  |  "
            f"Thất bại: {fail_count}"
        )

    def export_json(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export JSON", "accounts.json", "JSON (*.json)")
        if not path:
            return
        data = []
        for row in range(self.table.rowCount()):
            data.append({
                "email": self.table.item(row, 0).text(),
                "password": self.table.item(row, 1).text(),
                "apiKey": self.table.item(row, 2).text(),
                "idToken": self.table.item(row, 3).text(),
                "refreshToken": self.table.item(row, 4).text(),
                "localId": self.table.item(row, 5).text(),
                "createdAt": self.table.item(row, 6).text(),
                "status": self.table.item(row, 7).text(),
            })
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
        QMessageBox.information(self, "Exported", f"Đã export {len(data)} accounts ra {path}")

    def export_txt(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export TXT", "accounts.txt", "Text files (*.txt)")
        if not path:
            return
        lines = []
        for row in range(self.table.rowCount()):
            email = self.table.item(row, 0).text()
            password = self.table.item(row, 1).text()
            apikey = self.table.item(row, 2).text()
            lines.append(f"{email}----{password}----{apikey}")
        with open(path, "w") as f:
            f.write("\n".join(lines) + "\n")
        QMessageBox.information(self, "Exported", f"Đã export {len(lines)} accounts ra {path}")

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", "accounts.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["email", "password", "apiKey", "idToken", "refreshToken", "localId", "createdAt", "status"])
            for row in range(self.table.rowCount()):
                w.writerow([
                    self.table.item(row, 0).text(),
                    self.table.item(row, 1).text(),
                    self.table.item(row, 2).text(),
                    self.table.item(row, 3).text(),
                    self.table.item(row, 4).text(),
                    self.table.item(row, 5).text(),
                    self.table.item(row, 6).text(),
                    self.table.item(row, 7).text(),
                ])
        QMessageBox.information(self, "Exported", f"Đã export ra {path}")


# ---------------------------------------------------------------------------
# Check Login Worker
# ---------------------------------------------------------------------------

class CheckLoginWorker(QThread):
    log_signal = Signal(str, str)
    result_signal = Signal(dict)
    progress_signal = Signal(int, int)
    finished_signal = Signal()

    def __init__(self, accounts: list[dict], proxy: str = ""):
        super().__init__()
        self.accounts = accounts
        self.proxy = proxy

    def stop(self):
        pass  # check_login nhanh, không cần stop phức tạp

    def run(self):
        import logging as _logging
        log = _logging.getLogger("elevenlabs")
        handler = QLogHandler(self.log_signal)
        log.addHandler(handler)
        log.setLevel(_logging.INFO)

        from client import check_login, Proxy

        proxy = Proxy(url=self.proxy) if self.proxy else None
        total = len(self.accounts)
        for i, acc in enumerate(self.accounts):
            email = acc.get("email", "").strip()
            password = acc.get("password", "").strip()
            apikey = acc.get("api_key", "").strip()

            if not email or not password:
                continue

            result = check_login(email, password, proxy)
            self.result_signal.emit({
                "email": email,
                "password": password,
                "api_key": apikey,
                "status": result["status"],
                "id_token": result.get("id_token", ""),
                "local_id": result.get("local_id", ""),
                "error": result.get("error", ""),
            })
            self.progress_signal.emit(i + 1, total)

        self.finished_signal.emit()
        log.removeHandler(handler)


# ---------------------------------------------------------------------------
# Check Login Tab
# ---------------------------------------------------------------------------

class CheckLoginTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Import area
        import_layout = QHBoxLayout()
        self.import_path = QLineEdit()
        self.import_path.setPlaceholderText("Chọn file TXT/JSON/CSV...")
        self.import_path.setReadOnly(True)
        btn_browse = QPushButton("  Browse")
        btn_browse.clicked.connect(self._browse)
        btn_check = QPushButton("  CHECK LOGIN")
        btn_check.setObjectName("btnStart")
        btn_check.setMinimumHeight(36)
        btn_check.clicked.connect(self._check)
        btn_stop = QPushButton("  DỪNG")
        btn_stop.setObjectName("btnStop")
        btn_stop.setMinimumHeight(36)
        btn_stop.clicked.connect(self._stop)
        btn_stop.setEnabled(False)
        import_layout.addWidget(self.import_path, stretch=1)
        import_layout.addWidget(btn_browse)
        import_layout.addWidget(btn_check)
        import_layout.addWidget(btn_stop)
        layout.addLayout(import_layout)

        self._worker: Optional[CheckLoginWorker] = None
        self._btn_check = btn_check
        self._btn_stop = btn_stop

        # Progress
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setMinimumHeight(22)
        layout.addWidget(self.progress)

        # Stats
        self.stats = QLabel("Sẵn sàng")
        self.stats.setFont(make_font(14, bold=True))
        self.stats.setStyleSheet(f"color: {C['text']};")
        layout.addWidget(self.stats)

        # Results table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Email", "Password", "API Key", "Status"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setFont(make_font(13))
        layout.addWidget(self.table, stretch=1)

        # Log
        self.log = LogWidget()
        self.log.setMaximumHeight(150)
        layout.addWidget(self.log)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import accounts",
            "", "All supported (*.txt *.json *.csv);;Text (*.txt);;JSON (*.json);;CSV (*.csv)"
        )
        if path:
            self.import_path.setText(path)

    def _parse_file(self, path: str) -> list[dict]:
        """Parse TXT/JSON/CSV into list of {email, password, api_key} dicts."""
        import json as _json

        ext = Path(path).suffix.lower()
        accounts = []

        if ext == ".json":
            with open(path) as f:
                data = _json.load(f)
            for item in data:
                accounts.append({
                    "email": item.get("email", ""),
                    "password": item.get("password", ""),
                    "api_key": item.get("apiKey", item.get("api_key", "")),
                })

        elif ext == ".csv":
            import csv
            with open(path, newline="") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    accounts.append({
                        "email": row.get("email", ""),
                        "password": row.get("password", ""),
                        "api_key": row.get("apiKey", row.get("api_key", "")),
                    })

        elif ext == ".txt":
            with open(path) as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    parts = line.split("----")
                    if len(parts) >= 2:
                        accounts.append({
                            "email": parts[0].strip(),
                            "password": parts[1].strip(),
                            "api_key": parts[2].strip() if len(parts) >= 3 else "",
                        })

        return accounts

    def _check(self):
        path = self.import_path.text().strip()
        if not path:
            QMessageBox.critical(self, "Lỗi", "Chọn file trước")
            return

        try:
            accounts = self._parse_file(path)
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Parse file lỗi: {e}")
            return

        if not accounts:
            QMessageBox.critical(self, "Lỗi", "Không tìm thấy account nào trong file")
            return

        self.table.setRowCount(0)
        self.progress.setVisible(True)
        self.progress.setMaximum(len(accounts))
        self.progress.setValue(0)
        self._btn_check.setEnabled(False)
        self._btn_stop.setEnabled(True)

        cfg = self.window().config_tab.get_config() if hasattr(self.window(), 'config_tab') else {}
        proxy = cfg.get("proxies", [None])[0] if cfg.get("proxies") else ""

        self._worker = CheckLoginWorker(accounts, proxy)
        self._worker.log_signal.connect(self._log)
        self._worker.result_signal.connect(self._add_result)
        self._worker.progress_signal.connect(self._update_progress)
        self._worker.finished_signal.connect(self._done)
        self._worker.start()

    def _stop(self):
        pass  # Login check is fast per account

    def _log(self, msg, color):
        self.log.append_colored(msg, color)

    def _add_result(self, data: dict):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, key in enumerate(["email", "password", "api_key", "status"]):
            item = QTableWidgetItem(data.get(key, ""))
            item.setFont(make_font(13))
            if key == "status":
                ok = data.get("status") == "OK"
                item.setForeground(QColor(C["green"] if ok else C["red"]))
            self.table.setItem(row, col, item)
        self.table.scrollToBottom()

        ok_count = sum(1 for r in range(self.table.rowCount())
                       if self.table.item(r, 3).text() == "OK")
        fail_count = self.table.rowCount() - ok_count
        self.stats.setText(
            f"Đã check: {self.table.rowCount()}  |  "
            f"Sống: {ok_count}  |  "
            f"Chết: {fail_count}"
        )

    def _update_progress(self, done, total):
        self.progress.setValue(done)

    def _done(self):
        self._btn_check.setEnabled(True)
        self._btn_stop.setEnabled(False)


# ---------------------------------------------------------------------------
# Main Window
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ElevenLabs Account Generator")
        self.setMinimumSize(1100, 750)
        self.resize(1150, 800)

        self._worker: Optional[GeneratorWorker] = None

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        self.tabs = QTabWidget()
        self.tabs.setFont(make_font(15, bold=True))
        self.config_tab = ConfigTab()
        self.accounts_table = AccountsTable()

        # ---- Run tab ----
        run_tab = QWidget()
        run_layout = QVBoxLayout(run_tab)
        run_layout.setSpacing(10)

        ctrl = QHBoxLayout()
        self.btn_start = QPushButton("  BẮT ĐẦU")
        self.btn_start.setObjectName("btnStart")
        self.btn_start.clicked.connect(self.start)
        self.btn_start.setMinimumHeight(48)
        self.btn_stop = QPushButton("  DỪNG")
        self.btn_stop.setObjectName("btnStop")
        self.btn_stop.clicked.connect(self.stop)
        self.btn_stop.setEnabled(False)
        self.btn_stop.setMinimumHeight(48)
        ctrl.addWidget(self.btn_start)
        ctrl.addWidget(self.btn_stop)

        self.stats_label = QLabel("Sẵn sàng")
        self.stats_label.setFont(make_font(16, bold=True))
        self.stats_label.setStyleSheet(f"color: {C['text']};")
        ctrl.addSpacing(20)
        ctrl.addWidget(self.stats_label)
        ctrl.addStretch()
        run_layout.addLayout(ctrl)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setMinimumHeight(26)
        run_layout.addWidget(self.progress)

        self.log_widget = LogWidget()
        run_layout.addWidget(self.log_widget, stretch=1)

        self.config_tab.test_reg_signal.connect(self._test_reg_start)

        self.check_login_tab = CheckLoginTab()

        self.tabs.addTab(self.config_tab, "  Cấu hình  ")
        self.tabs.addTab(run_tab, "  Generator & Log  ")
        self.tabs.addTab(self.accounts_table, "  Accounts  ")
        self.tabs.addTab(self.check_login_tab, "  Check Login  ")
        root.addWidget(self.tabs, stretch=1)

        self.status_label = QLabel("  Sẵn sàng")
        self.status_label.setFont(make_font(13))
        self.statusBar().addWidget(self.status_label)

    def _test_reg_start(self, email: str):
        """Switch to Run tab then start test reg with manual email + verify."""
        self._test_email = email
        self.tabs.setCurrentIndex(1)
        self.start(test_mode=True)

    def _log(self, msg, color):
        self.log_widget.append_colored(msg, color)

    def _progress(self, success, fail, total, elapsed):
        self.stats_label.setText(
            f"OK: {success}  |  FAIL: {fail}  |  Tổng: {total}  |  {elapsed}s"
        )
        if total > 0:
            self.progress.setVisible(True)
            self.progress.setMaximum(total)
            self.progress.setValue(success + fail)

    def _account(self, data):
        self.accounts_table.add_account(data)

    def _finished(self):
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.status_label.setText("  Hoàn thành")

    def _error(self, msg):
        QMessageBox.critical(self, "Lỗi", msg)

    def start(self, test_mode: bool = False):
        cfg = self.config_tab.get_config()

        from client import (
            AccountGenerator, create_captcha_solver, create_email_verifier,
            DongVanFBSupplier,
        )
        from dongvanfb import ACCOUNT_TYPES

        captcha = create_captcha_solver(cfg["captcha_provider"], cfg["captcha_key"])

        if test_mode:
            email = getattr(self, "_test_email", cfg["test_email"])
            if not email or "@" not in email:
                QMessageBox.critical(self, "Lỗi", "Vui lòng nhập email")
                return
            mode = "static"
            emails = [email]
            count = 1
            verifier = create_email_verifier("manual")  # user sẽ paste link verify
            supplier = None
            # Hiển thị reminder
            self.log_widget.clear()
            self.log_widget.append_colored(
                "=== TEST MODE: Khi nhận được mail verify, paste link vào terminal đang chạy GUI ===",
                C["yellow"]
            )

            gen = AccountGenerator(
                captcha_solver=captcha,
                max_workers=1,
                proxy_list=cfg["proxies"] if cfg["proxies"] else None,
                email_verifier=verifier,
                mail_supplier=None,
            )
        elif cfg["auto_buy"]:
            if not cfg["dvfb_key"]:
                QMessageBox.critical(self, "Lỗi", "DongVanFB API key is required for auto-buy")
                return
            mode = "auto-buy"
            emails = []
            count = cfg["buy_count"]
            type_id = ACCOUNT_TYPES.get(cfg["outlook_type"], 2)
            supplier = DongVanFBSupplier(api_key=cfg["dvfb_key"], account_type=type_id)
            verifier = create_email_verifier("manual")

            gen = AccountGenerator(
                captcha_solver=captcha,
                max_workers=cfg["workers"],
                proxy_list=cfg["proxies"] if cfg["proxies"] else None,
                email_verifier=verifier,
                mail_supplier=supplier,
            )
        else:
            QMessageBox.critical(self, "Lỗi",
                                 "Bật auto-buy hoặc dùng nút Test Register.\n"
                                 "Dùng CLI để reg với static emails.")
            return

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress.setVisible(True)
        self.progress.setMaximum(count)
        self.progress.setValue(0)
        self.accounts_table._clear()
        self.log_widget.clear() if not test_mode else None
        self.status_label.setText("  Đang chạy...")

        self._worker = GeneratorWorker(gen, mode, emails, count, cfg["password"])
        self._worker.log_signal.connect(self._log)
        self._worker.progress_signal.connect(self._progress)
        self._worker.account_signal.connect(self._account)
        self._worker.finished_signal.connect(self._finished)
        self._worker.error_signal.connect(self._error)
        self._worker.start()

    def stop(self):
        if self._worker:
            self._worker.stop()
        self.btn_stop.setEnabled(False)
        self.status_label.setText("  Đang dừng...")

    def closeEvent(self, event):
        if self._worker and self._worker.isRunning():
            self._worker.stop()
            self._worker.wait(3000)
        event.accept()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("ElevenLabsGen")
    app.setStyleSheet(THEME)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
