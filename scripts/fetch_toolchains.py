#!/usr/bin/env python3
"""Download and extract pinned Mozilla Taskcluster toolchains and PGO profdata."""

import argparse
import concurrent.futures
import json
import pathlib
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]


def fetch_and_extract(name: str, url: str, out_dir: pathlib.Path, archive_dir: pathlib.Path) -> None:
    filename = url.rsplit("/", 1)[-1]
    arc = archive_dir / f"{name}-{filename}"
    print(f"[{name}] downloading {url}", flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": "birdiebrowser-tc/1.0"})
    with urllib.request.urlopen(req, timeout=600) as resp, open(arc, "wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    print(f"[{name}] extracting {arc.name} ({arc.stat().st_size / 1048576:.1f} MiB)", flush=True)
    if arc.name.endswith(".tar.zst"):
        subprocess.run(["tar", "--zstd", "-xf", str(arc), "-C", str(out_dir)], check=True)
    else:
        subprocess.run(["tar", "-xf", str(arc), "-C", str(out_dir)], check=True)
    arc.unlink(missing_ok=True)


def find_bin(tc_dir: pathlib.Path, rel_candidates: list[str]) -> str | None:
    for rel in rel_candidates:
        p = tc_dir / rel
        if p.exists():
            return str(p)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default="build/toolchains")
    ap.add_argument("--minimal", action="store_true", help="Fetch only artifacts flagged minimal")
    ap.add_argument("--only", nargs="*", help="Fetch only named artifacts")
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()

    tc = json.loads((ROOT / "config/toolchains.json").read_text())
    base = tc["taskcluster_base_url"].rstrip("/")
    out_dir = pathlib.Path(args.dest).resolve()
    arc_dir = out_dir / "_archives"
    out_dir.mkdir(parents=True, exist_ok=True)
    arc_dir.mkdir(parents=True, exist_ok=True)

    items = []
    for name, meta in tc["artifacts"].items():
        if args.only and name not in args.only:
            continue
        if args.minimal and not meta.get("minimal", False):
            continue
        url = f"{base}/{meta['task']}/artifacts/{meta['artifact']}"
        items.append((name, url))

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        futs = [ex.submit(fetch_and_extract, n, u, out_dir, arc_dir) for n, u in items]
        for f in futs:
            f.result()

    if arc_dir.exists():
        arc_dir.rmdir()

    print("=== Toolchain summary ===")
    checks = {
        "clang": ["clang/bin/clang"],
        "ld.lld": ["clang/bin/ld.lld"],
        "rustc": ["rustc/bin/rustc"],
        "cargo": ["rustc/bin/cargo"],
        "node": ["node/bin/node"],
        "cbindgen": ["cbindgen/cbindgen"],
        "nasm": ["nasm/nasm"],
        "pkgconf": ["pkgconf/pkgconf", "pkgconf/bin/pkgconf", "pkgconf/pkg-config"],
        "terser": ["terser/node_modules/.bin/terser", "terser/bin/terser", "terser/terser"],
        "profdata": ["merged.profdata"],
        "jarlog": ["en-US.log"],
        "sysroot": ["sysroot-x86_64-linux-gnu/usr/include/stdlib.h"],
    }
    missing = []
    for label, cands in checks.items():
        found = find_bin(out_dir, cands)
        print(f"  {label:10s}: {found or 'MISSING'}")
        if found and label in ("clang", "ld.lld", "rustc", "node"):
            ver = subprocess.run([found, "--version"], text=True, capture_output=True).stdout.splitlines()
            if ver:
                print(f"              {ver[0]}")
        if not found and (not args.only or label in args.only):
            missing.append(label)
    if missing:
        print(f"WARNING: expected items not at default paths: {missing}", file=sys.stderr)
        print("Top-level entries in toolchain dir:", sorted(p.name for p in out_dir.iterdir()))
        for m in missing:
            sub = out_dir / m
            if sub.is_dir():
                print(f"  Contents of {m}/:", sorted(str(p.relative_to(out_dir)) for p in sub.rglob("*") if p.is_file())[:10])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
