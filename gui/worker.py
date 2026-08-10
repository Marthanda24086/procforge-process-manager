"""
worker.py — QThread background worker for process list refresh.
Author : Senior OS Engineer
"""

from __future__ import annotations
import time
from typing import List
from PyQt6.QtCore import QThread, pyqtSignal
from process_engine import ProcessEngine, ProcessInfo, SystemSummary


class ProcessWorker(QThread):
    """
    Background thread that periodically fetches the process list
    and emits results back to the main window via Qt signals.

    Signals:
        data_ready(processes, summary)  — emitted after each successful fetch
        error_occurred(message)         — emitted if fetch fails
    """
    data_ready     = pyqtSignal(list, object)   # List[ProcessInfo], SystemSummary
    error_occurred = pyqtSignal(str)
    DEFAULT_INTERVAL = 2.5

    def __init__(self, interval: float = DEFAULT_INTERVAL, parent=None) -> None:
        super().__init__(parent)
        self.interval = interval
        self._running = False
        self._engine  = ProcessEngine()

    def run(self) -> None:
        """Main thread loop — fetch → emit → sleep → repeat."""
        self._running = True
        while self._running:
            try:
                processes: List[ProcessInfo] = self._engine.get_all_processes()
                summary: SystemSummary       = self._engine.get_system_summary()
                summary.total_processes = len(processes)
                summary.running  = sum(1 for p in processes if p.state_char == "R")
                summary.sleeping = sum(1 for p in processes if p.state_char == "S")
                summary.zombie   = sum(1 for p in processes if p.state_char == "Z")
                self.data_ready.emit(processes, summary)
            except Exception as exc:
                self.error_occurred.emit(str(exc))

            # Sleep in small increments for responsive stop()
            deadline = time.monotonic() + self.interval
            while self._running and time.monotonic() < deadline:
                time.sleep(0.1)

    def stop(self) -> None:
        """Request the thread to stop and wait for it to finish."""
        self._running = False
        self.wait(5000)

    def set_interval(self, seconds: float) -> None:
        self.interval = max(0.5, seconds)
