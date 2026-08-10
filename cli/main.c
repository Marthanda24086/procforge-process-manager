/**
 * main.c
 * ======
 * Next-Generation Process Manager — CLI Entry Point
 *
 * Usage:
 *   processkiller --list                     List all processes
 *   processkiller --list --sort cpu|mem|pid|name
 *   processkiller --list --filter <name>     Filter by process name
 *   processkiller --kill <PID>               Graceful kill (SIGTERM)
 *   processkiller --kill <PID> --force       Force kill (SIGKILL)
 *   processkiller --kill <PID1,PID2,...>     Batch kill (comma-separated)
 *   processkiller --info <PID>               Detailed info for one process
 *   processkiller --watch                    Live top-like monitor
 *   processkiller --watch --sort cpu         Live monitor sorted by CPU
 *   processkiller --fallback                 Use ps-aux fallback instead of /proc
 *   processkiller --help                     Show this help
 *
 * Author  : Senior OS Engineer
 * Platform: Linux (POSIX)
 */

#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <signal.h>
#include <unistd.h>
#include <getopt.h>
#include <errno.h>
#include <time.h>

#include "process_reader.h"
#include "process_killer.h"
#include "utils.h"

/* ─────────────────────────────────────────────────────────────────
 * Argument structure
 * ───────────────────────────────────────────────────────────────── */

typedef struct {
    int  do_list;
    int  do_kill;
    int  force_kill;
    int  do_watch;
    int  do_info;
    int  use_fallback;
    int  watch_interval;  /* seconds between refreshes */

    pid_t  kill_pids[1024];
    int    kill_pid_count;

    pid_t  info_pid;

    SortMode    sort_mode;
    char        filter[MAX_NAME_LEN];
} Args;

/* ─────────────────────────────────────────────────────────────────
 * Global flag for watch-mode signal handling
 * ───────────────────────────────────────────────────────────────── */

static volatile sig_atomic_t g_quit = 0;

static void handle_sigint(int sig)
{
    (void)sig;
    g_quit = 1;
}

/* ─────────────────────────────────────────────────────────────────
 * parse_pid_list — "1234,5678,9999" → array of pid_t
 * ───────────────────────────────────────────────────────────────── */

static int parse_pid_list(const char *str, pid_t *pids, int max)
{
    int count = 0;
    char buf[4096];
    strncpy(buf, str, sizeof(buf) - 1);
    buf[sizeof(buf) - 1] = '\0';

    char *tok = strtok(buf, ",");
    while (tok && count < max) {
        char *end;
        long v = strtol(tok, &end, 10);
        if (*end == '\0' && v > 0) {
            pids[count++] = (pid_t)v;
        } else {
            fprintf(stderr, "Warning: invalid PID '%s' — skipped\n", tok);
        }
        tok = strtok(NULL, ",");
    }
    return count;
}

/* ─────────────────────────────────────────────────────────────────
 * print_help
 * ───────────────────────────────────────────────────────────────── */

static void print_help(const char *prog)
{
    printf(
        ANSI_BOLD ANSI_CYAN
        "┌─────────────────────────────────────────────────────────┐\n"
        "│       Next-Gen Process Manager — processkiller                │\n"
        "│       System-level CLI tool (Linux / POSIX)             │\n"
        "└─────────────────────────────────────────────────────────┘\n"
        ANSI_RESET
        "\n"
        ANSI_BOLD "USAGE" ANSI_RESET "\n"
        "  %s [OPTIONS]\n\n"
        ANSI_BOLD "COMMANDS" ANSI_RESET "\n"
        "  " ANSI_GREEN "--list" ANSI_RESET
            "                      List all running processes\n"
        "  " ANSI_GREEN "--kill <PID[,PID...]>" ANSI_RESET
            "   Send SIGTERM to process(es)\n"
        "  " ANSI_GREEN "--force" ANSI_RESET
            "                     Use SIGKILL with --kill\n"
        "  " ANSI_GREEN "--info <PID>" ANSI_RESET
            "               Show detailed info for one process\n"
        "  " ANSI_GREEN "--watch" ANSI_RESET
            "                     Live monitor (like top)\n\n"
        ANSI_BOLD "OPTIONS" ANSI_RESET "\n"
        "  " ANSI_YELLOW "--sort cpu|mem|pid|name" ANSI_RESET
            "  Sort process list\n"
        "  " ANSI_YELLOW "--filter <name>" ANSI_RESET
            "         Filter processes by name (substring)\n"
        "  " ANSI_YELLOW "--interval <sec>" ANSI_RESET
            "        Watch mode refresh interval (default: 2)\n"
        "  " ANSI_YELLOW "--fallback" ANSI_RESET
            "              Use ps aux instead of /proc\n"
        "  " ANSI_YELLOW "--no-color" ANSI_RESET
            "              Disable ANSI colour output\n"
        "  " ANSI_YELLOW "--help" ANSI_RESET
            "                  Show this help message\n\n"
        ANSI_BOLD "EXAMPLES" ANSI_RESET "\n"
        "  %s --list --sort cpu\n"
        "  %s --list --filter nginx\n"
        "  %s --kill 1234\n"
        "  %s --kill 1234,5678 --force\n"
        "  %s --watch --sort mem --interval 3\n\n"
        ANSI_DIM "Signals used: SIGTERM (graceful), SIGKILL (force)\n"
        "Requires root for system processes.\n" ANSI_RESET,
        prog, prog, prog, prog, prog, prog);
}

/* ─────────────────────────────────────────────────────────────────
 * do_list — display all (or filtered) processes once
 * ───────────────────────────────────────────────────────────────── */

static void do_list(const Args *args, DisplayConfig *cfg)
{
    ProcessList *list = alloc_process_list(MAX_PROCESSES);
    if (!list) { perror("alloc_process_list"); return; }

    int rc = args->use_fallback
           ? get_processes_via_ps(list)
           : get_all_processes(list);

    if (rc < 0) {
        fprintf(stderr, "Failed to read process list. Try --fallback.\n");
        free_process_list(list);
        return;
    }

    /* Apply filter */
    if (cfg->filter_name[0] != '\0')
        filter_by_name(list, cfg->filter_name);

    /* Sort */
    sort_process_list(list, cfg->sort_mode);

    /* Display */
    if (cfg->show_header) {
        print_separator(cfg);
        print_table_header(cfg);
        print_separator(cfg);
    }

    for (int i = 0; i < list->count; i++)
        print_process_row(&list->procs[i], cfg);

    print_separator(cfg);

    if (cfg->show_summary)
        print_summary(list, get_total_memory_kb(), cfg);

    free_process_list(list);
}

/* ─────────────────────────────────────────────────────────────────
 * do_kill_pids — kill one or more PIDs
 * ───────────────────────────────────────────────────────────────── */

static void do_kill_pids(const Args *args, DisplayConfig *cfg)
{
    int   c      = cfg->use_color;
    int   signum = args->force_kill ? SIGKILL : SIGTERM;
    const char *sig_name = args->force_kill ? "SIGKILL" : "SIGTERM";

    /* Privilege warning */
    if (!is_root() && c)
        printf(ANSI_YELLOW "Warning: not running as root. "
               "May get EPERM for system processes.\n" ANSI_RESET);

    KillStatus *statuses = malloc(sizeof(KillStatus) * args->kill_pid_count);
    if (!statuses) { perror("malloc"); return; }

    int ok = batch_kill(args->kill_pids, args->kill_pid_count,
                        signum, statuses);

    for (int i = 0; i < args->kill_pid_count; i++) {
        int success = (statuses[i].result == KILL_SUCCESS);

        if (success) {
            if (c) fputs(ANSI_GREEN, stdout);
            printf("[OK]  PID %-6d → Sent %s\n",
                   statuses[i].pid, sig_name);
        } else {
            if (c) fputs(ANSI_BRIGHT_RED, stdout);
            printf("[ERR] PID %-6d → %s\n",
                   statuses[i].pid,
                   kill_result_to_string(statuses[i].result));
        }
        if (c) fputs(ANSI_RESET, stdout);
    }

    printf("\nResult: %d/%d successful\n", ok, args->kill_pid_count);
    free(statuses);
}

/* ─────────────────────────────────────────────────────────────────
 * do_info — detailed single-process view
 * ───────────────────────────────────────────────────────────────── */

static void do_info(pid_t pid, const DisplayConfig *cfg)
{
    int c = cfg->use_color;

    ProcessInfo info;
    memset(&info, 0, sizeof(info));

    if (parse_proc_stat(pid, &info) < 0) {
        fprintf(stderr, "Cannot read PID %d — does it exist?\n", pid);
        return;
    }
    parse_proc_status(pid, &info);
    parse_proc_cmdline(pid, &info);

    char rss_str[16], vsz_str[16];
    format_mem(info.vm_rss,  rss_str, sizeof(rss_str));
    format_mem(info.vm_size, vsz_str, sizeof(vsz_str));

    if (c) fputs(ANSI_BOLD ANSI_CYAN, stdout);
    printf("\n══ Process Detail: PID %d ══\n\n", pid);
    if (c) fputs(ANSI_RESET, stdout);

#define FIELD(label, fmt, ...) \
    do { \
        if (c) fputs(ANSI_CYAN, stdout); \
        printf("  %-18s", label); \
        if (c) fputs(ANSI_RESET ANSI_WHITE, stdout); \
        printf(fmt "\n", ##__VA_ARGS__); \
        if (c) fputs(ANSI_RESET, stdout); \
    } while (0)

    FIELD("PID:",         "%d",   info.pid);
    FIELD("Parent PID:",  "%d",   info.ppid);
    FIELD("Name:",        "%s",   info.name);
    FIELD("State:",       "%s (%c)", info.state_str, info.state_char);
    FIELD("User:",        "%s",   info.user);
    FIELD("Threads:",     "%ld",  info.num_threads);
    FIELD("Priority:",    "%ld",  info.priority);
    FIELD("Nice:",        "%ld",  info.nice);
    FIELD("RSS:",         "%s",   rss_str);
    FIELD("Virtual Mem:", "%s",   vsz_str);
    FIELD("Mem %%:",      "%.2f%%", info.mem_percent);
    FIELD("Command:",     "%s",   info.cmdline);

    if (info.state_char == 'Z') {
        if (c) fputs(ANSI_BRIGHT_RED ANSI_BOLD, stdout);
        printf("\n  ⚠ ZOMBIE process — parent has not called wait()\n");
        if (c) fputs(ANSI_RESET, stdout);
    }

    if (is_critical_process(pid)) {
        if (c) fputs(ANSI_YELLOW ANSI_BOLD, stdout);
        printf("  ⚠ CRITICAL system process — killing may destabilise the OS\n");
        if (c) fputs(ANSI_RESET, stdout);
    }

    putchar('\n');
#undef FIELD
}

/* ─────────────────────────────────────────────────────────────────
 * do_watch — live top-like monitor
 * ───────────────────────────────────────────────────────────────── */

static void do_watch(const Args *args, DisplayConfig *cfg)
{
    /* Install SIGINT handler for clean exit */
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = handle_sigint;
    sigaction(SIGINT, &sa, NULL);

    hide_cursor();
    clear_screen();

    int interval = args->watch_interval > 0 ? args->watch_interval : 2;
    int c = cfg->use_color;

    while (!g_quit) {
        cursor_home();

        /* Timestamp header */
        time_t now = time(NULL);
        struct tm *tm_info = localtime(&now);
        char time_str[32];
        strftime(time_str, sizeof(time_str), "%Y-%m-%d %H:%M:%S", tm_info);

        if (c) fputs(ANSI_BOLD ANSI_CYAN, stdout);
        printf("┌─ processkiller --watch  [%s]  Press Ctrl+C to quit ─\n",
               time_str);
        if (c) fputs(ANSI_RESET, stdout);

        /* Privilege badge */
        if (is_root()) {
            if (c) fputs(ANSI_BOLD ANSI_BRIGHT_RED, stdout);
            printf("● ROOT ");
            if (c) fputs(ANSI_RESET, stdout);
        } else {
            if (c) fputs(ANSI_DIM, stdout);
            printf("○ User ");
            if (c) fputs(ANSI_RESET, stdout);
        }
        printf("| Refresh: %ds | Sort: ", interval);

        switch (cfg->sort_mode) {
            case SORT_BY_CPU:  printf("CPU");  break;
            case SORT_BY_MEM:  printf("MEM");  break;
            case SORT_BY_NAME: printf("NAME"); break;
            default:           printf("PID");  break;
        }

        if (cfg->filter_name[0] != '\0')
            printf(" | Filter: %s", cfg->filter_name);

        putchar('\n');

        /* Load processes */
        ProcessList *list = alloc_process_list(MAX_PROCESSES);
        if (list) {
            int rc = args->use_fallback
                   ? get_processes_via_ps(list)
                   : get_all_processes(list);

            if (rc == 0) {
                if (cfg->filter_name[0] != '\0')
                    filter_by_name(list, cfg->filter_name);

                sort_process_list(list, cfg->sort_mode);

                print_separator(cfg);
                print_table_header(cfg);
                print_separator(cfg);

                /* Show top 40 processes to fit most terminals */
                int max_rows = (list->count < 40) ? list->count : 40;
                for (int i = 0; i < max_rows; i++)
                    print_process_row(&list->procs[i], cfg);

                print_separator(cfg);
                print_summary(list, get_total_memory_kb(), cfg);
            }
            free_process_list(list);
        }

        /* Wait, checking for quit every 100ms */
        for (int i = 0; i < interval * 10 && !g_quit; i++)
            usleep(100000); /* 100ms */
    }

    show_cursor();
    putchar('\n');
    printf("processkiller: exiting watch mode.\n");
}

/* ─────────────────────────────────────────────────────────────────
 * main — argument parsing + dispatch
 * ───────────────────────────────────────────────────────────────── */

int main(int argc, char *argv[])
{
    if (argc < 2) {
        print_help(argv[0]);
        return 0;
    }

    Args args;
    memset(&args, 0, sizeof(args));
    args.watch_interval = 2;
    args.sort_mode      = SORT_BY_PID;

    DisplayConfig cfg;
    memset(&cfg, 0, sizeof(cfg));
    cfg.use_color   = terminal_supports_color();
    cfg.show_header = 1;
    cfg.show_summary= 1;

    /* ── Long option table ── */
    static struct option long_opts[] = {
        { "list",     no_argument,       NULL, 'l' },
        { "kill",     required_argument, NULL, 'k' },
        { "force",    no_argument,       NULL, 'f' },
        { "info",     required_argument, NULL, 'i' },
        { "watch",    no_argument,       NULL, 'w' },
        { "sort",     required_argument, NULL, 's' },
        { "filter",   required_argument, NULL, 'F' },
        { "interval", required_argument, NULL, 'I' },
        { "fallback", no_argument,       NULL, 'b' },
        { "no-color", no_argument,       NULL, 'n' },
        { "help",     no_argument,       NULL, 'h' },
        { NULL, 0, NULL, 0 }
    };

    int opt;
    while ((opt = getopt_long(argc, argv, "lk:fi:ws:F:I:bnh",
                              long_opts, NULL)) != -1) {
        switch (opt) {
            case 'l':
                args.do_list = 1;
                break;

            case 'k':
                args.do_kill = 1;
                args.kill_pid_count = parse_pid_list(
                    optarg, args.kill_pids,
                    (int)(sizeof(args.kill_pids)/sizeof(args.kill_pids[0])));
                break;

            case 'f':
                args.force_kill = 1;
                break;

            case 'i':
                args.do_info = 1;
                args.info_pid = (pid_t)atoi(optarg);
                break;

            case 'w':
                args.do_watch = 1;
                break;

            case 's':
                if (strcmp(optarg, "cpu") == 0)       cfg.sort_mode = SORT_BY_CPU;
                else if (strcmp(optarg, "mem") == 0)  cfg.sort_mode = SORT_BY_MEM;
                else if (strcmp(optarg, "name") == 0) cfg.sort_mode = SORT_BY_NAME;
                else                                  cfg.sort_mode = SORT_BY_PID;
                break;

            case 'F':
                strncpy(cfg.filter_name, optarg, MAX_NAME_LEN - 1);
                break;

            case 'I':
                args.watch_interval = atoi(optarg);
                if (args.watch_interval < 1) args.watch_interval = 1;
                break;

            case 'b':
                args.use_fallback = 1;
                break;

            case 'n':
                cfg.use_color = 0;
                break;

            case 'h':
            default:
                print_help(argv[0]);
                return 0;
        }
    }

    /* Sync args sort_mode into args for watch */
    args.sort_mode = cfg.sort_mode;
    strncpy(args.filter, cfg.filter_name, MAX_NAME_LEN - 1);

    /* ── Dispatch ── */
    if (args.do_watch) {
        do_watch(&args, &cfg);
    } else if (args.do_kill) {
        if (args.kill_pid_count == 0) {
            fprintf(stderr, "Error: --kill requires at least one valid PID.\n");
            return 1;
        }
        /* Critical process guard */
        for (int i = 0; i < args.kill_pid_count; i++) {
            if (is_critical_process(args.kill_pids[i])) {
                fprintf(stderr,
                    "Warning: PID %d is a critical system process!\n"
                    "Killing it may crash the system. Skipping.\n",
                    args.kill_pids[i]);
                /* Remove from list */
                for (int j = i; j < args.kill_pid_count - 1; j++)
                    args.kill_pids[j] = args.kill_pids[j + 1];
                args.kill_pid_count--;
                i--;
            }
        }
        if (args.kill_pid_count > 0)
            do_kill_pids(&args, &cfg);
    } else if (args.do_info) {
        do_info(args.info_pid, &cfg);
    } else if (args.do_list) {
        do_list(&args, &cfg);
    } else {
        print_help(argv[0]);
    }

    return 0;
}
