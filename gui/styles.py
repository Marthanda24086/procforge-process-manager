"""
styles.py
=========
Dark-mode QSS stylesheet for the Process Manager GUI.

Palette:
  Background:  #0d1117  (GitHub-dark-like gunmetal)
  Surface:     #161b22
  Border:      #30363d
  Accent:      #58a6ff  (GitHub blue)
  Text:        #c9d1d9
  Danger:      #f85149  (red)
  Warning:     #e3b341  (amber)
  Success:     #3fb950  (green)

Author : Senior OS Engineer
"""

DARK_STYLESHEET = """
/* ── Global ── */
QWidget {
    background-color: #0d1117;
    color: #c9d1d9;
    font-family: "Segoe UI", "Inter", "SF Pro Display", sans-serif;
    font-size: 13px;
}

/* ── Main Window ── */
QMainWindow {
    background-color: #0d1117;
}

/* ── Menu Bar ── */
QMenuBar {
    background-color: #161b22;
    color: #c9d1d9;
    border-bottom: 1px solid #30363d;
    padding: 2px;
}
QMenuBar::item:selected { background-color: #21262d; border-radius: 4px; }
QMenu {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 6px;
}
QMenu::item { padding: 6px 20px; }
QMenu::item:selected { background-color: #21262d; color: #58a6ff; }

/* ── Status Bar ── */
QStatusBar {
    background-color: #161b22;
    border-top: 1px solid #30363d;
    color: #8b949e;
    font-size: 11px;
}

/* ── Tool Bar ── */
QToolBar {
    background-color: #161b22;
    border-bottom: 1px solid #30363d;
    spacing: 6px;
    padding: 4px 8px;
}
QToolButton {
    color: #c9d1d9;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 5px 10px;
}
QToolButton:hover {
    background-color: #21262d;
    border-color: #30363d;
    color: #58a6ff;
}
QToolButton:pressed { background-color: #0d1117; }

/* ── Push Buttons ── */
QPushButton {
    background-color: #21262d;
    color: #c9d1d9;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #30363d;
    border-color: #58a6ff;
    color: #58a6ff;
}
QPushButton:pressed { background-color: #161b22; }
QPushButton:disabled { color: #484f58; border-color: #21262d; }

/* Kill button — orange-red */
QPushButton#btn_kill {
    background-color: #3d1f1f;
    border-color: #f85149;
    color: #f85149;
}
QPushButton#btn_kill:hover {
    background-color: #5c2020;
}

/* Force kill button — deeper red */
QPushButton#btn_force_kill {
    background-color: #5c1e1e;
    border-color: #ff5f5f;
    color: #ff5f5f;
    font-weight: bold;
}
QPushButton#btn_force_kill:hover {
    background-color: #7a2020;
}

/* Export button — green */
QPushButton#btn_export {
    background-color: #1a2e1a;
    border-color: #3fb950;
    color: #3fb950;
}
QPushButton#btn_export:hover { background-color: #1e3d1e; }

/* Refresh button — blue */
QPushButton#btn_refresh {
    background-color: #1c2a3d;
    border-color: #58a6ff;
    color: #58a6ff;
}
QPushButton#btn_refresh:hover { background-color: #1c3350; }

/* ── Line Edit (search) ── */
QLineEdit {
    background-color: #161b22;
    color: #c9d1d9;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 5px 10px;
    selection-background-color: #1f6feb;
}
QLineEdit:focus { border-color: #58a6ff; }
QLineEdit::placeholder { color: #484f58; }

/* ── Table Widget ── */
QTableWidget {
    background-color: #0d1117;
    alternate-background-color: #161b22;
    color: #c9d1d9;
    gridline-color: #21262d;
    border: 1px solid #30363d;
    border-radius: 6px;
    selection-background-color: #1f6feb55;
    selection-color: #ffffff;
}
QTableWidget::item {
    padding: 4px 8px;
    border: none;
}
QTableWidget::item:selected {
    background-color: #1f6feb44;
    color: #ffffff;
}
QTableWidget::item:hover { background-color: #21262d; }

/* Header */
QHeaderView::section {
    background-color: #161b22;
    color: #8b949e;
    border: none;
    border-right: 1px solid #30363d;
    border-bottom: 1px solid #30363d;
    padding: 6px 8px;
    font-weight: 600;
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}
QHeaderView::section:hover {
    background-color: #21262d;
    color: #58a6ff;
}
QHeaderView::section:checked { color: #58a6ff; }

/* ── Scroll Bars ── */
QScrollBar:vertical {
    background: #0d1117;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #30363d;
    border-radius: 4px;
    min-height: 20px;
}
QScrollBar::handle:vertical:hover { background: #58a6ff; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }

QScrollBar:horizontal {
    background: #0d1117;
    height: 8px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal {
    background: #30363d;
    border-radius: 4px;
    min-width: 20px;
}
QScrollBar::handle:horizontal:hover { background: #58a6ff; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* ── Progress Bars (CPU / RAM gauges) ── */
QProgressBar {
    background-color: #21262d;
    border: 1px solid #30363d;
    border-radius: 4px;
    text-align: center;
    font-size: 11px;
    color: #c9d1d9;
    height: 14px;
}
QProgressBar::chunk {
    background-color: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #1f6feb, stop:1 #58a6ff
    );
    border-radius: 4px;
}
QProgressBar#bar_cpu::chunk {
    background-color: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #b91c1c, stop:0.5 #e3b341, stop:1 #3fb950
    );
}

/* ── Labels ── */
QLabel { color: #c9d1d9; background: transparent; }
QLabel#lbl_title {
    font-size: 18px;
    font-weight: 700;
    color: #58a6ff;
    letter-spacing: 1px;
}
QLabel#lbl_subtitle {
    font-size: 11px;
    color: #8b949e;
}
QLabel#lbl_admin_badge {
    background-color: #3d1f1f;
    color: #f85149;
    border: 1px solid #f85149;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: bold;
}
QLabel#lbl_user_badge {
    background-color: #1a2e1a;
    color: #3fb950;
    border: 1px solid #3fb950;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
}

/* ── Combo Box ── */
QComboBox {
    background-color: #161b22;
    color: #c9d1d9;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 4px 8px;
}
QComboBox:hover { border-color: #58a6ff; }
QComboBox::drop-down { border: none; }
QComboBox QAbstractItemView {
    background-color: #161b22;
    color: #c9d1d9;
    selection-background-color: #1f6feb;
    border: 1px solid #30363d;
}

/* ── Group Box ── */
QGroupBox {
    border: 1px solid #30363d;
    border-radius: 6px;
    margin-top: 10px;
    padding-top: 8px;
    color: #8b949e;
    font-size: 11px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #58a6ff;
}

/* ── Dialog ── */
QDialog {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 8px;
}

/* ── Splitter ── */
QSplitter::handle { background-color: #30363d; }
QSplitter::handle:horizontal { width: 1px; }
QSplitter::handle:vertical { height: 1px; }
"""

# Row background colours for process states
ROW_COLORS = {
    "zombie":   "#3d1f1f",   # dark red
    "high_cpu": "#2e2a00",   # dark amber
    "med_cpu":  "#1a2200",   # dark yellow-green
    "running":  "#0f2a0f",   # dark green tint
    "default":  "",          # transparent
}

# Foreground colours
FG_COLORS = {
    "zombie":   "#f85149",
    "high_cpu": "#e3b341",
    "running":  "#3fb950",
    "sleeping": "#58a6ff",
    "stopped":  "#d2a8ff",
    "default":  "#c9d1d9",
}
