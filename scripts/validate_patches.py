#!/usr/bin/env python3
"""Offline lint: verify patches/series <-> manifest.json parity and patch metadata."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REQUIRED_KEYS = {"description", "origin", "version", "license"}


def main() -> int:
    series_path = ROOT / "patches/series"
    manifest_path = ROOT / "patches/manifest.json"
    patches_root = ROOT / "patches"

    series = [
        line.strip()
        for line in series_path.read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    manifest = json.loads(manifest_path.read_text())
    errors = []

    if len(series) != len(set(series)):
        errors.append("Duplicate entries detected in patches/series")

    series_set = set(series)
    manifest_set = set(manifest.keys())
    for extra in sorted(series_set - manifest_set):
        errors.append(f"In series but missing from manifest.json: {extra}")
    for extra in sorted(manifest_set - series_set):
        errors.append(f"In manifest.json but missing from series: {extra}")

    on_disk = {str(p.relative_to(patches_root)) for p in patches_root.rglob("*.patch")}
    for orphan in sorted(on_disk - series_set):
        errors.append(f"Patch file on disk not listed in series: {orphan}")

    for rel in series:
        p = patches_root / rel
        if not p.is_file():
            errors.append(f"Missing patch file: {rel}")
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if "@@" not in text or ("--- " not in text and "+++ " not in text):
            errors.append(f"Not a valid unified diff: {rel}")
        meta = manifest.get(rel, {})
        missing_keys = REQUIRED_KEYS - set(meta.keys())
        if missing_keys:
            errors.append(f"Manifest entry {rel} missing keys: {sorted(missing_keys)}")
        for k in REQUIRED_KEYS:
            if k in meta and not str(meta[k]).strip():
                errors.append(f"Manifest entry {rel} has empty {k}")

    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"OK: {len(series)} patch(es) validated (1:1 series/manifest/disk parity).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
