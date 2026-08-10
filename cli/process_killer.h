/**
 * process_killer.h
 * ================
 * Declarations for the Process Control / Signal Dispatch layer.
 *
 * Wraps POSIX kill(2) with:
 *   - Graceful termination (SIGTERM)
 *   - Force kill          (SIGKILL)
 *   - Batch operations
 *   - Detailed errno → error message translation
 *
 * Author  : Senior OS Engineer
 * Platform: Linux (POSIX)
 */

#ifndef PROCESS_KILLER_H
#define PROCESS_KILLER_H

#include <sys/types.h>
#include <signal.h>

/* ─────────────────────────────────────────────
 * Kill Result Codes
 * ───────────────────────────────────────────── */
typedef enum {
    KILL_SUCCESS         =  0,
    KILL_ERR_NO_PROCESS  = -1,  /* ESRCH  — process does not exist          */
    KILL_ERR_PERMISSION  = -2,  /* EPERM  — insufficient privileges         */
    KILL_ERR_INVALID_SIG = -3,  /* EINVAL — invalid signal number           */
    KILL_ERR_INVALID_PID = -4,  /* PID <= 0 or clearly bogus               */
    KILL_ERR_UNKNOWN     = -5
} KillResult;

/* ─────────────────────────────────────────────
 * Per-process kill status (used in batch ops)
 * ───────────────────────────────────────────── */
typedef struct {
    pid_t      pid;
    KillResult result;
    char       message[256];
} KillStatus;

/* ─────────────────────────────────────────────
 * Well-known critical PIDs / names to warn about
 * ───────────────────────────────────────────── */
#define CRITICAL_PID_INIT    1       /* systemd / init                       */
#define CRITICAL_PID_KTHREAD 2       /* kthreadd                             */

/* ─────────────────────────────────────────────
 * Function Declarations
 * ───────────────────────────────────────────── */

/**
 * Send SIGTERM to a process — requests graceful shutdown.
 * The process may catch/ignore this signal.
 *
 * @param pid  Target PID.
 * @return     KILL_SUCCESS or a KILL_ERR_* code.
 */
KillResult kill_process(pid_t pid);

/**
 * Send SIGKILL to a process — immediate unconditional termination.
 * Cannot be caught or ignored by the target process.
 *
 * @param pid  Target PID.
 * @return     KILL_SUCCESS or a KILL_ERR_* code.
 */
KillResult force_kill_process(pid_t pid);

/**
 * Send an arbitrary signal to a process.
 *
 * @param pid    Target PID.
 * @param signum Signal number (e.g., SIGTERM, SIGKILL, SIGSTOP…).
 * @return       KILL_SUCCESS or a KILL_ERR_* code.
 */
KillResult send_signal(pid_t pid, int signum);

/**
 * Batch kill a list of PIDs with the given signal.
 * Results written to 'statuses' array (must be pre-allocated, length n).
 *
 * @param pids     Array of target PIDs.
 * @param n        Number of PIDs.
 * @param signum   Signal to send.
 * @param statuses Output array of KillStatus (length >= n).
 * @return         Number of successful kills.
 */
int batch_kill(const pid_t *pids, int n, int signum, KillStatus *statuses);

/**
 * Check whether the calling process has root privileges.
 * @return 1 if root (uid == 0), 0 otherwise.
 */
int is_root(void);

/**
 * Determine if a PID is considered system-critical.
 * @return 1 if critical, 0 otherwise.
 */
int is_critical_process(pid_t pid);

/**
 * Translate a KillResult code to a human-readable string.
 */
const char *kill_result_to_string(KillResult result);

/**
 * Map errno (set by kill(2)) to a KillResult code.
 */
KillResult errno_to_kill_result(int err);

#endif /* PROCESS_KILLER_H */
