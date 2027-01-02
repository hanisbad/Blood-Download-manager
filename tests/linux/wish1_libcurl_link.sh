#!/usr/bin/env bash
# Wish 1 / W1-5: the Linux build dynamically links the system libcurl.so.4,
# and no copy of libcurl is bundled next to the binary.
# Decision (Researcher add-on): Linux BDM uses system libcurl through a C shim.
# libcurl is a system dependency and must not be bundled. Windows keeps WinHTTP.
#
# Usage: bash tests/linux/wish1_libcurl_link.sh [dist/linux/blooddm]
set -uo pipefail
BIN="${1:-${BDM_BIN:-dist/linux/blooddm}}"
[ -f "$BIN" ] || { echo "FAIL: $BIN not found"; exit 1; }
DIR="$(dirname "$(readlink -f "$BIN")")"
fail=0

if ! command -v readelf >/dev/null; then echo "FAIL: readelf missing (install binutils)"; exit 1; fi
needed="$(readelf -d "$BIN" | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p')"
echo "NEEDED: $(echo $needed)"
if echo "$needed" | grep -qx 'libcurl.so.4'; then echo "PASS: NEEDED contains libcurl.so.4"; else echo "FAIL: libcurl.so.4 not in NEEDED"; fail=1; fi

# The dynamic loader must resolve libcurl to a system location, not a bundled one.
resolved="$(ldd "$BIN" 2>/dev/null | awk '/libcurl\.so\.4/ {print $3}')"
echo "ldd libcurl: ${resolved:-not found}"
case "$resolved" in
  /lib/*|/usr/lib/*|/lib64/*|/usr/lib64/*) echo "PASS: libcurl resolved from a system directory" ;;
  "") echo "FAIL: ldd does not resolve libcurl.so.4"; fail=1 ;;
  *) echo "FAIL: libcurl resolved outside system directories: $resolved"; fail=1 ;;
esac

bundled="$(find "$DIR" -maxdepth 3 \( -name 'libcurl*' -o -name 'libssl.so*' -o -name 'libcrypto.so*' \) -print)"
if [ -n "$bundled" ]; then echo "FAIL: bundled library copies found:"; echo "$bundled"; fail=1; else echo "PASS: no bundled libcurl/OpenSSL copies under $DIR"; fi

rpath="$(readelf -d "$BIN" | grep -E 'RPATH|RUNPATH' || true)"
if [ -n "$rpath" ]; then echo "NOTE: binary has RPATH/RUNPATH: $rpath"; fi
if echo "$rpath" | grep -Eq '\$ORIGIN|\.'; then echo "FAIL: RPATH/RUNPATH points at the binary's own folder"; fail=1; fi

[ $fail -eq 0 ] && echo "WISH1 LIBCURL LINK: PASS" || echo "WISH1 LIBCURL LINK: FAIL"
exit $fail
