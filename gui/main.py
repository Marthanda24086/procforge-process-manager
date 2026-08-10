"""
main.py
=======
Entry point for the processkiller PyQt6 GUI.

Responsibilities:
  - Detect admin/root privileges
  - Set up QApplication with dark theme
  - Configure high-DPI settings
  - Load custom font (Inter / Segoe UI)
  - Launch MainWindow
  - Install global exception hook for crash logging

Run:
  python main.py

Author : Senior OS Engineer
"""

from __future__ import annotations

import sys
import os
import traceback
from datetime import datetime
from pathlib import Path

# ── Ensure gui/ is on the Python path ──────────────────────────
GUI_DIR = Path(__file__).parent
sys.path.insert(0, str(GUI_DIR))

from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtGui import QFont, QFontDatabase

from styles import DARK_STYLESHEET
from main_window import MainWindow
from process_killer import is_admin


# ─────────────────────────────────────────────────────────────────
# Global exception hook — log unhandled crashes
# ─────────────────────────────────────────────────────────────────

def _exception_hook(exc_type, exc_value, exc_tb):
    """Catch unhandled exceptions, write to crash log, show dialog."""
    tb_str = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))

    crash_log = GUI_DIR.parent / "crash_log.txt"
    try:
        with open(crash_log, "a") as fh:
            fh.write(f"\n[{datetime.now()}] CRASH\n{tb_str}\n")
    except Exception:
        pass

    # Show error dialog if QApplication exists
    app = QApplication.instance()
    if app:
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Icon.Critical)
        msg.setWindowTitle("processkiller — Unhandled Error")
        msg.setText("An unexpected error occurred.")
        msg.setDetailedText(tb_str)
        msg.exec()

    sys.__excepthook__(exc_type, exc_value, exc_tb)


sys.excepthook = _exception_hook


# ─────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────

def main() -> int:
    # ── High-DPI: Qt6 enables this by default, no setAttribute needed ──
    app = QApplication(sys.argv)
    app.setApplicationName("processkiller")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("Senior OS Engineer")

    # ── Apply dark stylesheet ────────────────────────────────────
    app.setStyleSheet(DARK_STYLESHEET)

    # ── Font: prefer Inter → Segoe UI → system sans-serif ───────
    font_name = "Segoe UI"   # Windows default
    for candidate in ["Inter", "Segoe UI", "SF Pro Display", "Ubuntu"]:
        if candidate in QFontDatabase.families():
            font_name = candidate
            break

    app_font = QFont(font_name, 10)
    app_font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    app.setFont(app_font)

    # ── Admin / root warning ─────────────────────────────────────
    admin = is_admin()
    if not admin:
        # Non-blocking status — just noted in title bar
        pass

    # ── Launch main window ───────────────────────────────────────
    window = MainWindow()
    window.show()

    # ── Event loop ───────────────────────────────────────────────
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
