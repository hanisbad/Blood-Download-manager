#!/usr/bin/env bash
# Wish 1 / W1-1: Linux build and unit tests, Blood pinned to 0.0.25.
# Run from the BDM repository root. Exit 0 = pass. No retries.
set -uo pipefail
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_TOOLCHAIN=0.0.25
export BLOOD_CC="${BLOOD_CC:-clang}"
export BLOOD_NO_VERDICT_CACHE=1

v="$(blood --version 2>/dev/null | head -n1)"
case "$v" in *"0.0.25"*) echo "toolchain: $v";; *) echo "FAIL: need Blood 0.0.25, found: $v"; exit 1;; esac

fail=0
run() {
  echo "=== $*"
  "$@" > /tmp/bdm-step.log 2>&1; rc=$?
  tail -n 3 /tmp/bdm-step.log
  if [ $rc -ne 0 ]; then echo "FAIL: $* (exit $rc)"; rg -o 'undefined symbol: \S+' /tmp/bdm-step.log | sort -u | head -40; fail=1
  else echo "PASS: $*"; fi
}
run blood test vendor/bloodbridge
run blood check src
run blood test src
run blood build src
# Zero warnings is required for BloodBridge; for BDM it is an open question. Report only.
if rg -qi 'warning:' /tmp/bdm-step.log; then echo "NOTE: build log contains warnings"; fi
mkdir -p dist/linux
if [ ! -e dist/linux/blooddm ]; then
  if [ -x src/blooddm ]; then cp src/blooddm dist/linux/blooddm
  elif [ -x blooddm ]; then cp blooddm dist/linux/blooddm
  fi
fi
if [ -x dist/linux/blooddm ]; then echo "PASS: dist/linux/blooddm exists"; else echo "FAIL: dist/linux/blooddm missing (Linux binary must be dist/linux/blooddm)"; fail=1; fi
exit $fail
