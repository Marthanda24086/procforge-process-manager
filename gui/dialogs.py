"""
dialogs.py
==========
All modal dialogs for the Process Manager GUI:

  ConfirmKillDialog   — "Are you sure?" with SIGTERM/SIGKILL context
  ProcessDetailDialog — Full single-process info panel
  CriticalWarning     — Bright-red alert for system-critical processes
  AboutDialog         — Application info

Author : Senior OS Engineer
"""

from __future__ import annotations

import signal
from datetime import datetime
from typing import List

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTextEdit, QFrame, QScrollArea, QWidget
)
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QFont, QColor, QPalette

from process_engine import ProcessInfo


# ─────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────

def _h_separator() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.Shape.HLine)
    f.setStyleSheet("border: 1px solid #30363d;")
    return f


def _label(text: str, bold: bool = False, color: str = "#c9d1d9",
           size: int = 13) -> QLabel:
    lbl = QLabel(text)
    font = QFont()
    font.setPointSize(size)
    if bold:
        font.setBold(True)
    lbl.setFont(font)
    lbl.setStyleSheet(f"color: {color}; background: transparent;")
    lbl.setWordWrap(True)
    return lbl


# ─────────────────────────────────────────────────────────────────
# ConfirmKillDialog
# ─────────────────────────────────────────────────────────────────

class ConfirmKillDialog(QDialog):
    """
    Confirmation dialog before sending a kill signal.

    Returns:  QDialog.DialogCode.Accepted  if user confirms
              QDialog.DialogCode.Rejected  otherwise
    """

    def __init__(self, processes: List[ProcessInfo], force: bool,
                 parent=None) -> None:
        super().__init__(parent)
        self.force = force
        sig_name  = "SIGKILL (Force Kill)" if force else "SIGTERM (Graceful)"
        sig_color = "#f85149" if force else "#e3b341"

        self.setWindowTitle("Confirm Process Termination")
        self.setMinimumWidth(460)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        # Icon + title row
        top = QHBoxLayout()
        icon = _label("⚠", bold=True, color=sig_color, size=22)
        icon.setFixedWidth(36)
        title = _label(f"Send {sig_name}?", bold=True,
                       color=sig_color, size=14)
        top.addWidget(icon)
        top.addWidget(title)
        top.addStretch()
        layout.addLayout(top)
        layout.addWidget(_h_separator())

        # Process list
        if len(processes) == 1:
            p = processes[0]
            info = (
                f"<b>PID:</b>  {p.pid}<br>"
                f"<b>Name:</b> {p.name}<br>"
                f"<b>User:</b> {p.username}<br>"
                f"<b>State:</b> {p.state}"
            )
            lbl = QLabel(info)
            lbl.setStyleSheet(
                "color: #c9d1d9; background: #161b22; "
                "border: 1px solid #30363d; border-radius: 6px; "
                "padding: 10px;"
            )
            lbl.setTextFormat(Qt.TextFormat.RichText)
            layout.addWidget(lbl)
        else:
            scroll = QScrollArea()
            scroll.setMaximumHeight(160)
            scroll.setStyleSheet("border: 1px solid #30363d; border-radius: 6px;")
            container = QWidget()
            vbox = QVBoxLayout(container)
            vbox.setSpacing(4)
            for p in processes:
                row = _label(
                    f"PID {p.pid:>6}  ·  {p.name:<25}  ({p.username})",
                    color="#c9d1d9"
                )
                row.setStyleSheet("color:#c9d1d9; padding: 2px 8px;")
                vbox.addWidget(row)
            scroll.setWidget(container)
            scroll.setWidgetResizable(True)
            layout.addWidget(scroll)

        layout.addWidget(_h_separator())

        # Warning text
        if force:
            warn = _label(
                "⚠  SIGKILL cannot be caught or ignored. "
                "The process will be terminated immediately "
                "without any cleanup.",
                color="#f85149"
            )
        else:
            warn = _label(
                "ℹ  SIGTERM requests graceful shutdown. "
                "The process may handle or ignore this signal.",
                color="#e3b341"
            )
        layout.addWidget(warn)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFixedWidth(90)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        confirm_text = "Force Kill" if force else "Send SIGTERM"
        confirm_btn = QPushButton(confirm_text)
        confirm_btn.setFixedWidth(120)
        confirm_btn.setObjectName("btn_kill" if not force else "btn_force_kill")
        confirm_btn.clicked.connect(self.accept)
        btn_row.addWidget(confirm_btn)

        layout.addLayout(btn_row)


# ─────────────────────────────────────────────────────────────────
# ProcessDetailDialog
# ─────────────────────────────────────────────────────────────────

class ProcessDetailDialog(QDialog):
    """Full detail view for a single process."""

    def __init__(self, process: ProcessInfo, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Process Detail — {process.name} [{process.pid}]")
        self.setMinimumSize(520, 420)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(20, 20, 20, 20)

        # Title
        title = _label(
            f"🔍  {process.name}",
            bold=True, color="#58a6ff", size=15
        )
        layout.addWidget(title)
        layout.addWidget(_h_separator())

        # Detail grid
        details = [
            ("PID",             str(process.pid)),
            ("Parent PID",      str(process.ppid)),
            ("State",           f"{process.state} ({process.state_char})"),
            ("User",            process.username),
            ("CPU %",           f"{process.cpu_percent:.2f}%"),
            ("Memory %",        f"{process.mem_percent:.2f}%"),
            ("RSS",             f"{process.mem_rss_kb:,} KB  "
                                f"({process.mem_rss_mb:.1f} MB)"),
            ("Virtual Memory",  f"{process.mem_vsz_kb:,} KB"),
            ("Threads",         str(process.num_threads)),
            ("Priority",        str(process.priority)),
            ("Nice",            str(process.nice)),
            ("Started",         (datetime.fromtimestamp(process.create_time)
                                 .strftime("%Y-%m-%d %H:%M:%S")
                                 if process.create_time > 0 else "—")),
        ]

        grid_widget = QWidget()
        grid_widget.setStyleSheet(
            "background:#161b22; border-radius:6px; padding: 4px;"
        )
        grid_layout = QVBoxLayout(grid_widget)
        grid_layout.setSpacing(2)

        for key, value in details:
            row = QHBoxLayout()
            k_lbl = _label(f"{key}:", bold=True, color="#8b949e")
            k_lbl.setFixedWidth(130)
            v_lbl = _label(value, color="#c9d1d9")
            row.addWidget(k_lbl)
            row.addWidget(v_lbl)
            row.addStretch()
            grid_layout.addLayout(row)

        layout.addWidget(grid_widget)

        # Command line
        cmd_title = _label("Command Line:", bold=True, color="#8b949e")
        layout.addWidget(cmd_title)

        cmd_box = QTextEdit()
        cmd_box.setPlainText(process.cmdline or f"[{process.name}]")
        cmd_box.setReadOnly(True)
        cmd_box.setMaximumHeight(70)
        cmd_box.setStyleSheet(
            "background:#161b22; color:#c9d1d9; "
            "border:1px solid #30363d; border-radius:6px; padding:6px;"
        )
        layout.addWidget(cmd_box)

        # Warnings
        if process.is_zombie:
            w = _label(
                "⚠ ZOMBIE — Parent process has not called wait(). "
                "This process is consuming a PID slot.",
                color="#f85149", bold=True
            )
            layout.addWidget(w)

        layout.addWidget(_h_separator())

        close_btn = QPushButton("Close")
        close_btn.setFixedWidth(80)
        close_btn.clicked.connect(self.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)


# ─────────────────────────────────────────────────────────────────
# CriticalWarning
# ─────────────────────────────────────────────────────────────────

class CriticalWarning(QDialog):
    """
    Bright-red modal alert when user tries to kill a critical system process.
    """

    def __init__(self, pid: int, name: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("⛔  Critical Process Warning")
        self.setFixedWidth(420)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(24, 24, 24, 24)

        icon = _label("⛔", bold=True, color="#f85149", size=28)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon)

        title = _label("Critical System Process", bold=True,
                        color="#f85149", size=14)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        layout.addWidget(_h_separator())

        msg = _label(
            f"PID <b>{pid}</b> (<b>{name}</b>) is a critical system process.\n\n"
            f"Killing it may crash the system, corrupt data, or require "
            f"a hard reboot.\n\n"
            f"This action has been blocked for safety.",
            color="#e3b341"
        )
        msg.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(msg)

        layout.addWidget(_h_separator())

        ok_btn = QPushButton("Understood")
        ok_btn.setObjectName("btn_kill")
        ok_btn.setFixedWidth(120)
        ok_btn.clicked.connect(self.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)


# ─────────────────────────────────────────────────────────────────
# AboutDialog
# ─────────────────────────────────────────────────────────────────

class AboutDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About processkiller")
        self.setFixedSize(380, 260)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(10)

        title = _label("⚡ processkiller", bold=True, color="#58a6ff", size=18)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        sub = _label(
            "Next-Generation Process Manager\n"
            "CLI (C/POSIX) + PyQt6 GUI",
            color="#8b949e", size=11
        )
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(sub)
        layout.addWidget(_h_separator())

        info = _label(
            "• /proc filesystem parser (Linux)\n"
            "• psutil backend (Windows/macOS)\n"
            "• SIGTERM / SIGKILL dispatch\n"
            "• Real-time QThread monitoring\n"
            "• Dark-mode PyQt6 UI",
            color="#c9d1d9", size=12
        )
        layout.addWidget(info)
        layout.addWidget(_h_separator())

        close_btn = QPushButton("Close")
        close_btn.setFixedWidth(80)
        close_btn.clicked.connect(self.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)
