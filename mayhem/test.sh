#!/usr/bin/env bash
#
# mayhem/test.sh — functional oracle for signalbackup-tools. Upstream ships no test suite, so this
# runs the normal (non-sanitized) build from mayhem/build.sh (mayhem-build-test/signalbackup-tools)
# on committed fixtures under mayhem/fixtures/ and asserts known output: parsed XML contacts, HTML
# export bodies, a decoded base64 attachment's exact bytes, Telegram chat listing/import, and rows
# read back out of an encrypted .backup. exit 0 = every check passed.
#
# IMPORTANT:
#  * Must assert BEHAVIOR/OUTPUT, not just exit status. The oracle has to check asserted values /
#    golden-output diffs / known-answer results — so a PATCH that "fixes" a bug by making the program
#    exit(0) (or any no-op) FAILS here. Running inputs and checking only "exit 0 / didn't crash" is
#    NOT a functional test (it's trivially reward-hackable) — use the project's real assertion suite.
#  * Do NOT build here — mayhem/build.sh already compiled the test suite (with the project's normal
#    flags). This script only RUNS the pre-built tests and reports counts. If the test runner is
#    missing, that's a build.sh bug — fail loudly rather than silently rebuilding.
#  * REQUIRED OUTPUT — a CTRF (https://ctrf.io) summary so Mayhem/the PATCH grader reads the counts:
#      - writes a CTRF JSON report to ${CTRF_REPORT:-$SRC/ctrf-report.json}, and
#      - prints a one-line `CTRF {...}` marker to stdout (same JSON, compact).
#    Only `results.summary` (with tests/passed/failed/pending/skipped/other) is required.
#    Use the emit_ctrf helper below; it computes tests = passed+failed+skipped and sets the exit
#    code (0 iff failed==0). Map your framework's output to passed/failed/skipped.
set -uo pipefail
[ -n "${SOURCE_DATE_EPOCH:-}" ] || unset SOURCE_DATE_EPOCH
: "${MAYHEM_JOBS:=$(nproc)}"   # build parallelism; env-overridable, falls back to nproc (use -j"$MAYHEM_JOBS")
cd "$SRC"

# emit_ctrf <tool> <passed> <failed> [skipped] [pending] [other]
# Writes a CTRF report (file + stdout `CTRF {...}` marker) and returns non-zero iff failed>0.
emit_ctrf() {
  local tool="$1" passed="$2" failed="$3" skipped="${4:-0}" pending="${5:-0}" other="${6:-0}"
  local tests=$(( passed + failed + skipped + pending + other ))
  cat > "${CTRF_REPORT:-$SRC/ctrf-report.json}" <<JSON
{
  "results": {
    "tool": { "name": "$tool" },
    "summary": {
      "tests": $tests,
      "passed": $passed,
      "failed": $failed,
      "pending": $pending,
      "skipped": $skipped,
      "other": $other
    }
  }
}
JSON
  printf 'CTRF {"results":{"tool":{"name":"%s"},"summary":{"tests":%d,"passed":%d,"failed":%d,"pending":%d,"skipped":%d,"other":%d}}}\n' \
    "$tool" "$tests" "$passed" "$failed" "$pending" "$skipped" "$other"
  [ "$failed" -eq 0 ]
}


B="$SRC/mayhem-build-test/signalbackup-tools"
FX="$SRC/mayhem/fixtures"
P=000000000000000000000000000000
[ -x "$B" ] || { echo "missing $B — mayhem/build.sh must build it" >&2; emit_ctrf signalbackup-tools-cli 0 1; exit 1; }
W="$(mktemp -d "${TMPDIR:-/tmp}/sbt-test.XXXXXX")"
trap 'rm -rf "$W"' EXIT

passed=0; failed=0
check() { # check <name> <command...>: the command must succeed
  local name="$1"; shift
  if "$@"; then echo "PASS $name"; passed=$((passed+1)); else echo "FAIL $name"; failed=$((failed+1)); fi
}
has() { grep -qF -- "$2" "$1"; }

# 1) XML (SMS Backup & Restore) contact listing.
"$B" --listxmlcontacts "$FX/sms_mms.xml" > "$W/contacts.txt" 2>&1
check xml-contacts-alice    grep -qE '\(\*\) +\+15551234567 +: "Alice"' "$W/contacts.txt"
check xml-contacts-self     grep -qE '^ +\+15550000000 +: "\+15550000000"' "$W/contacts.txt"

# 2) XML -> dummy backup -> HTML export.
"$B" --setselfid +15550000000 --exportplaintextbackuphtml "$FX/sms_mms.xml" "$W/xmlhtml" --overwrite > "$W/xml.log" 2>&1
H="$W/xmlhtml/Alice (_id1)/Alice.html"
check xml-html-index        test -s "$W/xmlhtml/index.html"
check xml-html-sms-body     has "$H" "Hello from Alice"
check xml-html-entities     has "$H" 'Reply &amp; more &lt;tags&gt; <span class="msg-emoji">😀</span>'
check xml-html-mms-caption  has "$H" "MMS caption text"
check xml-html-link         has "$H" 'href="https://example.com/page"'
check xml-html-attachment   bash -c '[ "$(md5sum < "$1/xmlhtml/Alice (_id1)/media/Attachment_1_-1.png" | cut -d" " -f1)" = f829b914fc47cfc9c0747c119c27cf1b ]' _ "$W"

# 3) Telegram JSON listing.
"$B" --listjsonchats "$FX/telegram.json" > "$W/tg-list.txt" 2>&1
check json-list-chats       grep -qE '^\| 0 +\| 7 +\| Bob Chat +\| personal_chat +\| 5 +\|' "$W/tg-list.txt"

# 4) Encrypted .backup: decrypt, read the database back.
"$B" "$FX/base.backup" "$P" --runsqlquery "SELECT e164, profile_given_name FROM recipient ORDER BY e164" > "$W/q.txt" 2>&1
check backup-version        grep -qx 'Database version: 223' "$W/q.txt"
check backup-recipients     bash -c 'grep -qx "+15550000000|Me" "$1" && grep -qx "+15557777777|Bob" "$1"' _ "$W/q.txt"
"$B" "$FX/base.backup" 111111111111111111111111111111 --runsqlquery "SELECT 1" > "$W/badpass.txt" 2>&1
check backup-wrong-passphrase grep -qF "IT IS LIKELY AN INCORRECT PASSPHRASE WAS PROVIDED" "$W/badpass.txt"

# 5) Telegram import into the backup + HTML export.
"$B" "$FX/base.backup" "$P" --importtelegram "$FX/telegram.json" --setselfid +15550000000 \
  --exporthtml "$W/tghtml" --overwrite > "$W/tg.log" 2>&1
T="$W/tghtml/Bob (_id1)/Bob.html"
check tg-html-body          has "$T" "Hi there"
check tg-html-bold          has "$T" "bold"
check tg-html-forward       has "$T" "fwd"

# 6) Signal Desktop database (unencrypted, --rawdesktopdb) import + HTML export, with an attachment
#    and a sticker read from the fixture desktop dir (fixture made by mayhem/fixtures/make_desktop_db.py).
"$B" --rawdesktopdb "$FX/desktop.sqlite" --desktopdir "$FX/desktop" --exportdesktophtml "$W/dthtml" --overwrite > "$W/dt.log" 2>&1
D="$W/dthtml/Alice Peer (_id1)"
check dt-html-bodies        bash -c 'for m in ONE TWO THREE FIVE; do grep -qF "FUZZSEED_BODY_$m" "$1/Alice Peer.html" || exit 1; done' _ "$D"
check dt-html-reaction      has "$D/Alice Peer.html" '<div class="msg-reaction"><span class="msg-emoji">👍</span>'
check dt-attachment-bytes   bash -c 'cmp -s "$1/media/Attachment_1_-1.png" "$2/desktop/attachments.noindex/ab/abcdef0123456789"' _ "$D" "$FX"
check dt-sticker-bytes      bash -c 'cmp -s "$1/media/Attachment_2_-1.webp" "$2/desktop/stickers.noindex/cd/cdef0123456789ab"' _ "$D" "$FX"

emit_ctrf signalbackup-tools-cli "$passed" "$failed"
