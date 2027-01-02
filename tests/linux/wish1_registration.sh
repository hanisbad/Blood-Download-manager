#!/usr/bin/env bash
# Wish 1 / W1-3b: --connect-chrome / --connect-firefox write valid Linux manifests,
# and --disconnect-* remove only BDM's own manifests.
#
# Decision 5: --connect-chrome covers native installs of Google Chrome, Chromium,
# Microsoft Edge and Brave, each in its own Linux NativeMessagingHosts folder.
# --connect-firefox covers Firefox. Snap and Flatpak browsers are out of scope for v1.
#
# Usage: BDM_BIN=dist/linux/blooddm bash tests/linux/wish1_registration.sh
# Runs against a throwaway HOME. Exit 0 = pass, 1 = fail. No retries.
set -uo pipefail
BIN="${BDM_BIN:-}"
[ -n "$BIN" ] && [ -x "$BIN" ] || { echo "FAIL: set BDM_BIN"; exit 2; }
BIN="$(readlink -f "$BIN")"
HOST_NAME="org.blooddm.bridge"
CHROME_ID="macpeeljecjfhgmoalgpfckgnjemkdfb"
FIREFOX_ID="blooddm@example.invalid"

T="$(mktemp -d /tmp/bdm-wish1-reg.XXXX)"
trap 'rm -rf "$T"' EXIT
export HOME="$T/home"
export BLOOD_DM_HOME="$T/profile"
mkdir -p "$HOME" "$BLOOD_DM_HOME"
# XDG_CONFIG_HOME points elsewhere on purpose: these browsers use fixed paths under $HOME.
export XDG_CONFIG_HOME="$T/xdg-should-not-be-used"

# Per-user manifest folders for native (deb/rpm/tarball) installs.
declare -A CHROMIUM_DIRS=(
  [chrome]="$HOME/.config/google-chrome/NativeMessagingHosts"
  [chromium]="$HOME/.config/chromium/NativeMessagingHosts"
  [edge]="$HOME/.config/microsoft-edge/NativeMessagingHosts"
  [brave]="$HOME/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts"
)
FIREFOX="$HOME/.mozilla/native-messaging-hosts/$HOST_NAME.json"

fail=0
bad() { echo "FAIL: $*"; fail=1; }
ok() { echo "PASS $*"; }

check_manifest() { # file browser(chrome|firefox)
  python3 - "$1" "$2" "$BIN" "$HOST_NAME" "$CHROME_ID" "$FIREFOX_ID" <<'PY'
import json, os, stat, sys
f, browser, exe, name, cid, fid = sys.argv[1:]
if not os.path.isfile(f):
    print("missing", f); sys.exit(1)
try:
    m = json.load(open(f, encoding="utf-8"))
except Exception as e:
    print("invalid JSON:", e); sys.exit(1)
errs = []
if m.get("name") != name: errs.append("name=%r" % m.get("name"))
if m.get("type") != "stdio": errs.append("type=%r" % m.get("type"))
p = m.get("path")
if not isinstance(p, str) or not os.path.isabs(p): errs.append("path not absolute: %r" % p)
elif os.path.realpath(p) != os.path.realpath(exe): errs.append("path %r does not resolve to %r" % (p, exe))
elif not os.stat(p).st_mode & stat.S_IXUSR: errs.append("path not executable")
if not isinstance(m.get("description"), str) or not m["description"].strip(): errs.append("description missing")
if browser == "firefox":
    if m.get("allowed_extensions") != [fid]: errs.append("allowed_extensions=%r" % m.get("allowed_extensions"))
    if "allowed_origins" in m: errs.append("firefox manifest has allowed_origins")
else:
    if m.get("allowed_origins") != ["chrome-extension://%s/" % cid]: errs.append("allowed_origins=%r" % m.get("allowed_origins"))
    if "allowed_extensions" in m: errs.append("chromium manifest has allowed_extensions")
if errs:
    print("; ".join(errs)); sys.exit(1)
PY
}

timeout 60 "$BIN" --connect-chrome >"$T/o" 2>&1; rc=$?
[ $rc -eq 0 ] && ok "--connect-chrome exit 0" || bad "--connect-chrome exit $rc: $(head -c 200 "$T/o")"
for b in chrome chromium edge brave; do
  f="${CHROMIUM_DIRS[$b]}/$HOST_NAME.json"
  if msg="$(check_manifest "$f" chrome)"; then ok "$b manifest $f valid"; else bad "$b manifest: $msg"; fi
done
[ -e "$XDG_CONFIG_HOME" ] && bad "wrote under XDG_CONFIG_HOME" || ok "nothing written under XDG_CONFIG_HOME"

timeout 60 "$BIN" --connect-firefox >"$T/o" 2>&1; rc=$?
[ $rc -eq 0 ] && ok "--connect-firefox exit 0" || bad "--connect-firefox exit $rc: $(head -c 200 "$T/o")"
if msg="$(check_manifest "$FIREFOX" firefox)"; then ok "firefox manifest $FIREFOX valid"; else bad "firefox manifest: $msg"; fi

timeout 60 "$BIN" --connect-chrome >/dev/null 2>&1; rc=$?
n=0; for b in chrome chromium edge brave; do check_manifest "${CHROMIUM_DIRS[$b]}/$HOST_NAME.json" chrome >/dev/null && n=$((n+1)); done
if [ $rc -eq 0 ] && [ $n -eq 4 ]; then ok "second --connect-chrome keeps 4 valid manifests"; else bad "second --connect-chrome rc=$rc, valid manifests $n/4"; fi

timeout 60 "$BIN" --disconnect-chrome >/dev/null 2>&1; rc=$?
left=0; for b in chrome chromium edge brave; do [ -e "${CHROMIUM_DIRS[$b]}/$HOST_NAME.json" ] && left=$((left+1)); done
[ $rc -eq 0 ] && [ $left -eq 0 ] && ok "--disconnect-chrome removed all 4 Chromium-family manifests" || bad "--disconnect-chrome rc=$rc, manifests left $left"
[ -e "$FIREFOX" ] && ok "disconnect-chrome left the Firefox manifest alone" || bad "disconnect-chrome removed the Firefox manifest"
timeout 60 "$BIN" --disconnect-firefox >/dev/null 2>&1; rc=$?
[ $rc -eq 0 ] && [ ! -e "$FIREFOX" ] && ok "--disconnect-firefox removed firefox manifest" || bad "--disconnect-firefox rc=$rc, manifest still present=$( [ -e "$FIREFOX" ] && echo yes || echo no)"
timeout 60 "$BIN" --disconnect-chrome >/dev/null 2>&1; rc=$?
[ $rc -eq 0 ] && ok "repeated --disconnect-chrome exit 0" || bad "repeated --disconnect-chrome exit $rc"

# A foreign manifest in each Chromium-family folder must be left untouched.
for b in chrome chromium edge brave; do
  f="${CHROMIUM_DIRS[$b]}/$HOST_NAME.json"
  mkdir -p "$(dirname "$f")"
  printf '{"name":"org.blooddm.bridge","type":"stdio","path":"/opt/other/blooddm","description":"other","allowed_origins":["chrome-extension://%s/"]}\n' "$CHROME_ID" > "$f"
done
declare -A BEFORE
for b in chrome chromium edge brave; do BEFORE[$b]="$(sha256sum "${CHROMIUM_DIRS[$b]}/$HOST_NAME.json" | cut -d' ' -f1)"; done
timeout 60 "$BIN" --connect-chrome >/dev/null 2>&1
timeout 60 "$BIN" --disconnect-chrome >/dev/null 2>&1
for b in chrome chromium edge brave; do
  f="${CHROMIUM_DIRS[$b]}/$HOST_NAME.json"
  after="$( [ -f "$f" ] && sha256sum "$f" | cut -d' ' -f1 || echo missing)"
  [ "${BEFORE[$b]}" = "$after" ] && ok "foreign $b manifest left untouched" || bad "foreign $b manifest changed or removed"
done

[ -d "$XDG_CONFIG_HOME" ] && bad "XDG_CONFIG_HOME directory created" || true
if [ $fail -eq 0 ]; then echo "WISH1 REGISTRATION: PASS"; else echo "WISH1 REGISTRATION: FAIL"; fi
exit $fail
