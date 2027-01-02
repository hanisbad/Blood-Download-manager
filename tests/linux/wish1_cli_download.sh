#!/usr/bin/env bash
# Wish 1 / W1-2: CLI download check.
# Runs: BDM --get URL PATH 8 <sha256>  5 times over HTTP and 5 times over HTTPS
# against a local range-capable origin, with a deterministic 256 MiB fixture.
#
# Usage: BDM_BIN=/path/to/linux/BloodDM tests/linux/wish1_cli_download.sh
# Optional: RUNS=5 (per scheme), SIZE=268435456, OUT_DIR=...
# Exit 0 = pass, non-zero = fail. No retries.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="${BDM_BIN:-}"
RUNS="${RUNS:-5}"
SIZE="${SIZE:-268435456}"
CONN=8
[ -n "$BIN" ] && [ -x "$BIN" ] || { echo "FAIL: set BDM_BIN to the Linux BDM executable"; exit 2; }
BIN="$(readlink -f "$BIN")"

WORK="$(mktemp -d "${OUT_DIR:-/tmp}/bdm-wish1-cli.XXXX")"
HTTP_PID=""; HTTPS_PID=""
cleanup() {
  [ -n "$HTTP_PID" ] && kill "$HTTP_PID" 2>/dev/null
  [ -n "$HTTPS_PID" ] && kill "$HTTPS_PID" 2>/dev/null
  rm -rf "$WORK"
}
trap cleanup EXIT

fail=0
note() { echo "$*"; }
bad() { echo "FAIL: $*"; fail=1; }

# 1. Fixture: deterministic bytes, see lib/make_fixture.py
mkdir -p "$WORK/root" "$WORK/out"
python3 "$HERE/lib/make_fixture.py" "$WORK/root/fixture-256mib.bin" "$SIZE" || { echo "FAIL: fixture"; exit 1; }
SHA="$(sha256sum "$WORK/root/fixture-256mib.bin" | cut -d' ' -f1)"
note "fixture size=$SIZE sha256=$SHA"

# 2. TLS: fresh self-signed RSA-2048 cert for localhost / 127.0.0.1, valid 2 days.
openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 2 \
  -keyout "$WORK/key.pem" -out "$WORK/cert.pem" -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" >/dev/null 2>&1 || { echo "FAIL: openssl"; exit 1; }

python3 "$HERE/lib/range_server.py" --root "$WORK/root" > "$WORK/http.port" &
HTTP_PID=$!
python3 "$HERE/lib/range_server.py" --root "$WORK/root" --tls-cert "$WORK/cert.pem" --tls-key "$WORK/key.pem" > "$WORK/https.port" &
HTTPS_PID=$!
for i in $(seq 1 50); do
  [ -s "$WORK/http.port" ] && [ -s "$WORK/https.port" ] && break
  sleep 0.1
done
HP="$(awk '{print $2}' "$WORK/http.port")"
SP="$(awk '{print $2}' "$WORK/https.port")"
[ -n "$HP" ] && [ -n "$SP" ] || { echo "FAIL: servers did not start"; exit 1; }

# Server self-test: ranges work, and HTTPS is rejected without the CA.
code="$(curl -s -o /dev/null -w '%{http_code}' -r 0-9 "http://127.0.0.1:$HP/fixture-256mib.bin")"
[ "$code" = 206 ] || { echo "FAIL: HTTP origin does not serve ranges (got $code)"; exit 1; }
code="$(curl -s --cacert "$WORK/cert.pem" -o /dev/null -w '%{http_code}' -r 0-9 "https://127.0.0.1:$SP/fixture-256mib.bin")"
[ "$code" = 206 ] || { echo "FAIL: HTTPS origin does not serve ranges (got $code)"; exit 1; }

# Trust: this script generates its own certificate and supplies it only through
# SSL_CERT_FILE. The C shim passes that value to libcurl as CURLOPT_CAINFO.
# Nothing is installed in the system certificate store.

run_one() { # scheme url dest [extra env assignments...]
  local scheme="$1" url="$2" dest="$3"; shift 3
  local t0 t1 rc got
  rm -f "$dest"
  t0=$(date +%s%N)
  env "$@" timeout 300 "$BIN" --get "$url" "$dest" "$CONN" "$SHA" > "$WORK/stdout.txt" 2> "$WORK/stderr.txt"
  rc=$?
  t1=$(date +%s%N)
  if [ $rc -ne 0 ]; then bad "$scheme run: exit $rc; stdout: $(tr '\n' ' ' < "$WORK/stdout.txt") stderr: $(head -c 300 "$WORK/stderr.txt")"; return; fi
  [ -f "$dest" ] || { bad "$scheme run: exit 0 but $dest missing"; return; }
  got="$(sha256sum "$dest" | cut -d' ' -f1)"
  [ "$got" = "$SHA" ] || { bad "$scheme run: sha256 $got != $SHA"; return; }
  [ "$(stat -c %s "$dest")" = "$SIZE" ] || { bad "$scheme run: size mismatch"; return; }
  note "PASS $scheme run: $(( (t1 - t0) / 1000000 )) ms, sha256 ok"
}

for i in $(seq 1 "$RUNS"); do
  run_one "http#$i" "http://127.0.0.1:$HP/fixture-256mib.bin" "$WORK/out/http-$i.bin"
done
for i in $(seq 1 "$RUNS"); do
  run_one "https#$i" "https://127.0.0.1:$SP/fixture-256mib.bin" "$WORK/out/https-$i.bin" "SSL_CERT_FILE=$WORK/cert.pem"
done

# 3. Negative TLS check (W1-2b): SSL_CERT_FILE unset, untrusted self-signed cert.
# HTTPS must fail (exit 1) and leave no output or staging file.
mkdir -p "$WORK/untrusted"
env -u SSL_CERT_FILE timeout 300 "$BIN" --get "https://127.0.0.1:$SP/fixture-256mib.bin" "$WORK/untrusted/untrusted.bin" "$CONN" "$SHA" >/dev/null 2>&1
rc=$?
untrusted_left="$(find "$WORK/untrusted" -mindepth 1 | wc -l)"
if [ $rc -ne 1 ] || [ "$untrusted_left" -ne 0 ]; then bad "untrusted HTTPS certificate: exit $rc (want 1), leftover files $untrusted_left (want 0)"; else note "PASS untrusted certificate rejected (exit $rc)"; fi

# 4. Existing destination must not be overwritten (Windows CLI contract: destination is new).
printf 'keep-me\n' > "$WORK/out/existing.bin"
timeout 300 "$BIN" --get "http://127.0.0.1:$HP/fixture-256mib.bin" "$WORK/out/existing.bin" "$CONN" "$SHA" >/dev/null 2>&1
rc=$?
if [ $rc -eq 0 ] || [ "$(cat "$WORK/out/existing.bin")" != "keep-me" ]; then bad "existing destination was overwritten or reported success (exit $rc)"; else note "PASS existing destination kept (exit $rc)"; fi

# 5. Wrong checksum: exit 1 and no published output (README: failed CLI downloads discard temporary files).
BADSHA="0000000000000000000000000000000000000000000000000000000000000000"
rm -f "$WORK/out/badsha.bin"
timeout 300 "$BIN" --get "http://127.0.0.1:$HP/fixture-256mib.bin" "$WORK/out/badsha.bin" "$CONN" "$BADSHA" >/dev/null 2>&1
rc=$?
left="$(find "$WORK/out" -maxdepth 1 \( -name 'badsha.bin' -o -name '.blooddm-*' \) | wc -l)"
if [ $rc -ne 1 ] || [ "$left" -ne 0 ]; then bad "wrong checksum: exit $rc (want 1), leftover files $left (want 0)"; else note "PASS wrong checksum rejected and cleaned"; fi

# 6. Invalid arguments: exit 2.
timeout 60 "$BIN" --get "http://127.0.0.1:$HP/fixture-256mib.bin" "$WORK/out/bad-conn.bin" 33 >/dev/null 2>&1
rc=$?
[ $rc -eq 2 ] && note "PASS connection limit 33 rejected (exit 2)" || bad "connection limit 33: exit $rc (want 2)"

if [ $fail -eq 0 ]; then echo "WISH1 CLI: PASS"; else echo "WISH1 CLI: FAIL"; fi
exit $fail
