/**
 * process_reader.c
 * ================
 * Implementation of the Process Discovery Engine.
 *
 * Approach A: Direct /proc filesystem parsing (primary)
 * Approach B: `ps aux` popen() fallback
 *
 * CPU % Algorithm:
 *   Read (utime+stime) at t1 and t2, read /proc/uptime at both.
 *   cpu% = 100 * delta_ticks/CLK_TCK / delta_uptime * num_cpus
 *
 * Author  : Senior OS Engineer
 * Platform: Linux (POSIX)
 */

#define _GNU_SOURCE
#include "process_reader.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <dirent.h>
#include <unistd.h>
#include <pwd.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <time.h>

/* Clock ticks per second (typically 100 on Linux) */
static long g_clk_tck = 0;

/* Total RAM in kB — cached on first read */
static unsigned long g_total_mem_kb = 0;

/* Number of online CPUs — cached */
static int g_num_cpus = 0;

/* ─────────────────────────────────────────────────────────────────
 * Internal helpers
 * ───────────────────────────────────────────────────────────────── */

/** Return CLK_TCK, caching the result. */
static long clk_tck(void)
{
    if (g_clk_tck == 0)
        g_clk_tck = sysconf(_SC_CLK_TCK);
    if (g_clk_tck <= 0)
        g_clk_tck = 100; /* safe fallback */
    return g_clk_tck;
}

/** Return 1 if 'str' consists entirely of decimal digits. */
static int is_all_digits(const char *str)
{
    if (!str || !*str) return 0;
    for (; *str; str++)
        if (!isdigit((unsigned char)*str)) return 0;
    return 1;
}

/* ─────────────────────────────────────────────────────────────────
 * ProcessList management
 * ───────────────────────────────────────────────────────────────── */

ProcessList *alloc_process_list(int initial_capacity)
{
    ProcessList *list = malloc(sizeof(ProcessList));
    if (!list) return NULL;

    list->procs = malloc(sizeof(ProcessInfo) * initial_capacity);
    if (!list->procs) { free(list); return NULL; }

    list->count    = 0;
    list->capacity = initial_capacity;
    return list;
}

void free_process_list(ProcessList *list)
{
    if (!list) return;
    free(list->procs);
    free(list);
}

/** Grow ProcessList capacity if needed. */
static int ensure_capacity(ProcessList *list)
{
    if (list->count < list->capacity) return 0;

    int new_cap = list->capacity * 2;
    ProcessInfo *tmp = realloc(list->procs, sizeof(ProcessInfo) * new_cap);
    if (!tmp) return -1;

    list->procs    = tmp;
    list->capacity = new_cap;
    return 0;
}

/* ─────────────────────────────────────────────────────────────────
 * get_all_pids — scan /proc for numeric directories
 * ───────────────────────────────────────────────────────────────── */

int get_all_pids(pid_t **pids_out)
{
    DIR *dir = opendir(PROC_PATH);
    if (!dir) return -1;

    /* Initial allocation */
    int capacity = 512;
    pid_t *pids  = malloc(sizeof(pid_t) * capacity);
    if (!pids) { closedir(dir); return -1; }

    int count = 0;
    struct dirent *entry;

    while ((entry = readdir(dir)) != NULL) {
        if (!is_all_digits(entry->d_name)) continue;

        if (count >= capacity) {
            capacity *= 2;
            pid_t *tmp = realloc(pids, sizeof(pid_t) * capacity);
            if (!tmp) { free(pids); closedir(dir); return -1; }
            pids = tmp;
        }
        pids[count++] = (pid_t)atoi(entry->d_name);
    }

    closedir(dir);
    *pids_out = pids;
    return count;
}

/* ─────────────────────────────────────────────────────────────────
 * get_uptime — read /proc/uptime
 * ───────────────────────────────────────────────────────────────── */

double get_uptime(void)
{
    FILE *fp = fopen("/proc/uptime", "r");
    if (!fp) return -1.0;

    double uptime = 0.0;
    /* /proc/uptime: "uptime_seconds idle_seconds" */
    fscanf(fp, "%lf", &uptime);
    fclose(fp);
    return uptime;
}

/* ─────────────────────────────────────────────────────────────────
 * get_total_memory_kb — read /proc/meminfo
 * ───────────────────────────────────────────────────────────────── */

unsigned long get_total_memory_kb(void)
{
    if (g_total_mem_kb) return g_total_mem_kb;

    FILE *fp = fopen("/proc/meminfo", "r");
    if (!fp) return 0;

    char line[128];
    while (fgets(line, sizeof(line), fp)) {
        if (strncmp(line, "MemTotal:", 9) == 0) {
            sscanf(line + 9, " %lu", &g_total_mem_kb);
            break;
        }
    }
    fclose(fp);
    return g_total_mem_kb;
}

/* ─────────────────────────────────────────────────────────────────
 * get_num_cpus — sysconf
 * ───────────────────────────────────────────────────────────────── */

int get_num_cpus(void)
{
    if (g_num_cpus > 0) return g_num_cpus;
    g_num_cpus = (int)sysconf(_SC_NPROCESSORS_ONLN);
    if (g_num_cpus <= 0) g_num_cpus = 1;
    return g_num_cpus;
}

/* ─────────────────────────────────────────────────────────────────
 * uid_to_username
 * ───────────────────────────────────────────────────────────────── */

void uid_to_username(uid_t uid, char *buf, size_t buf_len)
{
    struct passwd *pw = getpwuid(uid);
    if (pw)
        snprintf(buf, buf_len, "%s", pw->pw_name);
    else
        snprintf(buf, buf_len, "%u", uid);
}

/* ─────────────────────────────────────────────────────────────────
 * state_to_string
 * ───────────────────────────────────────────────────────────────── */

const char *state_to_string(char state_char)
{
    switch (state_char) {
        case 'R': return "Running";
        case 'S': return "Sleeping";
        case 'D': return "Disk Sleep";
        case 'Z': return "Zombie";
        case 'T': return "Stopped";
        case 't': return "Tracing";
        case 'X': return "Dead";
        case 'I': return "Idle";
        default:  return "Unknown";
    }
}

/* ─────────────────────────────────────────────────────────────────
 * parse_proc_stat
 * ───────────────────────────────────────────────────────────────────
 * /proc/[pid]/stat fields (space-separated, comm wrapped in parens):
 * (1)pid (2)comm (3)state (4)ppid (5)pgrp (6)session (7)tty_nr
 * (8)tpgid (9)flags (10)minflt (11)cminflt (12)majflt (13)cmajflt
 * (14)utime (15)stime (16)cutime (17)cstime (18)priority (19)nice
 * (20)num_threads (21)itrealvalue (22)starttime ...
 * ───────────────────────────────────────────────────────────────── */

int parse_proc_stat(pid_t pid, ProcessInfo *info)
{
    char path[64];
    snprintf(path, sizeof(path), "/proc/%d/stat", pid);

    FILE *fp = fopen(path, "r");
    if (!fp) return -1;

    /* Read entire line — comm field may contain spaces but is wrapped in () */
    char line[1024];
    if (!fgets(line, sizeof(line), fp)) { fclose(fp); return -1; }
    fclose(fp);

    /* Find the last ')' — comm field ends there */
    char *comm_end = strrchr(line, ')');
    if (!comm_end) return -1;

    /* Extract comm (between first '(' and last ')') */
    char *comm_start = strchr(line, '(');
    if (!comm_start || comm_start >= comm_end) return -1;

    size_t comm_len = (size_t)(comm_end - comm_start - 1);
    if (comm_len >= MAX_NAME_LEN) comm_len = MAX_NAME_LEN - 1;
    strncpy(info->name, comm_start + 1, comm_len);
    info->name[comm_len] = '\0';

    /* Parse fields after ')': state ppid pgrp ... */
    char state;
    int  ppid;
    unsigned long utime, stime, cutime_u, cstime_u, starttime;
    long priority, nice, num_threads;

    int scanned = sscanf(comm_end + 2,           /* skip ') ' */
        "%c %d %*d %*d %*d %*d %*u %*u %*u %*u %*u "
        "%lu %lu %lu %lu "    /* utime stime cutime cstime */
        "%ld %ld %ld "        /* priority nice num_threads */
        "%*d %lu",            /* itrealvalue starttime */
        &state, &ppid,
        &utime, &stime, (unsigned long*)&cutime_u, (unsigned long*)&cstime_u,
        &priority, &nice, &num_threads,
        &starttime);

    if (scanned < 10) return -1;

    info->pid         = pid;
    info->ppid        = (pid_t)ppid;
    info->state_char  = state;
    snprintf(info->state_str, sizeof(info->state_str),
             "%s", state_to_string(state));
    info->utime       = utime;
    info->stime       = stime;
    info->cutime      = (unsigned long)cutime_u;
    info->cstime      = (unsigned long)cstime_u;
    info->starttime   = starttime;
    info->priority    = priority;
    info->nice        = nice;
    info->num_threads = num_threads;

    return 0;
}

/* ─────────────────────────────────────────────────────────────────
 * parse_proc_status
 * ───────────────────────────────────────────────────────────────────
 * Reads /proc/[pid]/status for memory and UID.
 * ───────────────────────────────────────────────────────────────── */

int parse_proc_status(pid_t pid, ProcessInfo *info)
{
    char path[64];
    snprintf(path, sizeof(path), "/proc/%d/status", pid);

    FILE *fp = fopen(path, "r");
    if (!fp) return -1;

    char line[256];
    unsigned long total_mem = get_total_memory_kb();
    uid_t uid = 0;
    int   got_uid = 0;

    while (fgets(line, sizeof(line), fp)) {
        if (strncmp(line, "VmRSS:", 6) == 0) {
            sscanf(line + 6, " %lu", &info->vm_rss);
        } else if (strncmp(line, "VmSize:", 7) == 0) {
            sscanf(line + 7, " %lu", &info->vm_size);
        } else if (strncmp(line, "VmPeak:", 7) == 0) {
            sscanf(line + 7, " %lu", &info->vm_peak);
        } else if (strncmp(line, "Uid:", 4) == 0) {
            /* Uid: real effective saved fs */
            sscanf(line + 4, " %u", &uid);
            got_uid = 1;
        }
    }
    fclose(fp);

    if (got_uid)
        uid_to_username(uid, info->user, sizeof(info->user));

    /* Calculate memory % */
    if (total_mem > 0)
        info->mem_percent = (double)info->vm_rss * 100.0 / total_mem;
    else
        info->mem_percent = 0.0;

    return 0;
}

/* ─────────────────────────────────────────────────────────────────
 * parse_proc_cmdline
 * ───────────────────────────────────────────────────────────────────
 * Arguments separated by NUL bytes; replace NUL with space.
 * ───────────────────────────────────────────────────────────────── */

int parse_proc_cmdline(pid_t pid, ProcessInfo *info)
{
    char path[64];
    snprintf(path, sizeof(path), "/proc/%d/cmdline", pid);

    int fd = open(path, O_RDONLY);
    if (fd < 0) return -1;

    ssize_t n = read(fd, info->cmdline, MAX_CMDLINE_LEN - 1);
    close(fd);

    if (n <= 0) {
        /* Kernel thread — no cmdline */
        snprintf(info->cmdline, MAX_CMDLINE_LEN, "[%s]", info->name);
        return 0;
    }

    info->cmdline[n] = '\0';

    /* Replace NUL separators with spaces for readability */
    for (ssize_t i = 0; i < n - 1; i++)
        if (info->cmdline[i] == '\0')
            info->cmdline[i] = ' ';

    return 0;
}

/* ─────────────────────────────────────────────────────────────────
 * calculate_cpu_percent
 * ───────────────────────────────────────────────────────────────────
 * Uses two snapshots (prev and current) to compute accurate CPU%.
 * Call once to initialise snap_prev, then call again after an interval.
 *
 * Formula:
 *   delta_proc  = (utime + stime)[now] - (utime + stime)[prev]  (ticks)
 *   delta_time  = uptime[now] - uptime[prev]                     (seconds)
 *   cpu%        = 100 * (delta_proc / CLK_TCK) / delta_time * num_cpus
 * ───────────────────────────────────────────────────────────────── */

double calculate_cpu_percent(pid_t pid, CpuSnapshot *snap, int num_cpus)
{
    /* Read current stat */
    ProcessInfo tmp;
    memset(&tmp, 0, sizeof(tmp));
    if (parse_proc_stat(pid, &tmp) < 0) return 0.0;

    unsigned long cur_ticks  = tmp.utime + tmp.stime;
    double        cur_uptime = get_uptime();

    if (cur_uptime < 0) return 0.0;

    /* If no previous snapshot, initialise and return 0 */
    if (snap->pid == 0) {
        snap->pid         = pid;
        snap->total_ticks = cur_ticks;
        snap->uptime      = cur_uptime;
        return 0.0;
    }

    double delta_ticks  = (double)(cur_ticks - snap->total_ticks);
    double delta_uptime = cur_uptime - snap->uptime;

    /* Update snapshot */
    snap->total_ticks = cur_ticks;
    snap->uptime      = cur_uptime;

    if (delta_uptime <= 0.0) return 0.0;

    double cpu = 100.0 * (delta_ticks / (double)clk_tck()) / delta_uptime;
    /* Cap at 100% per core * num_cores */
    if (cpu < 0.0)                       cpu = 0.0;
    if (cpu > 100.0 * num_cpus)          cpu = 100.0 * num_cpus;
    return cpu;
}

/* ─────────────────────────────────────────────────────────────────
 * get_all_processes  — Approach A (primary)
 * ───────────────────────────────────────────────────────────────── */

int get_all_processes(ProcessList *list)
{
    if (!list) return -1;
    list->count = 0;

    pid_t *pids  = NULL;
    int    nPids = get_all_pids(&pids);
    if (nPids < 0) return -1;

    unsigned long total_mem = get_total_memory_kb();
    (void)total_mem; /* used inside parse_proc_status */

    for (int i = 0; i < nPids; i++) {
        if (ensure_capacity(list) < 0) break;

        ProcessInfo *info = &list->procs[list->count];
        memset(info, 0, sizeof(*info));

        /* Parse /proc/[pid]/stat — skip on failure (process may have died) */
        if (parse_proc_stat(pids[i], info) < 0) continue;

        /* Augment with status (memory, owner) — non-fatal if missing */
        parse_proc_status(pids[i], info);

        /* Augment with cmdline — non-fatal */
        parse_proc_cmdline(pids[i], info);

        list->count++;
    }

    free(pids);
    return 0;
}

/* ─────────────────────────────────────────────────────────────────
 * get_processes_via_ps  — Approach B (fallback)
 * ───────────────────────────────────────────────────────────────────
 * Parses `ps aux` output:
 * USER  PID  %CPU  %MEM  VSZ  RSS  TTY  STAT  START  TIME  COMMAND
 * ───────────────────────────────────────────────────────────────── */

int get_processes_via_ps(ProcessList *list)
{
    if (!list) return -1;
    list->count = 0;

    FILE *fp = popen("ps aux --no-headers 2>/dev/null", "r");
    if (!fp) return -1;

    char line[2048];
    /* Skip header line — ps aux --no-headers omits it */

    while (fgets(line, sizeof(line), fp)) {
        if (ensure_capacity(list) < 0) break;

        ProcessInfo *info = &list->procs[list->count];
        memset(info, 0, sizeof(*info));

        char stat_str[16];
        char tty[32];
        char start[32];
        char cpu_time[32];
        char rest[MAX_CMDLINE_LEN];

        /* Parse fixed fields */
        int scanned = sscanf(line,
            "%63s %d %lf %lf %lu %lu %31s %15s %31s %31s %2047[^\n]",
            info->user,
            &info->pid,
            &info->cpu_percent,
            &info->mem_percent,
            &info->vm_size,
            &info->vm_rss,
            tty, stat_str, start, cpu_time,
            rest);

        if (scanned < 10) continue;

        /* Extract name from command */
        char *cmd_start = rest;
        /* Skip leading spaces */
        while (*cmd_start == ' ') cmd_start++;

        /* Name = basename of first token */
        char tmp_cmd[MAX_CMDLINE_LEN];
        strncpy(tmp_cmd, cmd_start, sizeof(tmp_cmd) - 1);
        char *space = strchr(tmp_cmd, ' ');
        if (space) *space = '\0';

        char *slash = strrchr(tmp_cmd, '/');
        strncpy(info->name, slash ? slash + 1 : tmp_cmd, MAX_NAME_LEN - 1);

        strncpy(info->cmdline, cmd_start, MAX_CMDLINE_LEN - 1);

        /* Map STAT string to state_char */
        info->state_char = stat_str[0];
        snprintf(info->state_str, sizeof(info->state_str),
                 "%s", state_to_string(stat_str[0]));

        /* vm_size and vm_rss from ps are in kB */
        /* mem_percent already set */

        list->count++;
    }

    pclose(fp);
    return (list->count > 0) ? 0 : -1;
}
