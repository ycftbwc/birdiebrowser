#!/usr/bin/env python3
"""Check Mozilla product-details for newer Firefox stable releases and bump pins."""

import argparse
import json
import pathlib
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "birdiebrowser-update/1.0"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace"))


def version_tuple(v: str) -> tuple[int, ...]:
    nums = []
    for part in v.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        nums.append(int(digits) if digits else 0)
    return tuple(nums)


def lookup_sha256(version: str, rel_path: str) -> str:
    url = f"https://archive.mozilla.org/pub/firefox/releases/{version}/SHA256SUMS"
    text = urllib.request.urlopen(url, timeout=30).read().decode("utf-8", "replace")
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == rel_path:
            return parts[0]
    raise RuntimeError(f"{rel_path} not found in {url}")


def bump_version(new_ver: str) -> None:
    tag = "FIREFOX_" + new_ver.replace(".", "_") + "_RELEASE"
    ref = fetch_json(f"https://api.github.com/repos/mozilla-firefox/firefox/git/ref/tags/{tag}")
    obj = ref["object"]
    if obj["type"] == "tag":
        obj = fetch_json(obj["url"])["object"]
    rev = obj["sha"]

    ship = fetch_json(
        f"https://firefox-ci-tc.services.mozilla.com/api/index/v1/task/"
        f"gecko.v2.mozilla-release.shippable.revision.{rev}.firefox.linux64-opt"
    )
    ship_tid = ship["taskId"]
    tdef = fetch_json(f"https://firefox-ci-tc.services.mozilla.com/api/queue/v1/task/{ship_tid}")
    fetches = json.loads(tdef["payload"]["env"]["MOZ_FETCHES"])
    wanted = {
        "public/build/clang.tar.zst": "clang",
        "public/build/rustc.tar.zst": "rustc",
        "public/build/sysroot-x86_64-linux-gnu.tar.zst": "sysroot",
        "public/build/node.tar.zst": "node",
        "public/build/cbindgen.tar.zst": "cbindgen",
        "public/build/nasm.tar.zst": "nasm",
        "public/build/pkgconf.tar.zst": "pkgconf",
        "public/build/terser.tar.zst": "terser",
        "public/build/profdata.tar.xz": "profdata",
    }
    by_name = {}
    for f in fetches:
        art = f["artifact"]
        if art in wanted:
            by_name[wanted[art]] = {"task": f["task"], "artifact": art, "minimal": True}

    tc_path = ROOT / "config/toolchains.json"
    tc = json.loads(tc_path.read_text())
    tc["firefox_version"] = new_ver
    tc["firefox_revision"] = rev
    tc["firefox_source_url"] = f"https://archive.mozilla.org/pub/firefox/releases/{new_ver}/source/firefox-{new_ver}.source.tar.xz"
    tc["firefox_source_sha256"] = lookup_sha256(new_ver, f"source/firefox-{new_ver}.source.tar.xz")
    tc["firefox_binary_url"] = f"https://archive.mozilla.org/pub/firefox/releases/{new_ver}/linux-x86_64/en-US/firefox-{new_ver}.tar.xz"
    tc["firefox_binary_sha256"] = lookup_sha256(new_ver, f"linux-x86_64/en-US/firefox-{new_ver}.tar.xz")
    tc["taskcluster_shippable_task"] = ship_tid
    for k, v in by_name.items():
        tc["artifacts"][k] = v

    tc_path.write_text(json.dumps(tc, indent=2) + "\n")
    (ROOT / "FIREFOX_VERSION").write_text(new_ver + "\n")
    (ROOT / "FIREFOX_REVISION").write_text(rev + "\n")
    (ROOT / "REVISION").write_text("1\n")
    print(f"Bumped to Firefox {new_ver} ({rev}), task {ship_tid}, updated {len(by_name)} artifacts.")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bump", default="", help="Update pins to this Firefox version")
    args = ap.parse_args()
    if args.bump:
        bump_version(args.bump)
        return 0
    current = (ROOT / "FIREFOX_VERSION").read_text().strip()
    versions = fetch_json("https://product-details.mozilla.org/1.0/firefox_versions.json")
    latest = versions["LATEST_FIREFOX_VERSION"]
    print(json.dumps({
        "current": current,
        "latest": latest,
        "release_date": versions.get("LAST_RELEASE_DATE", ""),
        "update_available": version_tuple(latest) > version_tuple(current),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
