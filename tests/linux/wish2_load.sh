#!/usr/bin/env bash
# Wish 2 / W2-2b: CPU under 10% and memory under 150 MiB while 6 downloads run.
# Starts 6 real downloads through the native-messaging host from a local HTTP
# origin, checks that all 6 keep receiving bytes, then samples the desktop
# process tree with wish2_measure.py.
#
# Usage (under xvfb-run): BDM_LINUX_BIN=/path/to/desktop [BDM_HOST_BIN=/path/to/host] tests/linux/wish2_load.sh
# BDM_HOST_BIN defaults to BDM_LINUX_BIN (on Windows one executable is both).
# Exit 0 = pass. No retries.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="${BDM_LINUX_BIN:?set BDM_LINUX_BIN}"
HOST="${BDM_HOST_BIN:-$APP}"
PROFILE="$(mktemp -d /tmp/bdm-wish2-load.XXXX)"
export BLOOD_DM_HOME="$PROFILE"
ROOT="$PROFILE/www"; mkdir -p "$ROOT" "$PROFILE/Downloads"
cleanup() { jobs -p | xargs -r kill 2>/dev/null; rm -rf "$PROFILE"; }
trap cleanup EXIT

for i in 1 2 3 4 5 6; do python3 "$HERE/lib/make_fixture.py" "$ROOT/load-$i.bin" $((64 * 1024 * 1024)); done
python3 "$HERE/lib/range_server.py" --root "$ROOT" > "$PROFILE/port" &
sleep 0.5
PORT="$(awk '{print $2}' "$PROFILE/port")"

"$APP" > /dev/null 2> "$PROFILE/app.stderr" &
APP_PID=$!
sleep 3
kill -0 $APP_PID 2>/dev/null || { echo "FAIL: desktop exited during startup"; exit 1; }

node "$HERE/lib/nm_download.mjs" "$HOST" "$PORT" "$PROFILE/Downloads" 6 || { echo "FAIL: could not hand 6 downloads to the app"; exit 1; }
sleep 5

staged_bytes() { find "$PROFILE" -name '.blooddm-*.part' -printf '%s\n' 2>/dev/null | awk '{s+=$1} END {print s+0}'; }
b0="$(staged_bytes)"
python3 "$HERE/wish2_measure.py" resources --mode load --seconds 60 --warmup 0 --cpu-limit 10 --mem-limit 150 --memory rss
rc=$?
b1="$(staged_bytes)"
echo "staged bytes before=$b0 after=$b1"
if [ "$b1" -le "$b0" ]; then echo "FAIL: staged downloads did not progress during sampling"; rc=1; fi
kill -0 $APP_PID 2>/dev/null || { echo "FAIL: desktop exited during load"; rc=1; }
# Decision 7: prove 10 Hz UI updates from the screen recording.
if [ -n "${BDM_PROGRESS_RECTS:-}" ]; then
  python3 "$HERE/wish2_refresh.py" --seconds 10 --rects "$BDM_PROGRESS_RECTS" || rc=1
else
  echo "FAIL: BDM_PROGRESS_RECTS not set (six progress-bar rectangles, see spec W2-2c)"; rc=1
fi
exit $rc
