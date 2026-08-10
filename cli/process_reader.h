/**
 * process_reader.h
 * ================
 * Declarations for the Process Discovery Engine.
 *
 * Supports two approaches:
 *   A) Direct /proc filesystem parsing (Linux-native, primary)
 *   B) `ps aux` parsing via popen()  (fallback / verification)
 *
 * Author  : Senior OS Engineer
 * Platform: Linux (POSIX)
 */

#ifndef PROCESS_READER_H
#define PROCESS_READER_H

#include <sys/types.h>
#include <stdint.h>

/* ─────────────────────────────────────────────
 * Constants
 * ───────────────────────────────────────────── */

#define MAX_PROCESSES   4096
#define MAX_NAME_LEN    256
#define MAX_CMDLINE_LEN 2048
#define MAX_USER_LEN    64
#define PROC_PATH       "/proc"

/* ─────────────────────────────────────────────
 * Process State Codes (from /proc/[pid]/stat)
 * R = Running, S = Sleeping (interruptible),
 * D = Disk sleep (uninterruptible), Z = Zombie,
 * T = Stopped, t = Tracing stop, X = Dead
 * ───────────────────────────────────────────── */
typedef enum {
    PROC_STATE_RUNNING  = 'R',
    PROC_STATE_SLEEPING = 'S',
    PROC_STATE_DISK     = 'D',
    PROC_STATE_ZOMBIE   = 'Z',
    PROC_STATE_STOPPED  = 'T',
    PROC_STATE_TRACING  = 't',
    PROC_STATE_DEAD     = 'X',
    PROC_STATE_UNKNOWN  = '?'
} ProcessState;

/* ─────────────────────────────────────────────
 * Core Process Information Structure
 * ───────────────────────────────────────────── */
typedef struct {
    pid_t  pid;                       /* Process ID                          */
    pid_t  ppid;                      /* Parent Process ID                   */
    char   name[MAX_NAME_LEN];        /* Process name (comm field)           */
    char   cmdline[MAX_CMDLINE_LEN];  /* Full command line                   */
    char   user[MAX_USER_LEN];        /* Owner username                      */
    char   state_char;                /* Raw state char: R/S/D/Z/T/X        */
    char   state_str[32];             /* Human-readable state string         */

    /* CPU accounting (raw ticks from /proc/[pid]/stat) */
    unsigned long utime;              /* User-mode CPU ticks                 */
    unsigned long stime;              /* Kernel-mode CPU ticks               */
    unsigned long cutime;             /* User-mode CPU ticks (children)      */
    unsigned long cstime;             /* Kernel-mode CPU ticks (children)    */
    unsigned long starttime;          /* Start time in ticks since boot      */

    /* Calculated CPU usage (requires two snapshots) */
    double cpu_percent;               /* CPU% since last measurement         */

    /* Memory (from /proc/[pid]/status, in kB) */
    unsigned long vm_rss;             /* Resident Set Size (physical RAM)    */
    unsigned long vm_size;            /* Virtual Memory Size                 */
    unsigned long vm_peak;            /* Peak virtual memory                 */
    double mem_percent;               /* Memory % of total RAM               */

    /* Scheduling / threading */
    long priority;                    /* Scheduling priority                 */
    long nice;                        /* Nice value                          */
    long num_threads;                 /* Number of threads                   */

    /* Timestamps */
    unsigned long uptime_ticks;       /* System uptime ticks at snapshot     */
} ProcessInfo;

/* ─────────────────────────────────────────────
 * Snapshot for CPU delta calculation
 * ───────────────────────────────────────────── */
typedef struct {
    pid_t         pid;
    unsigned long total_ticks;  /* utime + stime at snapshot time */
    double        uptime;       /* /proc/uptime at snapshot time  */
} CpuSnapshot;

/* ─────────────────────────────────────────────
 * Process List Container
 * ───────────────────────────────────────────── */
typedef struct {
    ProcessInfo *procs;   /* Heap-allocated array of ProcessInfo */
    int          count;   /* Number of valid entries             */
    int          capacity;
} ProcessList;

/* ─────────────────────────────────────────────
 * Function Declarations
 * ───────────────────────────────────────────── */

/**
 * Allocate and initialise a ProcessList.
 * Caller must call free_process_list() when done.
 */
ProcessList *alloc_process_list(int initial_capacity);

/** Free all memory held by a ProcessList. */
void free_process_list(ProcessList *list);

/**
 * Approach A — Primary
 * Scan /proc for all live PIDs and populate 'list'.
 * Returns 0 on success, -1 on failure.
 */
int get_all_processes(ProcessList *list);

/**
 * Parse /proc/[pid]/stat into a ProcessInfo.
 * Returns 0 on success, -1 if process vanished or unreadable.
 */
int parse_proc_stat(pid_t pid, ProcessInfo *info);

/**
 * Parse /proc/[pid]/status into a ProcessInfo (augments stat data).
 * Returns 0 on success, -1 on failure.
 */
int parse_proc_status(pid_t pid, ProcessInfo *info);

/**
 * Read /proc/[pid]/cmdline (NUL-separated argv) into info->cmdline.
 * Returns 0 on success, -1 on failure.
 */
int parse_proc_cmdline(pid_t pid, ProcessInfo *info);

/**
 * Get system uptime in seconds from /proc/uptime.
 * Returns uptime, or -1.0 on error.
 */
double get_uptime(void);

/**
 * Get total system RAM in kB from /proc/meminfo.
 * Returns total kB, or 0 on error.
 */
unsigned long get_total_memory_kb(void);

/**
 * Resolve numeric UID to username string.
 * Falls back to the UID decimal string if no passwd entry.
 */
void uid_to_username(uid_t uid, char *buf, size_t buf_len);

/**
 * Calculate CPU% for a single process using two snapshots.
 * First call: take snapshot (returns 0.0).
 * Subsequent calls: delta between last snapshot and now.
 */
double calculate_cpu_percent(pid_t pid,
                              CpuSnapshot *snap_prev,
                              int          num_cpus);

/**
 * Get number of online CPUs from /proc/cpuinfo or sysconf.
 */
int get_num_cpus(void);

/**
 * Approach B — Fallback
 * Parse `ps aux` output via popen.
 * Returns 0 on success, -1 on failure.
 */
int get_processes_via_ps(ProcessList *list);

/**
 * Map single-char state to human-readable description.
 */
const char *state_to_string(char state_char);

/**
 * Get all PIDs as an int array. Caller must free().
 * Returns count of PIDs, -1 on error.
 */
int get_all_pids(pid_t **pids_out);

#endif /* PROCESS_READER_H */
