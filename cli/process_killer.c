/**
 * process_killer.c
 * ================
 * Implementation of the Process Control / Signal Dispatch layer.
 *
 * All kill operations go through send_signal(), which wraps
 * the POSIX kill(2) syscall and translates errno into KillResult codes.
 *
 * Author  : Senior OS Engineer
 * Platform: Linux (POSIX)
 */

#define _GNU_SOURCE
#include "process_killer.h"

#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <sys/types.h>

/* ─────────────────────────────────────────────────────────────────
 * errno → KillResult translation
 * ───────────────────────────────────────────────────────────────── */

KillResult errno_to_kill_result(int err)
{
    switch (err) {
        case ESRCH:  return KILL_ERR_NO_PROCESS;
        case EPERM:  return KILL_ERR_PERMISSION;
        case EINVAL: return KILL_ERR_INVALID_SIG;
        default:     return KILL_ERR_UNKNOWN;
    }
}

/* ─────────────────────────────────────────────────────────────────
 * kill_result_to_string
 * ───────────────────────────────────────────────────────────────── */

const char *kill_result_to_string(KillResult result)
{
    switch (result) {
        case KILL_SUCCESS:         return "Success";
        case KILL_ERR_NO_PROCESS:  return "Error: No such process (ESRCH)";
        case KILL_ERR_PERMISSION:  return "Error: Permission denied (EPERM)";
        case KILL_ERR_INVALID_SIG: return "Error: Invalid signal (EINVAL)";
        case KILL_ERR_INVALID_PID: return "Error: Invalid PID";
        case KILL_ERR_UNKNOWN:     return "Error: Unknown error";
        default:                   return "Error: Unrecognised result code";
    }
}

/* ─────────────────────────────────────────────────────────────────
 * is_root — privilege check
 * ───────────────────────────────────────────────────────────────── */

int is_root(void)
{
    return (geteuid() == 0);
}

/* ─────────────────────────────────────────────────────────────────
 * is_critical_process
 * ───────────────────────────────────────────────────────────────────
 * Returns 1 if PID is known to be system-critical.
 * PID 1  = init / systemd
 * PID 2  = kthreadd (kernel thread daemon)
 * PID <= 0 is always invalid.
 * ───────────────────────────────────────────────────────────────── */

int is_critical_process(pid_t pid)
{
    if (pid <= 0)                        return 1; /* invalid              */
    if (pid == CRITICAL_PID_INIT)        return 1; /* init / systemd       */
    if (pid == CRITICAL_PID_KTHREAD)     return 1; /* kthreadd             */
    if (pid == getpid())                 return 1; /* ourselves!           */

    /* Heuristic: small PIDs (3–10) are likely kernel threads */
    if (pid >= 3 && pid <= 10)           return 1;

    return 0;
}

/* ─────────────────────────────────────────────────────────────────
 * send_signal — core syscall wrapper
 * ───────────────────────────────────────────────────────────────── */

KillResult send_signal(pid_t pid, int signum)
{
    /* Validate PID */
    if (pid <= 0)
        return KILL_ERR_INVALID_PID;

    /* Invoke POSIX kill(2) */
    if (kill(pid, signum) == 0)
        return KILL_SUCCESS;

    /* Translate errno */
    return errno_to_kill_result(errno);
}

/* ─────────────────────────────────────────────────────────────────
 * kill_process — graceful termination (SIGTERM)
 * ───────────────────────────────────────────────────────────────── */

KillResult kill_process(pid_t pid)
{
    return send_signal(pid, SIGTERM);
}

/* ─────────────────────────────────────────────────────────────────
 * force_kill_process — immediate termination (SIGKILL)
 * ───────────────────────────────────────────────────────────────── */

KillResult force_kill_process(pid_t pid)
{
    return send_signal(pid, SIGKILL);
}

/* ─────────────────────────────────────────────────────────────────
 * batch_kill
 * ───────────────────────────────────────────────────────────────────
 * Sends 'signum' to every PID in the array.
 * Fills 'statuses[i]' for each PID.
 * Returns the count of successful kills.
 * ───────────────────────────────────────────────────────────────── */

int batch_kill(const pid_t *pids, int n, int signum, KillStatus *statuses)
{
    if (!pids || !statuses || n <= 0) return 0;

    int success_count = 0;

    for (int i = 0; i < n; i++) {
        statuses[i].pid    = pids[i];
        statuses[i].result = send_signal(pids[i], signum);
        snprintf(statuses[i].message,
                 sizeof(statuses[i].message),
                 "PID %d: %s",
                 pids[i],
                 kill_result_to_string(statuses[i].result));

        if (statuses[i].result == KILL_SUCCESS)
            success_count++;
    }

    return success_count;
}
