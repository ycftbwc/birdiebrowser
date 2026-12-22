#!/usr/bin/env python3
"""Apply patches/series cleanly to an extracted Firefox source tree."""

import argparse
import hashlib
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


def extract_patched_files(patch_path: pathlib.Path) -> set[str]:
    touched: set[str] = set()
    for line in patch_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("+++ ") or line.startswith("--- "):
            raw = line[4:].split("\t", 1)[0].strip()
            if raw == "/dev/null":
                continue
            if raw.startswith("a/") or raw.startswith("b/"):
                raw = raw[2:]
            if raw:
                touched.add(raw)
    return touched


def refresh_vendored_cargo_checksums(src: pathlib.Path, touched_files: set[str]) -> None:
    rust_root = (src / "third_party/rust").resolve()
    crates: dict[pathlib.Path, set[str]] = {}

    for rel in sorted(touched_files):
        if not rel.startswith("third_party/rust/"):
            continue
        target = (src / rel).resolve()
        cur = target.parent
        crate_dir = None
        while cur == rust_root or rust_root in cur.parents:
            if (cur / ".cargo-checksum.json").is_file():
                crate_dir = cur
                break
            if cur == rust_root:
                break
            cur = cur.parent
        if crate_dir is None:
            continue
        crate_rel = target.relative_to(crate_dir).as_posix()
        crates.setdefault(crate_dir, set()).add(crate_rel)

    for crate_dir, crate_rels in sorted(crates.items()):
        checksum_path = crate_dir / ".cargo-checksum.json"
        data = json.loads(checksum_path.read_text(encoding="utf-8"))
        files = data.get("files")
        if not isinstance(files, dict):
            raise RuntimeError(f"Expected 'files' dict in {checksum_path}")
        rel_crate = crate_dir.relative_to(src).as_posix()
        for crate_rel in sorted(crate_rels):
            target = crate_dir / crate_rel
            if target.is_file():
                new_sha = hashlib.sha256(target.read_bytes()).hexdigest()
                old_sha = files.get(crate_rel, "<new>")
                files[crate_rel] = new_sha
                print(
                    f"Updated .cargo-checksum.json in {rel_crate}: "
                    f"{crate_rel} ({old_sha[:12]} -> {new_sha[:12]})"
                )
            else:
                files.pop(crate_rel, None)
                print(f"Removed deleted entry from .cargo-checksum.json in {rel_crate}: {crate_rel}")
        checksum_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")

        for f_rel, expected_sha in sorted(files.items()):
            f_path = crate_dir / f_rel
            if not f_path.is_file():
                raise RuntimeError(f"Missing file listed in {checksum_path}: {f_rel}")
            actual_sha = hashlib.sha256(f_path.read_bytes()).hexdigest()
            if actual_sha != expected_sha:
                raise RuntimeError(
                    f"Checksum mismatch in {checksum_path} for {f_rel}: "
                    f"expected {expected_sha}, got {actual_sha}"
                )
        print(f"Verified {len(files)} checksum(s) in {rel_crate}/.cargo-checksum.json")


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
    touched_files: set[str] = set()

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
            touched_files |= extract_patched_files(ppath)
            print(f"[{idx:02d}/{len(series):02d}] OK   {rel}")

    if not failures and not args.dry_run:
        refresh_vendored_cargo_checksums(src, touched_files)

    if args.failures_out:
        pathlib.Path(args.failures_out).write_text(json.dumps(failures, indent=2) + "\n")

    if failures:
        print(f"Patch series failed: {len(failures)} / {len(series)} patch(es).", file=sys.stderr)
        return 1
    print(f"Applied {len(series)} patch(es) cleanly (fuzz=0).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
