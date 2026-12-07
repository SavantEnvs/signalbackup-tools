#!/usr/bin/env bash
#
# mayhem/build.sh — build signalbackup-tools twice, with upstream's own CMake build:
#
#   mayhem-build/signalbackup-tools       the FUZZ binary: the whole project compiled with
#                                         $SANITIZER_FLAGS (ASan+UBSan, halting) + $DEBUG_FLAGS (DWARF 3)
#                                         and mayhem/lsan_off.c linked in. Every Mayhem target runs this
#                                         CLI on a file (@@); there is no library target upstream.
#   mayhem-build-test/signalbackup-tools  the ORACLE binary: upstream's normal Release build, run by
#                                         mayhem/test.sh.
#
# Both build dirs are gitignored (upstream's .gitignore ignores everything it doesn't list), so
# `git clean -ffdX` removes them and this script recreates them. Re-runnable: cmake/make reuse an
# existing tree. Offline: the only deps are system libcrypto + libsqlite3 (apt, baked in the image).
# -DWITHOUT_DBUS=1 drops the optional dbus code (only used to fetch a Signal Desktop key from a keyring).
set -euo pipefail

[ -n "${SOURCE_DATE_EPOCH:-}" ] || unset SOURCE_DATE_EPOCH

: "${SANITIZER_FLAGS=-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer}"
: "${DEBUG_FLAGS:=-g -gdwarf-3}"
: "${CC:=clang}" ; : "${CXX:=clang++}"
: "${MAYHEM_JOBS:=$(nproc)}"
: "${COVERAGE_FLAGS=}"
export SANITIZER_FLAGS DEBUG_FLAGS CC CXX MAYHEM_JOBS COVERAGE_FLAGS

cd "$SRC"

# 1) Fuzz build. lsan_off.c is a C file (upstream's CMake globs */*.cc, so a .c under mayhem/ is not
#    swept into either build) compiled here and linked into the fuzz binary only.
mkdir -p mayhem-build
"$CC" $SANITIZER_FLAGS $DEBUG_FLAGS -c "$SRC/mayhem/lsan_off.c" -o "$SRC/mayhem-build/lsan_off.o"
cmake -S "$SRC" -B "$SRC/mayhem-build" \
  -DWITHOUT_DBUS=1 \
  -DCMAKE_BUILD_TYPE=None \
  -DCMAKE_CXX_FLAGS="-O1 $SANITIZER_FLAGS $DEBUG_FLAGS" \
  -DCMAKE_EXE_LINKER_FLAGS="$SANITIZER_FLAGS $DEBUG_FLAGS $SRC/mayhem-build/lsan_off.o"
cmake --build "$SRC/mayhem-build" -j"$MAYHEM_JOBS"

# 2) Oracle build: upstream's normal Release flags (no sanitizers, no -gdwarf-3).
cmake -S "$SRC" -B "$SRC/mayhem-build-test" \
  -DWITHOUT_DBUS=1 \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS="$COVERAGE_FLAGS" \
  -DCMAKE_EXE_LINKER_FLAGS="$COVERAGE_FLAGS"
cmake --build "$SRC/mayhem-build-test" -j"$MAYHEM_JOBS"

ls -la "$SRC/mayhem-build/signalbackup-tools" "$SRC/mayhem-build-test/signalbackup-tools"
