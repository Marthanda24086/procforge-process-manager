"""
main_window.py
==============
Main PyQt6 window for the Next-Generation Process Manager.

Layout:
  ┌─ Header bar ──────────────────────────────────────────────┐
  │  [⚡ processkiller]  [● ROOT / ○ User]   CPU ▓▓▓▓░ 32%  RAM ▓░ │
  ├─ Toolbar ─────────────────────────────────────────────────┤
  │  [Kill] [Force Kill] [Export CSV] [Refresh]  🔍 [Search]  │
  ├─ Process Table ───────────────────────────────────────────┤
  │  PID  Name  CPU%  MEM%  RSS  Threads  State  User  Cmd   │
  │  ...                                                      │
  ├─ Status bar ──────────────────────────────────────────────┤
  │  1234 processes | Last refresh: 18:30:01 | Sort: CPU      │
  └───────────────────────────────────────────────────────────┘

Author : Senior OS Engineer
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import List, Optional, Dict

from PyQt6.QtWidgets import (
    QDialog, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem, QHeaderView,
    QLineEdit, QPushButton, QLabel, QProgressBar,
    QFileDialog, QMessageBox, QAbstractItemView,
    QFrame, QSizePolicy, QComboBox, QToolBar, QStatusBar,
    QMenuBar, QMenu
)
from PyQt6.QtCore import (
    Qt, QTimer, QSortFilterProxyModel, pyqtSlot,
    QSize, QThread
)
from PyQt6.QtGui import (
    QColor, QFont, QAction, QKeySequence, QIcon,
    QBrush
)

from process_engine import ProcessInfo, SystemSummary
from process_killer import (
    kill_process, force_kill_process, is_admin,
    is_critical_process, KillResult
)
from worker import ProcessWorker
from logger import ActionLogger, export_to_csv
from dialogs import (
    ConfirmKillDialog, ProcessDetailDialog,
    CriticalWarning, AboutDialog
)
from styles import ROW_COLORS, FG_COLORS


# ─────────────────────────────────────────────────────────────────
# Table column definitions
# ─────────────────────────────────────────────────────────────────
COLUMNS = [
    ("PID",      55,  Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Name",    160,  Qt.AlignmentFlag.AlignLeft  | Qt.AlignmentFlag.AlignVCenter),
    ("CPU %",    70,  Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Mem %",    70,  Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("RSS",      80,  Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Threads",  60,  Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("State",    90,  Qt.AlignmentFlag.AlignLeft  | Qt.AlignmentFlag.AlignVCenter),
    ("User",     90,  Qt.AlignmentFlag.AlignLeft  | Qt.AlignmentFlag.AlignVCenter),
    ("Command", 260,  Qt.AlignmentFlag.AlignLeft  | Qt.AlignmentFlag.AlignVCenter),
]

COL_PID     = 0
COL_NAME    = 1
COL_CPU     = 2
COL_MEM     = 3
COL_RSS     = 4
COL_THREADS = 5
COL_STATE   = 6
COL_USER    = 7
COL_CMD     = 8


class MainWindow(QMainWindow):
    """
    Main application window. Manages the UI, coordinates the
    background worker thread, and handles all user actions.
    """

    def __init__(self) -> None:
        super().__init__()
        self._processes: List[ProcessInfo] = []
        self._filtered:  List[ProcessInfo] = []
        self._summary:   Optional[SystemSummary] = None
        self._logger     = ActionLogger()
        self._admin      = is_admin()
        self._sort_col   = COL_CPU
        self._sort_asc   = False
        self._filter_text = ""

        self._setup_ui()
        self._setup_worker()
        self._setup_menu()

        # Log app start
        self._logger.log_event("START", f"processkiller GUI launched (admin={self._admin})")

    # ─────────────────────────────────────────────────────────────
    # UI construction
    # ─────────────────────────────────────────────────────────────

    def _setup_ui(self) -> None:
        self.setWindowTitle("⚡ processkiller — Next-Gen Process Manager")
        self.setMinimumSize(1100, 680)
        self.resize(1280, 780)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Header ──────────────────────────────────────────────
        root.addWidget(self._build_header())

        # ── Search / filter bar ─────────────────────────────────
        root.addWidget(self._build_filter_bar())

        # ── Action toolbar ──────────────────────────────────────
        root.addWidget(self._build_action_bar())

        # ── Process table ───────────────────────────────────────
        root.addWidget(self._build_table(), 1)

        # ── Status bar ──────────────────────────────────────────
        self._status_bar = QStatusBar()
        self._status_bar.showMessage("Loading processes…")
        self.setStatusBar(self._status_bar)

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("header")
        header.setStyleSheet(
            "#header { background: #161b22; border-bottom: 1px solid #30363d; }"
        )
        header.setFixedHeight(62)

        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 8, 16, 8)
        hl.setSpacing(14)

        # App title
        title = QLabel("⚡  processkiller")
        title.setObjectName("lbl_title")
        title.setStyleSheet(
            "font-size: 18px; font-weight: 700; color: #58a6ff; "
            "letter-spacing: 1px; background: transparent;"
        )
        hl.addWidget(title)

        # Privilege badge
        badge_text = "● ROOT" if self._admin else "○ User"
        badge_obj  = "lbl_admin_badge" if self._admin else "lbl_user_badge"
        badge = QLabel(badge_text)
        badge.setObjectName(badge_obj)
        hl.addWidget(badge)

        hl.addStretch()

        # CPU gauge
        cpu_wrap = QVBoxLayout()
        cpu_wrap.setSpacing(2)
        cpu_lbl = QLabel("CPU")
        cpu_lbl.setStyleSheet("color:#8b949e; font-size:10px; background:transparent;")
        self._bar_cpu = QProgressBar()
        self._bar_cpu.setObjectName("bar_cpu")
        self._bar_cpu.setRange(0, 100)
        self._bar_cpu.setValue(0)
        self._bar_cpu.setFixedWidth(130)
        self._bar_cpu.setFixedHeight(14)
        self._bar_cpu.setFormat("%v%")
        cpu_wrap.addWidget(cpu_lbl)
        cpu_wrap.addWidget(self._bar_cpu)
        hl.addLayout(cpu_wrap)

        # RAM gauge
        ram_wrap = QVBoxLayout()
        ram_wrap.setSpacing(2)
        ram_lbl = QLabel("RAM")
        ram_lbl.setStyleSheet("color:#8b949e; font-size:10px; background:transparent;")
        self._bar_ram = QProgressBar()
        self._bar_ram.setRange(0, 100)
        self._bar_ram.setValue(0)
        self._bar_ram.setFixedWidth(130)
        self._bar_ram.setFixedHeight(14)
        self._bar_ram.setFormat("%v%")
        ram_wrap.addWidget(ram_lbl)
        ram_wrap.addWidget(self._bar_ram)
        hl.addLayout(ram_wrap)

        return header

    def _build_filter_bar(self) -> QWidget:
        bar = QFrame()
        bar.setStyleSheet(
            "background: #0d1117; border-bottom: 1px solid #21262d;"
        )
        bar.setFixedHeight(46)
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(12, 6, 12, 6)
        hl.setSpacing(10)

        search_icon = QLabel("🔍")
        search_icon.setStyleSheet("background:transparent; color:#8b949e;")
        hl.addWidget(search_icon)

        self._search_box = QLineEdit()
        self._search_box.setPlaceholderText(
            "Filter by PID or process name…  (e.g. python, 1234)"
        )
        self._search_box.setFixedHeight(30)
        self._search_box.textChanged.connect(self._on_filter_changed)
        hl.addWidget(self._search_box, 1)

        # Sort selector
        sort_lbl = QLabel("Sort:")
        sort_lbl.setStyleSheet("color:#8b949e; background:transparent;")
        hl.addWidget(sort_lbl)

        self._sort_combo = QComboBox()
        self._sort_combo.addItems(["CPU%", "Mem%", "PID", "Name", "RSS"])
        self._sort_combo.setFixedWidth(90)
        self._sort_combo.currentIndexChanged.connect(self._on_sort_combo)
        hl.addWidget(self._sort_combo)

        # Interval selector
        int_lbl = QLabel("Refresh:")
        int_lbl.setStyleSheet("color:#8b949e; background:transparent;")
        hl.addWidget(int_lbl)

        self._interval_combo = QComboBox()
        self._interval_combo.addItems(["1s", "2s", "3s", "5s", "10s"])
        self._interval_combo.setCurrentIndex(1)
        self._interval_combo.setFixedWidth(70)
        self._interval_combo.currentIndexChanged.connect(self._on_interval_changed)
        hl.addWidget(self._interval_combo)

        return bar

    def _build_action_bar(self) -> QWidget:
        bar = QFrame()
        bar.setStyleSheet(
            "background: #161b22; border-bottom: 1px solid #30363d;"
        )
        bar.setFixedHeight(46)
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(12, 6, 12, 6)
        hl.setSpacing(8)

        def btn(text, obj_name, tooltip, handler):
            b = QPushButton(text)
            b.setObjectName(obj_name)
            b.setToolTip(tooltip)
            b.setFixedHeight(30)
            b.clicked.connect(handler)
            return b

        self._btn_kill = btn(
            "⊘  Kill (SIGTERM)", "btn_kill",
            "Send SIGTERM to selected process(es)",
            self._on_kill
        )
        self._btn_force = btn(
            "✖  Force Kill (SIGKILL)", "btn_force_kill",
            "Send SIGKILL — immediate, unblockable",
            self._on_force_kill
        )
        self._btn_export = btn(
            "📥  Export CSV", "btn_export",
            "Export current process list to CSV",
            self._on_export_csv
        )
        self._btn_refresh = btn(
            "↺  Refresh", "btn_refresh",
            "Force an immediate refresh",
            self._on_force_refresh
        )

        for b in [self._btn_kill, self._btn_force,
                  self._btn_export, self._btn_refresh]:
            hl.addWidget(b)

        hl.addStretch()

        # Process counter
        self._lbl_count = QLabel("0 processes")
        self._lbl_count.setStyleSheet(
            "color:#8b949e; font-size:12px; background:transparent;"
        )
        hl.addWidget(self._lbl_count)

        return bar

    def _build_table(self) -> QTableWidget:
        tbl = QTableWidget(0, len(COLUMNS))
        tbl.setObjectName("process_table")
        tbl.setAlternatingRowColors(True)
        tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tbl.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        tbl.verticalHeader().setVisible(False)
        tbl.setShowGrid(True)
        tbl.setSortingEnabled(False)   # We sort manually for type-correctness
        tbl.setWordWrap(False)

        # Column headers + widths
        for i, (label, width, _) in enumerate(COLUMNS):
            tbl.setHorizontalHeaderItem(i, QTableWidgetItem(label))
            tbl.setColumnWidth(i, width)

        # Stretch last column
        tbl.horizontalHeader().setStretchLastSection(True)
        tbl.horizontalHeader().setSectionResizeMode(
            COL_CMD, QHeaderView.ResizeMode.Stretch
        )

        # Double-click → detail dialog
        tbl.doubleClicked.connect(self._on_row_double_click)

        # Header click → sort
        tbl.horizontalHeader().sectionClicked.connect(self._on_header_click)

        # Row height
        tbl.verticalHeader().setDefaultSectionSize(26)

        self._table = tbl
        return tbl

    def _setup_menu(self) -> None:
        mb = self.menuBar()

        # File
        file_menu = mb.addMenu("File")
        act_export = QAction("Export CSV…", self)
        act_export.setShortcut(QKeySequence("Ctrl+S"))
        act_export.triggered.connect(self._on_export_csv)
        file_menu.addAction(act_export)
        file_menu.addSeparator()
        act_quit = QAction("Quit", self)
        act_quit.setShortcut(QKeySequence("Ctrl+Q"))
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        # Process
        proc_menu = mb.addMenu("Process")
        act_kill = QAction("Kill (SIGTERM)", self)
        act_kill.setShortcut(QKeySequence("Del"))
        act_kill.triggered.connect(self._on_kill)
        proc_menu.addAction(act_kill)

        act_force = QAction("Force Kill (SIGKILL)", self)
        act_force.setShortcut(QKeySequence("Shift+Del"))
        act_force.triggered.connect(self._on_force_kill)
        proc_menu.addAction(act_force)

        proc_menu.addSeparator()
        act_detail = QAction("Process Detail…", self)
        act_detail.setShortcut(QKeySequence("Return"))
        act_detail.triggered.connect(self._on_show_detail)
        proc_menu.addAction(act_detail)

        # View
        view_menu = mb.addMenu("View")
        act_refresh = QAction("Force Refresh", self)
        act_refresh.setShortcut(QKeySequence("F5"))
        act_refresh.triggered.connect(self._on_force_refresh)
        view_menu.addAction(act_refresh)

        # Help
        help_menu = mb.addMenu("Help")
        act_about = QAction("About processkiller", self)
        act_about.triggered.connect(lambda: AboutDialog(self).exec())
        help_menu.addAction(act_about)

    # ─────────────────────────────────────────────────────────────
    # Worker setup
    # ─────────────────────────────────────────────────────────────

    def _setup_worker(self) -> None:
        self._worker = ProcessWorker(interval=2.0)
        self._worker.data_ready.connect(self._on_data_ready)
        self._worker.error_occurred.connect(self._on_worker_error)
        self._worker.start()

    # ─────────────────────────────────────────────────────────────
    # Data update slot (called from worker thread via signal)
    # ─────────────────────────────────────────────────────────────

    @pyqtSlot(list, object)
    def _on_data_ready(self, processes: List[ProcessInfo],
                       summary: SystemSummary) -> None:
        self._processes = processes
        self._summary   = summary
        self._apply_filter_and_sort()
        self._refresh_table()
        self._refresh_gauges(summary)
        self._update_status()

    def _apply_filter_and_sort(self) -> None:
        """Filter and sort self._processes → self._filtered."""
        txt = self._filter_text.lower().strip()
        if txt:
            self._filtered = [
                p for p in self._processes
                if txt in p.name.lower()
                or txt in str(p.pid)
                or txt in p.username.lower()
            ]
        else:
            self._filtered = list(self._processes)

        # Sort
        col = self._sort_col
        rev = not self._sort_asc

        key_fns = {
            COL_PID:     lambda p: p.pid,
            COL_NAME:    lambda p: p.name.lower(),
            COL_CPU:     lambda p: p.cpu_percent,
            COL_MEM:     lambda p: p.mem_percent,
            COL_RSS:     lambda p: p.mem_rss_kb,
            COL_THREADS: lambda p: p.num_threads,
            COL_STATE:   lambda p: p.state,
            COL_USER:    lambda p: p.username,
        }
        key_fn = key_fns.get(col, lambda p: p.cpu_percent)
        self._filtered.sort(key=key_fn, reverse=rev)

    def _refresh_table(self) -> None:
        """Populate table rows from self._filtered — minimal redraw."""
        procs  = self._filtered
        n_rows = len(procs)

        # Block signals to avoid spurious events during update
        self._table.blockSignals(True)
        self._table.setRowCount(n_rows)

        for row, p in enumerate(procs):
            self._set_row(row, p)

        self._table.blockSignals(False)

    def _set_row(self, row: int, p: ProcessInfo) -> None:
        """Write one process row into the table."""
        rss_mb = p.mem_rss_kb / 1024.0

        values = [
            str(p.pid),
            p.name,
            f"{p.cpu_percent:.1f}",
            f"{p.mem_percent:.1f}",
            f"{rss_mb:.1f} MB",
            str(p.num_threads),
            p.state,
            p.username,
            (p.cmdline[:120] if p.cmdline else p.name),
        ]
        alignments = [align for _, _, align in COLUMNS]

        # Determine row background
        bg_color = self._row_bg(p)
        fg_color = self._row_fg(p)

        for col, (val, align) in enumerate(zip(values, alignments)):
            item = self._table.item(row, col)
            if item is None:
                item = QTableWidgetItem()
                self._table.setItem(row, col, item)

            item.setText(val)
            item.setTextAlignment(align)

            if bg_color:
                item.setBackground(QBrush(QColor(bg_color)))
            else:
                item.setBackground(QBrush())   # clear

            # Foreground — CPU column gets special color
            if col == COL_CPU:
                item.setForeground(QBrush(QColor(self._cpu_fg(p.cpu_percent))))
            elif fg_color:
                item.setForeground(QBrush(QColor(fg_color)))
            else:
                item.setForeground(QBrush(QColor("#c9d1d9")))

            # Store PID in hidden data for retrieval
            if col == COL_PID:
                item.setData(Qt.ItemDataRole.UserRole, p.pid)

    @staticmethod
    def _row_bg(p: ProcessInfo) -> str:
        if p.is_zombie:        return ROW_COLORS["zombie"]
        if p.cpu_percent >= 50: return ROW_COLORS["high_cpu"]
        if p.cpu_percent >= 10: return ROW_COLORS["med_cpu"]
        return ROW_COLORS["default"]

    @staticmethod
    def _row_fg(p: ProcessInfo) -> str:
        if p.is_zombie:     return FG_COLORS["zombie"]
        if p.is_running:    return FG_COLORS["running"]
        return FG_COLORS["default"]

    @staticmethod
    def _cpu_fg(cpu: float) -> str:
        if cpu >= 50: return "#f85149"
        if cpu >= 10: return "#e3b341"
        return "#3fb950"

    def _refresh_gauges(self, summary: SystemSummary) -> None:
        cpu = int(min(summary.total_cpu_pct, 100))
        ram = int(min(summary.mem_percent, 100))
        self._bar_cpu.setValue(cpu)
        self._bar_ram.setValue(ram)

        # Colour the CPU bar dynamically
        if cpu >= 80:
            chunk_color = "#f85149"
        elif cpu >= 50:
            chunk_color = "#e3b341"
        else:
            chunk_color = "#3fb950"
        self._bar_cpu.setStyleSheet(
            f"QProgressBar::chunk {{ background: {chunk_color}; border-radius:4px; }}"
        )

    def _update_status(self) -> None:
        now  = datetime.now().strftime("%H:%M:%S")
        total = len(self._processes)
        shown = len(self._filtered)

        s = self._summary
        extra = ""
        if s:
            extra = (
                f"  |  Running: {s.running}  "
                f"Sleeping: {s.sleeping}  "
                f"Zombies: {s.zombie}"
            )

        msg = (
            f"Processes: {shown}/{total}  "
            f"|  Last refresh: {now}{extra}"
        )
        self._status_bar.showMessage(msg)
        self._lbl_count.setText(f"{shown} / {total} processes")

    # ─────────────────────────────────────────────────────────────
    # User action handlers
    # ─────────────────────────────────────────────────────────────

    def _get_selected_processes(self) -> List[ProcessInfo]:
        """Return ProcessInfo for all selected table rows."""
        rows = {idx.row() for idx in self._table.selectedIndexes()}
        result = []
        pid_map: Dict[int, ProcessInfo] = {p.pid: p for p in self._filtered}

        for row in rows:
            item = self._table.item(row, COL_PID)
            if item:
                pid = item.data(Qt.ItemDataRole.UserRole)
                if pid and pid in pid_map:
                    result.append(pid_map[pid])
        return result

    def _do_kill(self, force: bool) -> None:
        selected = self._get_selected_processes()
        if not selected:
            QMessageBox.information(self, "No Selection",
                                    "Please select one or more processes first.")
            return

        # Critical process guard
        for p in selected:
            if is_critical_process(p.pid, p.name):
                CriticalWarning(p.pid, p.name, self).exec()
                return

        # Confirmation dialog
        dlg = ConfirmKillDialog(selected, force, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        sig = 9 if force else 15  # SIGKILL=9, SIGTERM=15 (numeric — Windows compatible)
        results = []
        for p in selected:
            if force:
                status = force_kill_process(p.pid)
            else:
                status = kill_process(p.pid)

            results.append((p, status))
            sig_name = "SIGKILL" if force else "SIGTERM"
            self._logger.log_kill(
                p.pid, p.name, sig,
                status.message
            )

        # Show result summary
        ok  = [p for p, s in results if s.result == KillResult.SUCCESS]
        err = [(p, s) for p, s in results if s.result != KillResult.SUCCESS]

        if err:
            detail = "\n".join(f"• {s.message}" for _, s in err)
            QMessageBox.warning(
                self, "Kill Errors",
                f"{len(ok)} succeeded, {len(err)} failed:\n\n{detail}"
            )
        else:
            self._status_bar.showMessage(
                f"Sent {'SIGKILL' if force else 'SIGTERM'} "
                f"to {len(ok)} process(es) successfully.",
                3000
            )

    @pyqtSlot()
    def _on_kill(self)       -> None: self._do_kill(force=False)

    @pyqtSlot()
    def _on_force_kill(self) -> None: self._do_kill(force=True)

    @pyqtSlot()
    def _on_export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Process List", "processes.csv",
            "CSV Files (*.csv)"
        )
        if not path:
            return
        n = export_to_csv(self._filtered, path)
        if n >= 0:
            self._logger.log_event("EXPORT", f"CSV export: {n} rows → {path}")
            QMessageBox.information(
                self, "Export Complete",
                f"Exported {n} processes to:\n{path}"
            )
        else:
            QMessageBox.critical(self, "Export Failed",
                                 f"Could not write to:\n{path}")

    @pyqtSlot()
    def _on_force_refresh(self) -> None:
        """Restart worker for an immediate refresh cycle."""
        self._worker.stop()
        self._worker = ProcessWorker(interval=self._worker.interval)
        self._worker.data_ready.connect(self._on_data_ready)
        self._worker.error_occurred.connect(self._on_worker_error)
        self._worker.start()

    @pyqtSlot()
    def _on_show_detail(self) -> None:
        selected = self._get_selected_processes()
        if selected:
            ProcessDetailDialog(selected[0], self).exec()

    @pyqtSlot()
    def _on_row_double_click(self) -> None:
        self._on_show_detail()

    @pyqtSlot(str)
    def _on_filter_changed(self, text: str) -> None:
        self._filter_text = text
        self._apply_filter_and_sort()
        self._refresh_table()
        self._update_status()

    @pyqtSlot(int)
    def _on_header_click(self, col: int) -> None:
        if self._sort_col == col:
            self._sort_asc = not self._sort_asc
        else:
            self._sort_col = col
            self._sort_asc = False  # default descending for numbers
        self._apply_filter_and_sort()
        self._refresh_table()

    @pyqtSlot(int)
    def _on_sort_combo(self, idx: int) -> None:
        mapping = {0: COL_CPU, 1: COL_MEM, 2: COL_PID, 3: COL_NAME, 4: COL_RSS}
        self._sort_col = mapping.get(idx, COL_CPU)
        self._sort_asc = False
        self._apply_filter_and_sort()
        self._refresh_table()

    @pyqtSlot(int)
    def _on_interval_changed(self, idx: int) -> None:
        seconds = [1, 2, 3, 5, 10][idx]
        self._worker.set_interval(float(seconds))

    @pyqtSlot(str)
    def _on_worker_error(self, msg: str) -> None:
        self._status_bar.showMessage(f"Worker error: {msg}", 5000)

    # ─────────────────────────────────────────────────────────────
    # Window close
    # ─────────────────────────────────────────────────────────────

    def closeEvent(self, event) -> None:
        self._logger.log_event("STOP", "processkiller GUI closed")
        self._worker.stop()
        event.accept()


