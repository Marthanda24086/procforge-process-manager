# ─────────────────────────────────────────────────────────────────
# Makefile — Next-Generation Process Manager CLI
# ─────────────────────────────────────────────────────────────────
# Usage:
#   make          → build 'processkiller' binary
#   make debug    → build with AddressSanitizer + debug symbols
#   make clean    → remove build artifacts
#   make install  → copy binary to /usr/local/bin (needs sudo)
# ─────────────────────────────────────────────────────────────────

CC      := gcc
TARGET  := processkiller
SRCS    := main.c process_reader.c process_killer.c utils.c
OBJS    := $(SRCS:.c=.o)

# Base compiler flags
CFLAGS  := -Wall -Wextra -Wpedantic -std=c11 \
           -D_GNU_SOURCE -D_POSIX_C_SOURCE=200809L

# Release flags
CFLAGS_RELEASE := $(CFLAGS) -O2 -DNDEBUG

# Debug flags — includes ASan for memory error detection
CFLAGS_DEBUG := $(CFLAGS) -g3 -O0 \
                -fsanitize=address,undefined \
                -fno-omit-frame-pointer

# Link math library (for format_mem rounding)
LDFLAGS := -lm

# ─────────────────────────────────────────────────────────────────
# Default target: release build
# ─────────────────────────────────────────────────────────────────
.PHONY: all
all: $(TARGET)

$(TARGET): $(OBJS)
	@echo "  LD   $@"
	$(CC) $(CFLAGS_RELEASE) -o $@ $^ $(LDFLAGS)
	@echo ""
	@echo "  ✓  Build successful: ./$(TARGET)"
	@echo "  Run:  ./$(TARGET) --help"

%.o: %.c
	@echo "  CC   $<"
	$(CC) $(CFLAGS_RELEASE) -c -o $@ $<

# ─────────────────────────────────────────────────────────────────
# Debug build
# ─────────────────────────────────────────────────────────────────
.PHONY: debug
debug: CFLAGS_RELEASE = $(CFLAGS_DEBUG)
debug: $(TARGET)_debug

$(TARGET)_debug: $(SRCS)
	@echo "  LD   $@ (debug + ASan)"
	$(CC) $(CFLAGS_DEBUG) -o $@ $^ $(LDFLAGS)
	@echo "  ✓  Debug build: ./$(TARGET)_debug"

# ─────────────────────────────────────────────────────────────────
# Install
# ─────────────────────────────────────────────────────────────────
PREFIX := /usr/local

.PHONY: install
install: all
	@echo "  INSTALL  $(PREFIX)/bin/$(TARGET)"
	install -m 0755 $(TARGET) $(PREFIX)/bin/$(TARGET)

.PHONY: uninstall
uninstall:
	rm -f $(PREFIX)/bin/$(TARGET)

# ─────────────────────────────────────────────────────────────────
# Clean
# ─────────────────────────────────────────────────────────────────
.PHONY: clean
clean:
	@echo "  CLEAN"
	rm -f $(OBJS) $(TARGET) $(TARGET)_debug

# ─────────────────────────────────────────────────────────────────
# Dependency tracking (auto-generated .d files)
# ─────────────────────────────────────────────────────────────────
DEPS := $(OBJS:.o=.d)
-include $(DEPS)

%.o: %.c
	$(CC) $(CFLAGS_RELEASE) -MMD -MP -c -o $@ $<
