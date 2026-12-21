#!/usr/bin/env python3
"""Apply patches/series cleanly to an extracted Firefox source tree."""

import argparse
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_series(series_path: pathlib.Path) -> list[str]:
    return [
        raw.strip()
        for raw in series_path.read_text().splitlines()
        if raw.strip() and not raw.strip().startswith("#")
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="build/src")
    ap.add_argument("--series", default=str(ROOT / "patches/series"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--continue-on-error", action="store_true")
    ap.add_argument("--failures-out", default="")
    args = ap.parse_args()

    src = pathlib.Path(args.src).resolve()
    patches_root = pathlib.Path(args.series).resolve().parent
    series = load_series(pathlib.Path(args.series))
    failures = []

    for idx, rel in enumerate(series, 1):
        ppath = patches_root / rel
        if not ppath.is_file():
            err = f"Missing patch file: {ppath}"
            print(f"[{idx:02d}/{len(series):02d}] FAIL {rel}: {err}", file=sys.stderr)
            failures.append({"patch": rel, "error": err})
            if not args.continue_on_error:
                break
            continue

        cmd = ["patch", "-p1", "--batch", "--forward", "--fuzz=0", "-i", str(ppath)]
        if args.dry_run:
            cmd.append("--dry-run")
        res = subprocess.run(cmd, cwd=src, text=True, capture_output=True)
        if res.returncode != 0:
            detail = (res.stdout + "\n" + res.stderr).strip()
            print(f"[{idx:02d}/{len(series):02d}] FAIL {rel}\n{detail}", file=sys.stderr)
            failures.append({"patch": rel, "error": detail[:2000]})
            if not args.continue_on_error:
                break
        else:
            print(f"[{idx:02d}/{len(series):02d}] OK   {rel}")

    if args.failures_out:
        pathlib.Path(args.failures_out).write_text(json.dumps(failures, indent=2) + "\n")

    if failures:
        print(f"Patch series failed: {len(failures)} / {len(series)} patch(es).", file=sys.stderr)
        return 1
    print(f"Applied {len(series)} patch(es) cleanly (fuzz=0).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
