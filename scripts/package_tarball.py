#!/usr/bin/env python3
"""Package BirdieBrowser tarball with uBlock Origin, AutoConfig, policies, and launcher."""

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_addon(key: str, label: str, dest_xpi: pathlib.Path) -> None:
    tc = json.loads((ROOT / "config/toolchains.json").read_text())
    addon = tc[key]
    dest_xpi.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {label} {addon['version']} from {addon['url']}")
    req = urllib.request.Request(addon["url"], headers={"User-Agent": "birdiebrowser-pkg/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest_xpi, "wb") as out:
        shutil.copyfileobj(resp, out)
    got = sha256_file(dest_xpi)
    if got != addon["sha256"]:
        raise RuntimeError(f"{label} SHA-256 mismatch: expected {addon['sha256']}, got {got}")
    print(f"Verified {label} SHA-256: {got} ({dest_xpi.stat().st_size} bytes)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--objdir", required=True)
    ap.add_argument("--mozconfig", required=True)
    ap.add_argument("--isa", choices=("x86-64-v2", "x86-64-v3"), required=True)
    ap.add_argument("--out-dir", default="dist")
    args = ap.parse_args()

    src = pathlib.Path(args.src).resolve()
    objdir = pathlib.Path(args.objdir).resolve()
    out_dir = pathlib.Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["MOZCONFIG"] = str(pathlib.Path(args.mozconfig).resolve())
    env["MACH_BUILD_PYTHON_NATIVE_PACKAGE_SOURCE"] = "pip"

    print("=== Running mach package ===")
    subprocess.run(["./mach", "package"], cwd=src, env=env, check=True)

    dist_dir = objdir / "dist"
    archives = sorted(
        p for p in (
            list(dist_dir.glob("birdiebrowser-*.linux-x86_64.tar.*"))
            + list(dist_dir.glob("firefox-*.linux-x86_64.tar.*"))
        )
        if p.name.endswith((".tar.xz", ".tar.bz2", ".tar.gz"))
    )
    stage = out_dir / "_stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)

    app_dir = stage / "birdiebrowser"
    if archives:
        pkg = archives[0]
        print(f"Extracting {pkg}")
        subprocess.run(["tar", "-xf", str(pkg), "-C", str(stage)], check=True)
        extracted = [p for p in stage.iterdir() if p.is_dir()]
        assert len(extracted) == 1, f"Expected 1 top dir in package, got {extracted}"
        if extracted[0] != app_dir:
            extracted[0].rename(app_dir)
    else:
        fallback = dist_dir / "birdiebrowser"
        if not fallback.is_dir():
            fallback = dist_dir / "firefox"
        assert fallback.is_dir(), f"No packaged tarball or dist dir found in {dist_dir}"
        shutil.copytree(fallback, app_dir, symlinks=True)

    shutil.copy2(ROOT / "config/birdie.cfg", app_dir / "birdie.cfg")
    prefs_dir = app_dir / "defaults/pref"
    prefs_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "config/defaults/pref/local-settings.js", prefs_dir / "local-settings.js")

    dist_meta = app_dir / "distribution"
    dist_meta.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "config/distribution/policies.json", dist_meta / "policies.json")
    fetch_addon("ublock_origin", "uBlock Origin", dist_meta / "extensions/uBlock0@raymondhill.net.xpi")
    fetch_addon("firefox_oled", "OLED theme", dist_meta / "extensions/firefox-oled@oled.firefox.xpi")

    shutil.copy2(ROOT / "package/birdiebrowser.sh", app_dir / "birdiebrowser.sh")
    (app_dir / "birdiebrowser.sh").chmod(0o755)
    shutil.copy2(ROOT / "package/birdiebrowser.desktop", app_dir / "birdiebrowser.desktop")

    for leftover in app_dir.rglob("*.dbg"):
        leftover.unlink(missing_ok=True)
    bin_path = app_dir / "birdiebrowser"
    if not bin_path.exists():
        alt = app_dir / "firefox"
        assert alt.exists(), f"Missing main binary in {app_dir}"
        bin_path = alt

    ver = (ROOT / "FIREFOX_VERSION").read_text().strip()
    rev = (ROOT / "REVISION").read_text().strip()
    tar_name = f"birdiebrowser-{ver}-r{rev}-linux-{args.isa}.tar.xz"
    tar_path = out_dir / tar_name
    print(f"Creating {tar_path} ...")
    subprocess.run(
        ["tar", "-C", str(stage), "-cJf", str(tar_path), "birdiebrowser"],
        env={**env, "XZ_OPT": "-T0 -6"},
        check=True,
    )
    sha = sha256_file(tar_path)
    (out_dir / f"{tar_name}.sha256").write_text(f"{sha}  {tar_name}\n")

    libxul = app_dir / "libxul.so"
    print("=== Package Summary ===")
    print(f"  Tarball   : {tar_path} ({tar_path.stat().st_size / 1048576:.1f} MiB)")
    print(f"  SHA-256   : {sha}")
    if libxul.exists():
        print(f"  libxul.so : {libxul.stat().st_size / 1048576:.1f} MiB")
    print(f"  Binary    : {bin_path.name} ({bin_path.stat().st_size / 1048576:.2f} MiB)")
    shutil.rmtree(stage, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
