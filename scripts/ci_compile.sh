#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="${1:?src dir required}"
OBJ_DIR="${2:?obj dir required}"
MOZCONFIG_PATH="${3:?mozconfig path required}"
SLICE_SECONDS="${4:-16200}"  # 4.5 hours default (< 6h runner limit)

export MOZCONFIG="$(realpath "$MOZCONFIG_PATH")"
export MACH_BUILD_PYTHON_NATIVE_PACKAGE_SOURCE=system
export CARGO_INCREMENTAL=0

DONE_FLAG="${OBJ_DIR}/.compile_done"
if [ -f "$DONE_FLAG" ]; then
  echo "Compile already complete (${DONE_FLAG} exists)."
  exit 0
fi

cd "$SRC_DIR"

if [ ! -f "${OBJ_DIR}/.export_done" ]; then
  echo "=== Running mach build pre-export export ==="
  ./mach build pre-export export
  touch "${OBJ_DIR}/.export_done"
fi

# Collect all compile prerequisites BEFORE toolkit/library/build/target (libxul.so ThinLTO link)
TARGETS="$(python3 - "$OBJ_DIR" <<'PYEOF'
import pathlib, re, sys
obj = pathlib.Path(sys.argv[1])
root_mk = obj / "root.mk"
if not root_mk.exists():
    sys.exit(0)
text = root_mk.read_text(encoding="utf-8", errors="replace")
text = re.sub(r"\\\n\s*", " ", text)
deps = []
for line in text.splitlines():
    if re.match(r"^(?:toolkit/library/build/target|recurse_compile)\s*:", line):
        _, rhs = line.split(":", 1)
        for tok in rhs.split():
            if tok == "toolkit/library/build/target" or tok.startswith("$"):
                continue
            if tok not in deps:
                deps.append(tok)
deps = [t for t in deps if not t.endswith("toolkit/library/build/target") and "syms" not in t and "browser/app/" not in t]
print(" ".join(deps))
PYEOF
)"

if [ -z "$TARGETS" ]; then
  echo "Checking Makefile database for pre-link compile targets..."
  TARGETS="$(make -C "$OBJ_DIR" -np -f Makefile 2>/dev/null | python3 -c '
import sys
for line in sys.stdin.read().splitlines():
    if line.startswith("recurse_compile:"):
        rhs = line.split(":", 1)[1].split()
        out = [t for t in rhs if "toolkit/library/build/" not in t and "browser/app/" not in t]
        if out:
            print(" ".join(out))
            break
')"
fi

JOBS="$(nproc)"
echo "=== Time-boxed compile slice: timeout=${SLICE_SECONDS}s, jobs=${JOBS} ==="
T0="$(date +%s)"
set +e
if [ -n "$TARGETS" ]; then
  TARGET_COUNT="$(echo "$TARGETS" | wc -w)"
  echo "Building ${TARGET_COUNT} pre-link compile targets (excluding libxul.so ThinLTO link)."
  # shellcheck disable=SC2086
  timeout --signal=INT "${SLICE_SECONDS}" make -C "$OBJ_DIR" -j"${JOBS}" $TARGETS
  RC=$?
else
  echo "WARNING: could not isolate pre-link targets; falling back to time-boxed ./mach build compile"
  timeout --signal=INT "${SLICE_SECONDS}" ./mach build compile
  RC=$?
fi
set -e
ELAPSED="$(( $(date +%s) - T0 ))"
echo "Slice finished in ${ELAPSED}s with rc=${RC}"

if [ "$RC" -eq 0 ]; then
  touch "$DONE_FLAG"
  echo "=== Pre-link compile COMPLETED ==="
  exit 0
elif [ "$RC" -eq 124 ] || [ "$RC" -eq 130 ]; then
  echo "=== Compile slice hit time box (${SLICE_SECONDS}s); state ready to resume ==="
  exit 0
else
  echo "ERROR: compile failed with rc=${RC}" >&2
  exit "$RC"
fi
