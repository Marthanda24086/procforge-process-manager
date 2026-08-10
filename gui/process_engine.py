"""
process_engine.py
=================
Core Process Discovery Engine — cross-platform.

Approach A (Primary): Direct /proc filesystem parsing on Linux.
Approach B (Fallback): psutil — works on Linux, macOS, Windows.

CPU % Algorithm (accurate, not instantaneous):
  Two-snapshot delta:
    cpu% = 100 * (delta_proc_ticks / CLK_TCK) / delta_uptime * num_cpus

Author : Senior OS Engineer
"""

from __future__ import annotations

import os
import re
import time
import platform
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Tuple

# ─────────────────────────────────────────────────────────────────
# Platform detection
# ─────────────────────────────────────────────────────────────────
IS_LINUX   = platform.system() == "Linux"
IS_WINDOWS = platform.system() == "Windows"

# Try to import psutil (required for Windows; optional backup on Linux)
try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

CLK_TCK = os.sysconf("SC_CLK_TCK") if IS_LINUX else 100


# ─────────────────────────────────────────────────────────────────
# Data structures
# ─────────────────────────────────────────────────────────────────

@dataclass
class ProcessInfo:
    """Single-process snapshot."""
    pid:         int   = 0
    ppid:        int   = 0
    name:        str   = ""
    cmdline:     str   = ""
    username:    str   = ""
    state:       str   = ""          # Human-readable: Running, Sleeping, …
    state_char:  str   = "?"         # Raw char: R S D Z T X
    cpu_percent: float = 0.0
    mem_percent: float = 0.0
    mem_rss_kb:  int   = 0           # Resident Set Size (kB)
    mem_vsz_kb:  int   = 0           # Virtual memory size (kB)
    num_threads: int   = 1
    priority:    int   = 0
    nice:        int   = 0
    create_time: float = 0.0         # Unix timestamp

    @property
    def mem_rss_mb(self) -> float:
        return self.mem_rss_kb / 1024.0

    @property
    def is_zombie(self) -> bool:
        return self.state_char == "Z"

    @property
    def is_running(self) -> bool:
        return self.state_char == "R"


@dataclass
class SystemSummary:
    """System-wide resource snapshot."""
    total_processes: int   = 0
    running:         int   = 0
    sleeping:        int   = 0
    zombie:          int   = 0
    total_cpu_pct:   float = 0.0
    mem_used_kb:     int   = 0
    mem_total_kb:    int   = 0
    mem_percent:     float = 0.0
    swap_used_kb:    int   = 0
    swap_total_kb:   int   = 0
    uptime_seconds:  float = 0.0


# ─────────────────────────────────────────────────────────────────
# CPU snapshot store (for delta calculation)
# ─────────────────────────────────────────────────────────────────

@dataclass
class _CpuSnap:
    ticks:  int   = 0   # utime + stime at snapshot
    uptime: float = 0.0 # /proc/uptime at snapshot


class ProcessEngine:
    """
    Main process discovery engine.

    Usage:
        engine = ProcessEngine()
        processes = engine.get_all_processes()
        summary   = engine.get_system_summary()
    """

    def __init__(self) -> None:
        # Per-PID CPU snapshots for delta calculation
        self._cpu_snaps: Dict[int, _CpuSnap] = {}
        self._num_cpus: int = self._detect_cpus()
        self._total_mem_kb: int = self._detect_total_mem()

        # Select backend
        if IS_LINUX:
            self._backend = "proc"
        elif HAS_PSUTIL:
            self._backend = "psutil"
        else:
            raise RuntimeError(
                "No process backend available. "
                "Install psutil: pip install psutil"
            )

    # ─────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────

    def get_all_processes(self) -> List[ProcessInfo]:
        """Return a list of all live ProcessInfo objects."""
        if self._backend == "proc":
            try:
                return self._get_via_proc()
            except Exception:
                # Fall through to psutil if /proc parse fails
                if HAS_PSUTIL:
                    return self._get_via_psutil()
                return []
        else:
            return self._get_via_psutil()

    def get_system_summary(self) -> SystemSummary:
        """Return system-wide CPU, memory, and process-count summary."""
        s = SystemSummary()

        if IS_LINUX:
            try:
                s.uptime_seconds = self._read_uptime()
                self._fill_meminfo(s)
            except Exception:
                pass

        if HAS_PSUTIL:
            try:
                s.total_cpu_pct = psutil.cpu_percent(interval=None)
                vm = psutil.virtual_memory()
                s.mem_total_kb  = vm.total // 1024
                s.mem_used_kb   = vm.used  // 1024
                s.mem_percent   = vm.percent
                sw = psutil.swap_memory()
                s.swap_total_kb = sw.total // 1024
                s.swap_used_kb  = sw.used  // 1024
            except Exception:
                pass

        return s

    # ─────────────────────────────────────────────────────────────
    # Approach A — /proc parsing (Linux)
    # ─────────────────────────────────────────────────────────────

    def _get_via_proc(self) -> List[ProcessInfo]:
        results: List[ProcessInfo] = []
        proc_dir = "/proc"

        try:
            entries = os.listdir(proc_dir)
        except PermissionError:
            return results

        uptime = self._read_uptime()

        for entry in entries:
            if not entry.isdigit():
                continue
            pid = int(entry)
            info = self._parse_one_proc(pid, uptime)
            if info is not None:
                results.append(info)

        return results

    def _parse_one_proc(self, pid: int, uptime: float) -> Optional[ProcessInfo]:
        """Parse /proc/[pid]/stat + status + cmdline into a ProcessInfo."""
        info = ProcessInfo(pid=pid)

        # ── /proc/[pid]/stat ──────────────────────────────────────
        try:
            with open(f"/proc/{pid}/stat", "r") as fh:
                raw = fh.read()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            return None

        # comm is wrapped in parens and may contain spaces
        m = re.match(r"(\d+) \((.+)\) (.+)", raw)
        if not m:
            return None

        info.name      = m.group(2)
        rest           = m.group(3).split()

        if len(rest) < 20:
            return None

        state_char     = rest[0]
        info.state_char = state_char
        info.state      = self._state_str(state_char)
        info.ppid       = int(rest[1])

        # CPU ticks (indices relative to 'rest', which starts after state)
        # stat field 14=utime(idx12), 15=stime(idx13), 19=nice(idx17)
        # 20=num_threads(idx18), 22=starttime(idx20)
        try:
            utime       = int(rest[11])   # field 14
            stime       = int(rest[12])   # field 15
            info.priority = int(rest[15]) # field 18
            info.nice     = int(rest[16]) # field 19
            info.num_threads = int(rest[17]) # field 20
            starttime   = int(rest[19])   # field 22
        except (IndexError, ValueError):
            utime = stime = 0
            starttime = 0

        # Process start time as Unix timestamp
        if uptime > 0:
            info.create_time = time.time() - uptime + (starttime / CLK_TCK)

        # CPU % — two-snapshot delta
        info.cpu_percent = self._calc_cpu(pid, utime + stime, uptime)

        # ── /proc/[pid]/status ─────────────────────────────────────
        try:
            with open(f"/proc/{pid}/status", "r") as fh:
                for line in fh:
                    if line.startswith("VmRSS:"):
                        info.mem_rss_kb = int(line.split()[1])
                    elif line.startswith("VmSize:"):
                        info.mem_vsz_kb = int(line.split()[1])
                    elif line.startswith("Uid:"):
                        uid = int(line.split()[1])
                        info.username = self._uid_to_name(uid)
        except (FileNotFoundError, PermissionError, ValueError):
            pass

        if self._total_mem_kb > 0:
            info.mem_percent = info.mem_rss_kb * 100.0 / self._total_mem_kb

        # ── /proc/[pid]/cmdline ────────────────────────────────────
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as fh:
                raw_cmd = fh.read(2048)
            if raw_cmd:
                # NUL-separated argv → join with spaces
                info.cmdline = raw_cmd.replace(b"\x00", b" ").decode(
                    "utf-8", errors="replace").strip()
            else:
                info.cmdline = f"[{info.name}]"  # kernel thread
        except (FileNotFoundError, PermissionError):
            info.cmdline = f"[{info.name}]"

        return info

    # ─────────────────────────────────────────────────────────────
    # Approach B — psutil (Windows / macOS / fallback)
    # ─────────────────────────────────────────────────────────────

    def _get_via_psutil(self) -> List[ProcessInfo]:
        results: List[ProcessInfo] = []

        for proc in psutil.process_iter(attrs=[
            "pid", "ppid", "name", "cmdline", "username",
            "status", "cpu_percent", "memory_info",
            "memory_percent", "num_threads", "nice",
            "create_time",
        ]):
            try:
                d = proc.info
                info = ProcessInfo(
                    pid          = d["pid"],
                    ppid         = d["ppid"] or 0,
                    name         = d["name"] or "",
                    cmdline      = " ".join(d["cmdline"] or []),
                    username     = d["username"] or "",
                    state        = self._psutil_state(d["status"]),
                    state_char   = self._psutil_state_char(d["status"]),
                    cpu_percent  = (d["cpu_percent"] or 0.0) / max(1, self._num_cpus),
                    mem_percent  = d["memory_percent"] or 0.0,
                    mem_rss_kb   = (d["memory_info"].rss // 1024
                                    if d["memory_info"] else 0),
                    mem_vsz_kb   = (d["memory_info"].vms // 1024
                                    if d["memory_info"] else 0),
                    num_threads  = d["num_threads"] or 1,
                    nice         = d["nice"] or 0,
                    create_time  = d["create_time"] or 0.0,
                )
                results.append(info)
            except (psutil.NoSuchProcess, psutil.AccessDenied,
                    psutil.ZombieProcess):
                continue

        return results

    # ─────────────────────────────────────────────────────────────
    # CPU delta calculation
    # ─────────────────────────────────────────────────────────────

    def _calc_cpu(self, pid: int, cur_ticks: int, cur_uptime: float) -> float:
        """
        Calculate CPU% using two snapshots.
        First call initialises snapshot and returns 0.0.
        """
        if pid in self._cpu_snaps:
            prev = self._cpu_snaps[pid]
            delta_ticks  = cur_ticks  - prev.ticks
            delta_uptime = cur_uptime - prev.uptime

            if delta_uptime > 0 and delta_ticks >= 0:
                cpu = 100.0 * (delta_ticks / CLK_TCK) / delta_uptime
                cpu = cpu / max(1, self._num_cpus)
                cpu = min(cpu, 100.0)
                cpu = max(cpu, 0.0)
            else:
                cpu = 0.0
        else:
            cpu = 0.0

        # Update snapshot
        self._cpu_snaps[pid] = _CpuSnap(ticks=cur_ticks, uptime=cur_uptime)
        return cpu

    def clear_cpu_snapshots(self) -> None:
        """Purge stale snapshots (call after each full refresh cycle)."""
        self._cpu_snaps.clear()

    # ─────────────────────────────────────────────────────────────
    # System helpers
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def _read_uptime() -> float:
        try:
            with open("/proc/uptime") as fh:
                return float(fh.read().split()[0])
        except Exception:
            return 0.0

    def _fill_meminfo(self, s: SystemSummary) -> None:
        try:
            with open("/proc/meminfo") as fh:
                for line in fh:
                    if line.startswith("MemTotal:"):
                        s.mem_total_kb = int(line.split()[1])
                    elif line.startswith("MemAvailable:"):
                        avail = int(line.split()[1])
        except Exception:
            pass
        s.mem_used_kb  = s.mem_total_kb - avail if s.mem_total_kb else 0
        s.mem_percent  = (s.mem_used_kb * 100.0 / s.mem_total_kb
                          if s.mem_total_kb else 0.0)

    @staticmethod
    def _detect_cpus() -> int:
        try:
            return os.cpu_count() or 1
        except Exception:
            return 1

    @staticmethod
    def _detect_total_mem() -> int:
        if IS_LINUX:
            try:
                with open("/proc/meminfo") as fh:
                    for line in fh:
                        if line.startswith("MemTotal:"):
                            return int(line.split()[1])
            except Exception:
                pass
        if HAS_PSUTIL:
            try:
                return psutil.virtual_memory().total // 1024
            except Exception:
                pass
        return 0

    @staticmethod
    def _uid_to_name(uid: int) -> str:
        try:
            import pwd
            return pwd.getpwuid(uid).pw_name
        except Exception:
            return str(uid)

    @staticmethod
    def _state_str(char: str) -> str:
        return {
            "R": "Running",
            "S": "Sleeping",
            "D": "Disk Sleep",
            "Z": "Zombie",
            "T": "Stopped",
            "t": "Tracing",
            "X": "Dead",
            "I": "Idle",
        }.get(char, "Unknown")

    @staticmethod
    def _psutil_state(status: str) -> str:
        mapping = {
            "running":   "Running",
            "sleeping":  "Sleeping",
            "disk-sleep":"Disk Sleep",
            "stopped":   "Stopped",
            "tracing-stop":"Tracing",
            "zombie":    "Zombie",
            "dead":      "Dead",
            "idle":      "Idle",
        }
        return mapping.get(status or "", status or "Unknown")

    @staticmethod
    def _psutil_state_char(status: str) -> str:
        mapping = {
            "running":      "R",
            "sleeping":     "S",
            "disk-sleep":   "D",
            "stopped":      "T",
            "tracing-stop": "t",
            "zombie":       "Z",
            "dead":         "X",
            "idle":         "I",
        }
        return mapping.get(status or "", "?")
