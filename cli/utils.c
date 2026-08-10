/**
 * utils.c
 * =======
 * Display formatting, ANSI color, sorting, and filtering utilities.
 *
 * Author  : Senior OS Engineer
 * Platform: Linux (POSIX)
 */

#define _GNU_SOURCE
#include "utils.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <unistd.h>
#include <math.h>

/* ─────────────────────────────────────────────────────────────────
 * Terminal capability check
 * ───────────────────────────────────────────────────────────────── */

int terminal_supports_color(void)
{
    return isatty(STDOUT_FILENO);
}

/* ─────────────────────────────────────────────────────────────────
 * Screen/cursor control
 * ───────────────────────────────────────────────────────────────── */

void clear_screen(void)
{
    /* ED (Erase Display) from top + move cursor home */
    fputs("\033[2J\033[H", stdout);
    fflush(stdout);
}

void cursor_home(void)
{
    fputs("\033[H", stdout);
    fflush(stdout);
}

void hide_cursor(void) { fputs("\033[?25l", stdout); fflush(stdout); }
void show_cursor(void) { fputs("\033[?25h", stdout); fflush(stdout); }

/* ─────────────────────────────────────────────────────────────────
 * Color helpers
 * ───────────────────────────────────────────────────────────────── */

const char *cpu_color(double cpu_pct, int use_color)
{
    if (!use_color) return "";
    if (cpu_pct >= CPU_HIGH_THRESHOLD)   return ANSI_BRIGHT_RED;
    if (cpu_pct >= CPU_MEDIUM_THRESHOLD) return ANSI_YELLOW;
    return ANSI_GREEN;
}

const char *state_color(char state, int use_color)
{
    if (!use_color) return "";
    switch (state) {
        case 'R': return ANSI_GREEN;
        case 'Z': return ANSI_BRIGHT_RED;
        case 'D': return ANSI_YELLOW;
        case 'T': return ANSI_MAGENTA;
        default:  return ANSI_CYAN;
    }
}

/* ─────────────────────────────────────────────────────────────────
 * format_mem — human-readable memory string
 * ───────────────────────────────────────────────────────────────── */

void format_mem(unsigned long kb, char *buf, size_t buf_size)
{
    if (kb >= 1024 * 1024)
        snprintf(buf, buf_size, "%.1f GiB", (double)kb / (1024.0 * 1024.0));
    else if (kb >= 1024)
        snprintf(buf, buf_size, "%.1f MiB", (double)kb / 1024.0);
    else
        snprintf(buf, buf_size, "%lu KiB", kb);
}

/* ─────────────────────────────────────────────────────────────────
 * print_truncated — print string, truncate with '>' if too wide
 * ───────────────────────────────────────────────────────────────── */

void print_truncated(const char *str, int width)
{
    if (!str) { printf("%-*s", width, ""); return; }

    int len = (int)strlen(str);
    if (len <= width) {
        printf("%-*s", width, str);
    } else {
        /* Print width-1 chars then '>' to indicate truncation */
        printf("%.*s>", width - 1, str);
    }
}

/* ─────────────────────────────────────────────────────────────────
 * Table layout constants
 * ───────────────────────────────────────────────────────────────── */

/* Column widths */
#define COL_PID     7
#define COL_NAME   20
#define COL_CPU     8
#define COL_MEM     8
#define COL_RSS    10
#define COL_THRD    6
#define COL_STATE  11
#define COL_USER   12
#define COL_CMD    30

/* ─────────────────────────────────────────────────────────────────
 * print_table_header
 * ───────────────────────────────────────────────────────────────── */

void print_table_header(const DisplayConfig *cfg)
{
    int c = cfg->use_color;

    if (c) fputs(ANSI_BOLD ANSI_CYAN, stdout);

    printf("%-*s %-*s %*s %*s %*s %*s %-*s %-*s %-*s\n",
        COL_PID,  "PID",
        COL_NAME, "NAME",
        COL_CPU,  "CPU%",
        COL_MEM,  "MEM%",
        COL_RSS,  "RSS",
        COL_THRD, "THR",
        COL_STATE,"STATE",
        COL_USER, "USER",
        COL_CMD,  "COMMAND");

    if (c) fputs(ANSI_RESET, stdout);
}

/* ─────────────────────────────────────────────────────────────────
 * print_separator
 * ───────────────────────────────────────────────────────────────── */

void print_separator(const DisplayConfig *cfg)
{
    int total = COL_PID + COL_NAME + COL_CPU + COL_MEM + COL_RSS
              + COL_THRD + COL_STATE + COL_USER + COL_CMD + 8;

    if (cfg->use_color) fputs(ANSI_DIM ANSI_CYAN, stdout);

    for (int i = 0; i < total; i++) putchar('-');
    putchar('\n');

    if (cfg->use_color) fputs(ANSI_RESET, stdout);
}

/* ─────────────────────────────────────────────────────────────────
 * print_process_row
 * ───────────────────────────────────────────────────────────────── */

void print_process_row(const ProcessInfo *p, const DisplayConfig *cfg)
{
    int c = cfg->use_color;

    /* PID */
    if (c) fputs(ANSI_WHITE, stdout);
    printf("%-*d ", COL_PID, p->pid);

    /* NAME */
    if (c) fputs(ANSI_RESET ANSI_WHITE, stdout);
    print_truncated(p->name, COL_NAME);
    putchar(' ');

    /* CPU% — color coded */
    if (c) fputs(cpu_color(p->cpu_percent, c), stdout);
    printf("%*.1f ", COL_CPU, p->cpu_percent);

    /* MEM% */
    if (c) fputs(ANSI_RESET, stdout);
    printf("%*.1f ", COL_MEM, p->mem_percent);

    /* RSS (human-readable) */
    char mem_str[16];
    format_mem(p->vm_rss, mem_str, sizeof(mem_str));
    printf("%*s ", COL_RSS, mem_str);

    /* Threads */
    printf("%*ld ", COL_THRD, p->num_threads);

    /* State — color coded */
    if (c) fputs(state_color(p->state_char, c), stdout);
    printf("%-*s ", COL_STATE, p->state_str);
    if (c) fputs(ANSI_RESET, stdout);

    /* User */
    printf("%-*s ", COL_USER, p->user);

    /* Command (truncated) */
    const char *cmd = (p->cmdline[0] != '\0') ? p->cmdline : p->name;
    print_truncated(cmd, COL_CMD);

    if (c) fputs(ANSI_RESET, stdout);
    putchar('\n');
}

/* ─────────────────────────────────────────────────────────────────
 * print_summary
 * ───────────────────────────────────────────────────────────────── */

void print_summary(const ProcessList *list,
                   unsigned long total_mem_kb,
                   const DisplayConfig *cfg)
{
    int c = cfg->use_color;

    /* Calculate aggregate CPU and memory usage */
    double total_cpu = 0.0;
    unsigned long total_rss = 0;
    int zombie_count = 0;

    for (int i = 0; i < list->count; i++) {
        total_cpu += list->procs[i].cpu_percent;
        total_rss += list->procs[i].vm_rss;
        if (list->procs[i].state_char == 'Z') zombie_count++;
    }

    double mem_pct = (total_mem_kb > 0)
                   ? (double)total_rss * 100.0 / total_mem_kb
                   : 0.0;

    char rss_str[16], total_str[16];
    format_mem(total_rss,    rss_str,   sizeof(rss_str));
    format_mem(total_mem_kb, total_str, sizeof(total_str));

    if (c) fputs(ANSI_BOLD ANSI_CYAN, stdout);
    printf("\nProcesses: ");
    if (c) fputs(ANSI_RESET ANSI_WHITE, stdout);
    printf("%d", list->count);

    if (zombie_count > 0) {
        if (c) fputs(ANSI_BRIGHT_RED, stdout);
        printf("  Zombies: %d", zombie_count);
    }

    if (c) fputs(ANSI_RESET ANSI_CYAN, stdout);
    printf("  |  CPU: ");
    if (c) fputs(cpu_color(total_cpu, c), stdout);
    printf("%.1f%%", total_cpu);

    if (c) fputs(ANSI_RESET ANSI_CYAN, stdout);
    printf("  |  MEM: ");
    if (c) fputs(ANSI_YELLOW, stdout);
    printf("%s / %s (%.1f%%)", rss_str, total_str, mem_pct);

    if (c) fputs(ANSI_RESET, stdout);
    putchar('\n');
}

/* ─────────────────────────────────────────────────────────────────
 * Sorting comparators
 * ───────────────────────────────────────────────────────────────── */

int cmp_by_cpu_desc(const void *a, const void *b)
{
    const ProcessInfo *pa = (const ProcessInfo *)a;
    const ProcessInfo *pb = (const ProcessInfo *)b;
    if (pb->cpu_percent > pa->cpu_percent) return  1;
    if (pb->cpu_percent < pa->cpu_percent) return -1;
    return 0;
}

int cmp_by_mem_desc(const void *a, const void *b)
{
    const ProcessInfo *pa = (const ProcessInfo *)a;
    const ProcessInfo *pb = (const ProcessInfo *)b;
    if (pb->vm_rss > pa->vm_rss) return  1;
    if (pb->vm_rss < pa->vm_rss) return -1;
    return 0;
}

int cmp_by_pid_asc(const void *a, const void *b)
{
    const ProcessInfo *pa = (const ProcessInfo *)a;
    const ProcessInfo *pb = (const ProcessInfo *)b;
    return (int)(pa->pid - pb->pid);
}

int cmp_by_name_asc(const void *a, const void *b)
{
    const ProcessInfo *pa = (const ProcessInfo *)a;
    const ProcessInfo *pb = (const ProcessInfo *)b;
    return strcasecmp(pa->name, pb->name);
}

void sort_process_list(ProcessList *list, SortMode mode)
{
    if (!list || list->count == 0) return;

    switch (mode) {
        case SORT_BY_CPU:  qsort(list->procs, list->count,
                                 sizeof(ProcessInfo), cmp_by_cpu_desc); break;
        case SORT_BY_MEM:  qsort(list->procs, list->count,
                                 sizeof(ProcessInfo), cmp_by_mem_desc); break;
        case SORT_BY_NAME: qsort(list->procs, list->count,
                                 sizeof(ProcessInfo), cmp_by_name_asc); break;
        default:           qsort(list->procs, list->count,
                                 sizeof(ProcessInfo), cmp_by_pid_asc);  break;
    }
}

/* ─────────────────────────────────────────────────────────────────
 * filter_by_name — case-insensitive substring filter (in-place)
 * ───────────────────────────────────────────────────────────────── */

void filter_by_name(ProcessList *list, const char *filter)
{
    if (!list || !filter || filter[0] == '\0') return;

    int write_idx = 0;
    for (int i = 0; i < list->count; i++) {
        /* Case-insensitive search */
        char lname[MAX_NAME_LEN], lfilter[MAX_NAME_LEN];
        strncpy(lname,   list->procs[i].name, MAX_NAME_LEN - 1);
        strncpy(lfilter, filter,               MAX_NAME_LEN - 1);

        for (char *p = lname;   *p; p++) *p = (char)tolower((unsigned char)*p);
        for (char *p = lfilter; *p; p++) *p = (char)tolower((unsigned char)*p);

        if (strstr(lname, lfilter) != NULL) {
            if (write_idx != i)
                list->procs[write_idx] = list->procs[i];
            write_idx++;
        }
    }
    list->count = write_idx;
}

/* ─────────────────────────────────────────────────────────────────
 * filter_by_pid
 * ───────────────────────────────────────────────────────────────── */

void filter_by_pid(ProcessList *list, pid_t pid)
{
    if (!list) return;

    int write_idx = 0;
    for (int i = 0; i < list->count; i++) {
        if (list->procs[i].pid == pid) {
            if (write_idx != i)
                list->procs[write_idx] = list->procs[i];
            write_idx++;
        }
    }
    list->count = write_idx;
}
