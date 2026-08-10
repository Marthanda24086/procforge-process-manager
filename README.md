# ⚡ processkiller — Next-Generation Process Manager

> A fully modular, system-level process management tool with a **C CLI** (Linux/POSIX) and a **PyQt6 dark-mode GUI** (Windows + Linux).

---

## 📁 Project Structure

```
osproject/
├── cli/                       ← C CLI Application (Linux / WSL)
│   ├── main.c                 ← Entry point, argument parser, watch loop
│   ├── process_reader.c/.h    ← /proc parser + ps-aux fallback
│   ├── process_killer.c/.h    ← POSIX kill(2) signal dispatch
│   ├── utils.c/.h             ← ANSI table, sort, filter
│   └── Makefile
│
├── gui/                       ← PyQt6 GUI (Windows + Linux)
│   ├── main.py                ← Entry point
│   ├── process_engine.py      ← /proc parser + psutil fallback
│   ├── process_killer.py      ← os.kill() / psutil signal dispatch
│   ├── worker.py              ← QThread background refresh
│   ├── main_window.py         ← Main window, table, gauges
│   ├── dialogs.py             ← Kill confirm, detail, warning dialogs
│   ├── styles.py              ← Dark-mode QSS stylesheet
│   └── logger.py              ← process_log.txt + CSV export
│
├── requirements.txt
├── process_log.txt            ← Generated on first kill action
└── README.md
```

---

## 🖥️ GUI Application (PyQt6)

### Quick Start (Windows + Linux)

```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Launch GUI
python gui/main.py
```

### GUI Features

| Feature | Description |
|---|---|
| **Live Table** | PID, Name, CPU%, Mem%, RSS, Threads, State, User, Command |
| **Color Coding** | Red ≥50% CPU · Amber ≥10% · Green <10% · Purple = Zombie |
| **QThread Refresh** | Background worker — UI never freezes |
| **Live Filter** | Type PID or name in search box |
| **Column Sort** | Click any header — ascending/descending toggle |
| **Kill (SIGTERM)** | Select row(s) → Kill button → confirmation dialog |
| **Force Kill (SIGKILL)** | Immediate, unblockable termination |
| **Batch Kill** | Multi-select with Ctrl+Click / Shift+Click |
| **Critical Guard** | Blocks killing PID 1, kthreadd, system processes |
| **Admin Badge** | Shows ● ROOT or ○ User in header |
| **CPU/RAM Gauges** | Animated progress bars in header |
| **Export CSV** | File → Export CSV or toolbar button |
| **Log File** | Every kill logged to `process_log.txt` |
| **Process Detail** | Double-click any row for full process info |
| **Refresh Interval** | 1s / 2s / 3s / 5s / 10s selector |

### Keyboard Shortcuts

| Key | Action |
|---|---|
| `Del` | Kill selected (SIGTERM) |
| `Shift+Del` | Force kill (SIGKILL) |
| `Enter` | Show process detail |
| `F5` | Force refresh |
| `Ctrl+S` | Export CSV |
| `Ctrl+Q` | Quit |

---

## 💻 CLI Application (C — Linux / WSL)

### Build

```bash
cd cli/

# Release build
make

# Debug build (AddressSanitizer + debug symbols)
make debug

# Install to /usr/local/bin
sudo make install
```

### Usage

```bash
# List all processes (sorted by PID)
./processkiller --list

# Sort by CPU usage
./processkiller --list --sort cpu

# Sort by memory usage
./processkiller --list --sort mem

# Filter by name
./processkiller --list --filter python

# Show detailed info for one PID
./processkiller --info 1234

# Graceful kill (SIGTERM)
./processkiller --kill 1234

# Force kill (SIGKILL)
./processkiller --kill 1234 --force

# Batch kill (comma-separated PIDs)
./processkiller --kill 1234,5678,9999

# Live watch mode (like top) — Ctrl+C to exit
./processkiller --watch

# Watch sorted by CPU, refresh every 3 seconds
./processkiller --watch --sort cpu --interval 3

# Use ps-aux fallback instead of /proc
./processkiller --list --fallback

# Disable ANSI color
./processkiller --list --no-color
```

### Sample Output — `--list`

```
─────────────────────────────────────────────────────────────────────────────
PID     NAME                 CPU%     MEM%       RSS     THR STATE       USER
─────────────────────────────────────────────────────────────────────────────
  1     systemd              0.0      0.1     2.3 MiB    1   Sleeping    root
    956 NetworkManager       0.2      0.4     8.1 MiB    3   Sleeping    root
   1204 python3              48.2     2.1    42.0 MiB    1   Running     alice
   1208 firefox             12.5     8.3   166.0 MiB   32   Sleeping    alice
   1500 my_script            0.0     0.0    512 KiB     1   Zombie      alice   ← red
─────────────────────────────────────────────────────────────────────────────
Processes: 215  |  CPU: 61.0%  |  MEM: 218.4 MiB / 16.0 GiB (1.3%)
```

### Sample Output — `--kill`

```
Warning: not running as root. May get EPERM for system processes.
[OK]  PID 1234   → Sent SIGTERM
[ERR] PID 1      → Error: Permission denied (EPERM)

Result: 1/2 successful
```

---

## 🏗️ Architecture

```
        ┌─────────────────────────┐
        │   CLI / PyQt6 GUI       │
        └──────────┬──────────────┘
                   │
        ┌──────────▼──────────────┐
        │   Process Manager       │
        │   (Core Module)         │
        └──────────┬──────────────┘
                   │
   ┌───────────────┼─────────────────┐
   │                                 │
┌──▼──────────┐            ┌─────────▼────────┐
│ /proc Parser│            │  ps / psutil     │
│ (Approach A)│            │  (Approach B)    │
└─────────────┘            └──────────────────┘
                   │
        ┌──────────▼──────────────┐
        │  System Calls Layer     │
        │  kill() SIGTERM SIGKILL │
        └──────────┬──────────────┘
                   │
              ┌────▼────┐
              │  Kernel │
              └─────────┘
```

---

## 🧠 CPU % Calculation Algorithm

Unlike `ps` (which gives a lifetime average), processkiller computes **real-time CPU%** using two snapshots:

```
Snapshot 1: read /proc/[pid]/stat → (utime₁ + stime₁), read /proc/uptime → T₁
< wait interval >
Snapshot 2: read /proc/[pid]/stat → (utime₂ + stime₂), read /proc/uptime → T₂

delta_ticks = (utime₂ + stime₂) - (utime₁ + stime₁)   [in CLK_TCK units]
delta_time  = T₂ - T₁                                   [seconds]
cpu%        = 100 × (delta_ticks / CLK_TCK) / delta_time
```

This is exactly how `top` and `htop` compute CPU%, matching kernel semantics.

---

## ⚠️ Edge Cases Handled

| Edge Case | Handling |
|---|---|
| Process disappears mid-read | `parse_proc_stat()` returns -1, entry skipped |
| Zombie processes | Detected via state=Z, highlighted red, blocked from kill |
| EPERM on kill | Mapped to `KILL_ERR_PERMISSION`, shown to user |
| ESRCH (no process) | Mapped to `KILL_ERR_NO_PROCESS` |
| Killing PID 1 / kthreadd | Blocked by `is_critical_process()` guard |
| Killing ourselves | `pid == getpid()` check |
| Race condition (proc dies) | All file opens in try/except, gracefully skip |
| Invalid PID in --kill | `strtol` with end-pointer check, warning printed |
| Empty /proc/cmdline | Kernel threads → shown as `[processname]` |
| Non-root user | Warning shown; kill attempted, EPERM returned gracefully |

---

## 🔒 Security Notes

- **Privilege Escalation**: processkiller does NOT auto-escalate. Run with `sudo` for system processes.
- **Critical Process Guard**: PID 1, PID 2, kernel threads, and Windows system processes are blocked from kill actions.
- **SIGKILL Warning**: Force kill dialogs explicitly state the signal is unblockable.
- **Log Audit Trail**: All kill actions are logged to `process_log.txt` with timestamps.

---

## 🌍 Cross-Platform Notes

| Feature | Linux | Windows |
|---|---|---|
| Process backend | `/proc` + psutil fallback | psutil only |
| CPU% method | Two-snapshot /proc delta | psutil `cpu_percent()` |
| Kill signal | `os.kill(pid, SIGTERM/SIGKILL)` | `psutil.terminate()/kill()` |
| Admin detection | `geteuid() == 0` | `IsUserAnAdmin()` |
| C CLI | ✅ Native | ❌ Requires WSL |
| PyQt6 GUI | ✅ | ✅ |

---

## ⚡ Performance Notes

- **No excessive syscalls**: /proc files read once per PID per refresh cycle
- **Minimal redraws**: Table `blockSignals()` wraps all row updates
- **Snapshot caching**: CPU snapshots keyed by PID, old entries purged each cycle
- **Chunked sleep**: Worker sleeps in 100ms increments for responsive stop()
- **In-place filter**: Filter operates on already-fetched list, no re-reads

---

## 📊 Comparison with Standard Tools

| Feature | `ps` | `top` | `htop` | **processkiller** |
|---|---|---|---|---|
| Live refresh | ❌ | ✅ | ✅ | ✅ |
| Real CPU% | ❌ (avg) | ✅ | ✅ | ✅ |
| GUI | ❌ | ❌ | ❌ | ✅ |
| Color coding | ❌ | basic | ✅ | ✅ |
| Kill dialog | ❌ | basic | basic | ✅ |
| Batch kill | limited | ❌ | ✅ | ✅ |
| Critical guard | ❌ | ❌ | ❌ | ✅ |
| Log file | ❌ | ❌ | ❌ | ✅ |
| CSV export | ❌ | ❌ | ❌ | ✅ |
| Windows | ❌ | ❌ | ❌ | ✅ (GUI) |
