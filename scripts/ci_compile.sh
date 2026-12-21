#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(realpath "${1:?src dir required}")"
OBJ_DIR="$(realpath "${2:?obj dir required}")"
MOZCONFIG_PATH="$(realpath "${3:?mozconfig path required}")"
SLICE_SECONDS="${4:-16200}"  # 4.5 hours default (< 6h runner limit)

export MOZCONFIG="$MOZCONFIG_PATH"
export MACH_BUILD_PYTHON_NATIVE_PACKAGE_SOURCE=pip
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

# Inject idempotent birdie_prelink target into ${OBJ_DIR}/root.mk to build all
# pre_compile_targets and compile_targets EXCEPT libxul.so (toolkit/library/build/target)
# and anything that transitively depends on it, so the final ThinLTO link stays isolated.
if ! grep -q '^birdie_prelink:' "${OBJ_DIR}/root.mk"; then
  python3 - "${OBJ_DIR}/root.mk" <<'PYEOF'
import pathlib, re, sys

root_mk = pathlib.Path(sys.argv[1])
raw = root_mk.read_text(encoding="utf-8", errors="replace")
joined = re.sub(r"\\\n\s*", " ", raw)

rev_deps: dict[str, set[str]] = {}
for line in joined.splitlines():
    s = line.strip()
    if not s or s.startswith("#") or ":" not in s or "=" in s.split(":", 1)[0]:
        continue
    lhs, rhs = s.split(":", 1)
    if rhs.startswith("="):
        continue
    targets = [t for t in lhs.split() if t and not t.startswith("$") and t != ".PHONY"]
    deps = [d for d in rhs.split() if d and not d.startswith("$") and d != "|"]
    for t in targets:
        for d in deps:
            rev_deps.setdefault(d, set()).add(t)

seeds = {
    "toolkit/library/build/target",
    "toolkit/library/build/syms",
    "browser/app/target",
    "ipc/app/target",
}
excluded = set(seeds)
stack = list(seeds)
while stack:
    cur = stack.pop()
    for parent in rev_deps.get(cur, ()):
        if parent not in excluded and not parent.startswith("recurse_"):
            excluded.add(parent)
            stack.append(parent)

excluded_list = sorted(excluded)
print(f"Excluding {len(excluded_list)} link/post-link target(s) from birdie_prelink: {excluded_list[:20]}")

rule = (
    "\n# BirdieBrowser pre-link target (excludes libxul.so ThinLTO link)\n"
    ".PHONY: birdie_prelink\n"
    "birdie_prelink: export NO_RECURSE_MAKELEVEL=1\n"
    f"birdie_prelink: $(pre_compile_targets) $(filter-out {' '.join(excluded_list)},$(compile_targets))\n"
)
root_mk.write_text(raw + rule, encoding="utf-8")
PYEOF
fi

JOBS="$(nproc)"
echo "=== Time-boxed compile slice: timeout=${SLICE_SECONDS}s, jobs=${JOBS} ==="
T0="$(date +%s)"
set +e
timeout --signal=INT "${SLICE_SECONDS}" ./mach build -j"${JOBS}" birdie_prelink
RC=$?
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
