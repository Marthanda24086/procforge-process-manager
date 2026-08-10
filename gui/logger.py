"""
logger.py
=========
Action logger — writes kill events to process_log.txt
and exports process lists to CSV.

Log format:
  [2024-04-24 18:30:01] KILL | PID=1234 | NAME=python | SIGNAL=SIGTERM | RESULT=Success

Author : Senior OS Engineer
"""

from __future__ import annotations

# Use numeric values — signal.SIGKILL does not exist on Windows
SIGTERM = 15
SIGKILL = 9

import csv
import os
from datetime import datetime
from pathlib import Path
from typing import List

from process_engine import ProcessInfo

# Log file lives alongside the gui/ directory
LOG_PATH = Path(__file__).parent.parent / "process_log.txt"


class ActionLogger:
    """Append-only logger for process management actions."""

    def __init__(self, log_path: Path = LOG_PATH) -> None:
        self.log_path = log_path
        self._ensure_file()

    def _ensure_file(self) -> None:
        """Create log file with header if it does not exist."""
        if not self.log_path.exists():
            with open(self.log_path, "w", encoding="utf-8") as fh:
                fh.write(
                    "# processkiller Action Log\n"
                    "# Format: [TIMESTAMP] ACTION | PID | NAME | SIGNAL | RESULT\n"
                    f"# Created: {datetime.now()}\n\n"
                )

    def log_kill(self, pid: int, name: str, sig: int, result: str) -> None:
        """Log a kill action."""
        sig_name = "SIGKILL" if sig == SIGKILL else "SIGTERM"
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = (
            f"[{ts}] KILL | PID={pid:<6} | NAME={name:<30} "
            f"| SIGNAL={sig_name:<8} | RESULT={result}\n"
        )
        self._append(line)

    def log_event(self, action: str, message: str) -> None:
        """Log a generic event (e.g., CSV export, app start)."""
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {action} | {message}\n"
        self._append(line)

    def _append(self, line: str) -> None:
        try:
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(line)
        except OSError as e:
            print(f"[logger] Warning: could not write log — {e}")


# ─────────────────────────────────────────────────────────────────
# CSV export
# ─────────────────────────────────────────────────────────────────

def export_to_csv(processes: List[ProcessInfo], filepath: str) -> int:
    """
    Write a list of ProcessInfo objects to a CSV file.
    Returns the number of rows written, or -1 on error.
    """
    fields = [
        "PID", "PPID", "Name", "State", "CPU%", "MEM%",
        "RSS_KB", "VSZ_KB", "Threads", "Priority", "Nice",
        "User", "Command"
    ]
    try:
        with open(filepath, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for p in processes:
                writer.writerow({
                    "PID":       p.pid,
                    "PPID":      p.ppid,
                    "Name":      p.name,
                    "State":     p.state,
                    "CPU%":      f"{p.cpu_percent:.2f}",
                    "MEM%":      f"{p.mem_percent:.2f}",
                    "RSS_KB":    p.mem_rss_kb,
                    "VSZ_KB":    p.mem_vsz_kb,
                    "Threads":   p.num_threads,
                    "Priority":  p.priority,
                    "Nice":      p.nice,
                    "User":      p.username,
                    "Command":   p.cmdline[:200],
                })
        return len(processes)
    except OSError as e:
        print(f"[export] Error: {e}")
        return -1
