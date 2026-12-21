#!/usr/bin/env python3
"""Download, SHA-256 verify, and extract official Mozilla Firefox source tarball."""

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def lookup_sha256(version: str, rel_path: str) -> str:
    url = f"https://archive.mozilla.org/pub/firefox/releases/{version}/SHA256SUMS"
    req = urllib.request.Request(url, headers={"User-Agent": "birdiebrowser-fetch/1.0"})
    text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == rel_path:
            return parts[0]
    raise RuntimeError(f"Checksum for {rel_path} not found in {url}")


def download(url: str, dest: pathlib.Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "birdiebrowser-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=300) as resp, open(dest, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        last_pct = -1
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if total > 0:
                pct = int(done * 100 / total)
                if pct >= last_pct + 20:
                    print(f"  {pct}% ({done / 1048576:.1f}/{total / 1048576:.1f} MiB)", flush=True)
                    last_pct = pct


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default=(ROOT / "FIREFOX_VERSION").read_text().strip())
    ap.add_argument("--dest", default="build/src")
    ap.add_argument("--cache-dir", default="build/downloads")
    ap.add_argument("--keep-tarball", action="store_true")
    args = ap.parse_args()

    tc = json.loads((ROOT / "config/toolchains.json").read_text())
    rel_tar = f"source/firefox-{args.version}.source.tar.xz"
    url = f"https://archive.mozilla.org/pub/firefox/releases/{args.version}/{rel_tar}"
    if args.version == tc.get("firefox_version") and tc.get("firefox_source_sha256"):
        expected = tc["firefox_source_sha256"]
    else:
        expected = lookup_sha256(args.version, rel_tar)

    tar_path = pathlib.Path(args.cache_dir) / f"firefox-{args.version}.source.tar.xz"
    if not tar_path.exists() or sha256_file(tar_path) != expected:
        print(f"Downloading {url}")
        download(url, tar_path)
        got = sha256_file(tar_path)
        if got != expected:
            raise SystemExit(f"SHA-256 mismatch: expected {expected}, got {got}")
    print(f"Verified SHA-256: {expected}")

    dest = pathlib.Path(args.dest)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    print(f"Extracting {tar_path} -> {dest}")
    subprocess.run(
        ["tar", "-xf", str(tar_path), "--strip-components=1", "-C", str(dest)],
        check=True,
    )
    if not args.keep_tarball:
        tar_path.unlink(missing_ok=True)
    print("Source extraction complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
