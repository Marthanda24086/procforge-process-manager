/**
 * utils.h
 * =======
 * Utility declarations: display formatting, ANSI colors,
 * sorting comparators, and filter helpers.
 *
 * Author  : Senior OS Engineer
 * Platform: Linux (POSIX)
 */

#ifndef UTILS_H
#define UTILS_H

#include "process_reader.h"

/* ─────────────────────────────────────────────
 * ANSI Escape Codes
 * ───────────────────────────────────────────── */
#define ANSI_RESET       "\033[0m"
#define ANSI_BOLD        "\033[1m"
#define ANSI_DIM         "\033[2m"
#define ANSI_RED         "\033[31m"
#define ANSI_BRIGHT_RED  "\033[91m"
#define ANSI_YELLOW      "\033[33m"
#define ANSI_GREEN       "\033[32m"
#define ANSI_CYAN        "\033[36m"
#define ANSI_BLUE        "\033[34m"
#define ANSI_MAGENTA     "\033[35m"
#define ANSI_WHITE       "\033[97m"
#define ANSI_BG_DARK     "\033[40m"
#define ANSI_BG_RED      "\033[41m"

/* ─────────────────────────────────────────────
 * CPU Color Thresholds
 * ───────────────────────────────────────────── */
#define CPU_HIGH_THRESHOLD   50.0   /* >= 50% → Red    */
#define CPU_MEDIUM_THRESHOLD 10.0   /* >= 10% → Yellow */
                                    /* <  10% → Green  */

/* ─────────────────────────────────────────────
 * Sort Modes
 * ───────────────────────────────────────────── */
typedef enum {
    SORT_BY_PID,
    SORT_BY_NAME,
    SORT_BY_CPU,
    SORT_BY_MEM
} SortMode;

/* ─────────────────────────────────────────────
 * Display Configuration
 * ───────────────────────────────────────────── */
typedef struct {
    int      use_color;       /* 1 = ANSI color, 0 = plain          */
    SortMode sort_mode;
    char     filter_name[MAX_NAME_LEN]; /* empty = no filter         */
    int      show_header;     /* 1 = print table header              */
    int      show_summary;    /* 1 = print CPU/RAM summary line      */
} DisplayConfig;

/* ─────────────────────────────────────────────
 * Function Declarations
 * ───────────────────────────────────────────── */

/** Print the table header row with column labels. */
void print_table_header(const DisplayConfig *cfg);

/** Print a single process row, color-coded by CPU%. */
void print_process_row(const ProcessInfo *p, const DisplayConfig *cfg);

/** Print a separator line matching table width. */
void print_separator(const DisplayConfig *cfg);

/** Print summary: total processes, CPU%, memory. */
void print_summary(const ProcessList *list,
                   unsigned long total_mem_kb,
                   const DisplayConfig *cfg);

/** Clear terminal screen using ANSI escape. */
void clear_screen(void);

/** Move cursor to top-left without clearing (smooth watch mode). */
void cursor_home(void);

/** Hide/show terminal cursor. */
void hide_cursor(void);
void show_cursor(void);

/**
 * Return ANSI color code for a given CPU%.
 * ≥50% → ANSI_BRIGHT_RED, ≥10% → ANSI_YELLOW, else ANSI_GREEN
 */
const char *cpu_color(double cpu_pct, int use_color);

/**
 * Return ANSI color code for a given state char.
 * 'R' → Green, 'Z' → Red, 'D' → Yellow, else Cyan
 */
const char *state_color(char state, int use_color);

/**
 * Format memory value (kB) as human-readable string (MiB / GiB).
 * Writes into buf (caller provides, size >= 16).
 */
void format_mem(unsigned long kb, char *buf, size_t buf_size);

/* ── Sorting comparators (for use with qsort) ── */
int cmp_by_cpu_desc(const void *a, const void *b);
int cmp_by_mem_desc(const void *a, const void *b);
int cmp_by_pid_asc (const void *a, const void *b);
int cmp_by_name_asc(const void *a, const void *b);

/**
 * Sort a ProcessList in-place using the given SortMode.
 */
void sort_process_list(ProcessList *list, SortMode mode);

/**
 * Filter a ProcessList in-place: keep only entries whose
 * name contains 'filter' (case-insensitive).
 * Modifies list->count; does NOT reallocate.
 */
void filter_by_name(ProcessList *list, const char *filter);

/**
 * Filter a ProcessList in-place: keep only entry with given PID.
 */
void filter_by_pid(ProcessList *list, pid_t pid);

/**
 * Check if the terminal supports ANSI color codes.
 * Returns 1 if stdout is a tty, 0 otherwise.
 */
int terminal_supports_color(void);

/**
 * Safely print n characters of str, truncating with '…' if too long.
 */
void print_truncated(const char *str, int width);

#endif /* UTILS_H */
