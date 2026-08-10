"""
process_killer.py
=================
Signal dispatch layer — cross-platform process termination.

On Linux: uses os.kill() (wraps kill(2) syscall directly).
On Windows: uses psutil for terminate()/kill() equivalents.

Mirrors the C layer in process_killer.c.

Author : Senior OS Engineer
"""

from __future__ import annotations

import os
import signal as _signal
import platform
import ctypes
from dataclasses import dataclass
from enum import IntEnum
from typing import List, Tuple, Optional

# Cross-platform signal numbers
# signal.SIGKILL does NOT exist on Windows — use numeric literals.
SIGTERM: int = 15   # Graceful termination  (POSIX + Windows/psutil)
SIGKILL: int = 9    # Unconditional kill    (POSIX; mapped to TerminateProcess on Windows)

IS_LINUX   = platform.system() == "Linux"
IS_WINDOWS = platform.system() == "Windows"

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False


# ─────────────────────────────────────────────────────────────────
# Result codes (mirror C KillResult enum)
# ─────────────────────────────────────────────────────────────────

class KillResult(IntEnum):
    SUCCESS          =  0
    ERR_NO_PROCESS   = -1   # ESRCH
    ERR_PERMISSION   = -2   # EPERM
    ERR_INVALID_SIG  = -3   # EINVAL
    ERR_INVALID_PID  = -4
    ERR_UNKNOWN      = -5


@dataclass
class KillStatus:
    pid:     int
    result:  KillResult
    message: str


# ─────────────────────────────────────────────────────────────────
# Critical process PIDs / names
# ─────────────────────────────────────────────────────────────────

CRITICAL_PIDS   = {0, 1, 2, 3, 4}   # init, kthreadd, kernel threads
CRITICAL_NAMES  = {
    "systemd", "init", "kthreadd", "kernel", "kworker",
    "migration", "rcu_sched", "watchdog", "csrss.exe",
    "wininit.exe", "smss.exe", "lsass.exe", "services.exe",
    "svchost.exe", "dwm.exe",
}


# ─────────────────────────────────────────────────────────────────
# Privilege detection
# ─────────────────────────────────────────────────────────────────

def is_admin() -> bool:
    """Return True if the current process has admin/root privileges."""
    if IS_WINDOWS:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    else:
        return os.geteuid() == 0


def is_critical_process(pid: int, name: str = "") -> bool:
    """Return True if pid/name is considered system-critical."""
    if pid <= 0:
        return True
    if pid == os.getpid():
        return True      # ourselves
    if pid in CRITICAL_PIDS:
        return True
    if name.lower() in CRITICAL_NAMES:
        return True
    if IS_LINUX and 1 < pid <= 10:
        return True      # heuristic: very low PIDs = kernel threads
    return False


# ─────────────────────────────────────────────────────────────────
# Core signal dispatch
# ─────────────────────────────────────────────────────────────────

def send_signal(pid: int, sig: int) -> KillStatus:
    """
    Send signal 'sig' to process 'pid'.

    On Linux: uses os.kill(pid, sig) — direct syscall.
    On Windows: maps SIGTERM→terminate(), SIGKILL→kill().
    """
    if pid <= 0:
        return KillStatus(pid, KillResult.ERR_INVALID_PID,
                          f"Invalid PID: {pid}")

    if IS_WINDOWS:
        return _send_signal_windows(pid, sig)
    else:
        return _send_signal_posix(pid, sig)


def _send_signal_posix(pid: int, sig: int) -> KillStatus:
    """POSIX kill(2) wrapper — maps errno to KillResult."""
    try:
        os.kill(pid, sig)
        return KillStatus(pid, KillResult.SUCCESS,
                          f"Signal {sig} sent to PID {pid}")
    except ProcessLookupError:
        return KillStatus(pid, KillResult.ERR_NO_PROCESS,
                          f"PID {pid}: No such process (ESRCH)")
    except PermissionError:
        return KillStatus(pid, KillResult.ERR_PERMISSION,
                          f"PID {pid}: Permission denied (EPERM)")
    except OSError as e:
        if e.errno == 22:  # EINVAL
            return KillStatus(pid, KillResult.ERR_INVALID_SIG,
                              f"PID {pid}: Invalid signal {sig} (EINVAL)")
        return KillStatus(pid, KillResult.ERR_UNKNOWN,
                          f"PID {pid}: OS error — {e}")


def _send_signal_windows(pid: int, sig: int) -> KillStatus:
    """Windows process termination via psutil."""
    if not HAS_PSUTIL:
        return KillStatus(pid, KillResult.ERR_UNKNOWN,
                          "psutil not installed — cannot kill on Windows")
    try:
        proc = psutil.Process(pid)
        if sig == SIGKILL or sig == 9:
            proc.kill()      # TerminateProcess — unconditional
        else:
            proc.terminate() # CTRL_BREAK_EVENT equivalent
        return KillStatus(pid, KillResult.SUCCESS,
                          f"PID {pid}: Terminated")
    except psutil.NoSuchProcess:
        return KillStatus(pid, KillResult.ERR_NO_PROCESS,
                          f"PID {pid}: No such process")
    except psutil.AccessDenied:
        return KillStatus(pid, KillResult.ERR_PERMISSION,
                          f"PID {pid}: Access denied")
    except Exception as e:
        return KillStatus(pid, KillResult.ERR_UNKNOWN,
                          f"PID {pid}: {e}")


# ─────────────────────────────────────────────────────────────────
# High-level helpers
# ─────────────────────────────────────────────────────────────────

def kill_process(pid: int) -> KillStatus:
    """Graceful termination — SIGTERM (15)."""
    return send_signal(pid, SIGTERM)


def force_kill_process(pid: int) -> KillStatus:
    """Unconditional termination — SIGKILL (9)."""
    return send_signal(pid, SIGKILL)


def batch_kill(pids: List[int], force: bool = False) -> List[KillStatus]:
    """
    Send SIGTERM or SIGKILL to a list of PIDs.
    Returns a KillStatus for each PID.
    """
    sig = SIGKILL if force else SIGTERM
    return [send_signal(pid, sig) for pid in pids]
