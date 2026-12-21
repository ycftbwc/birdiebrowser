#!/usr/bin/env python3
"""Transfer intermediate CI build state via chunked GitHub draft Release assets."""

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import time
import urllib.error
import urllib.request

CHUNK_BYTES = 1800 * 1024 * 1024  # 1800 MiB (< 2 GiB GitHub release asset limit)


def api_headers(token: str, content_type: str = "application/json") -> dict[str, str]:
    h = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "birdiebrowser-ci-state/1.0",
    }
    if content_type:
        h["Content-Type"] = content_type
    return h


def gh_json(method: str, url: str, token: str, body: dict | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=api_headers(token))
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except Exception:
            return exc.code, {"message": raw}


def get_or_create_release(repo: str, tag: str, token: str, create: bool):
    st, rel = gh_json("GET", f"https://api.github.com/repos/{repo}/releases/tags/{tag}", token)
    if st == 200 and isinstance(rel, dict):
        return rel
    st, rels = gh_json("GET", f"https://api.github.com/repos/{repo}/releases?per_page=50", token)
    if st == 200 and isinstance(rels, list):
        for item in rels:
            if item.get("tag_name") == tag:
                return item
    if not create:
        return None
    st, created = gh_json(
        "POST",
        f"https://api.github.com/repos/{repo}/releases",
        token,
        {"tag_name": tag, "name": tag, "body": "Temporary CI build state (auto-deleted)", "draft": True},
    )
    if st not in (200, 201) or not isinstance(created, dict):
        raise RuntimeError(f"Failed creating draft release {tag}: HTTP {st} {created}")
    return created


def upload_asset(upload_url_tmpl: str, path: pathlib.Path, token: str) -> None:
    upload_base = upload_url_tmpl.split("{", 1)[0]
    url = f"{upload_base}?name={path.name}"
    size = path.stat().st_size
    for attempt in range(3):
        try:
            with open(path, "rb") as f:
                req = urllib.request.Request(
                    url,
                    data=f,
                    method="POST",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/vnd.github+json",
                        "Content-Type": "application/octet-stream",
                        "Content-Length": str(size),
                        "User-Agent": "birdiebrowser-ci-state/1.0",
                    },
                )
                with urllib.request.urlopen(req, timeout=900) as resp:
                    if resp.status in (200, 201):
                        print(f"Uploaded {path.name} ({size / 1048576:.1f} MiB)")
                        return
        except Exception as exc:
            if attempt == 2:
                raise
            print(f"Upload retry for {path.name}: {exc}", flush=True)
            time.sleep(5 * (attempt + 1))


def cmd_upload(args: argparse.Namespace) -> int:
    token = os.environ["GITHUB_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]
    rel = get_or_create_release(repo, args.tag, token, create=True)
    assert rel is not None

    for asset in rel.get("assets", []):
        if asset["name"].startswith(args.prefix + "."):
            gh_json("DELETE", asset["url"], token)

    stage_dir = pathlib.Path(args.tmp_dir)
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)

    tar_cmd = ["tar", "-C", args.root, "--use-compress-program=zstd -T0 -3", "-cf", "-"] + args.paths
    split_cmd = ["split", "-b", str(CHUNK_BYTES), "-d", "-a", "3", "-", str(stage_dir / f"{args.prefix}.tar.zst.part")]

    print(f"Archiving {args.paths} from {args.root} -> {args.tag}/{args.prefix}.tar.zst.part*")
    t0 = time.time()
    p_tar = subprocess.Popen(tar_cmd, stdout=subprocess.PIPE)
    p_split = subprocess.Popen(split_cmd, stdin=p_tar.stdout)
    assert p_tar.stdout is not None
    p_tar.stdout.close()
    rc_split = p_split.wait()
    rc_tar = p_tar.wait()
    if rc_tar != 0 or rc_split != 0:
        raise RuntimeError(f"tar/split failed: tar={rc_tar}, split={rc_split}")
    print(f"Archive created in {time.time() - t0:.1f}s")

    parts = sorted(stage_dir.glob(f"{args.prefix}.tar.zst.part*"))
    total_bytes = sum(p.stat().st_size for p in parts)
    print(f"Uploading {len(parts)} chunk(s), total {total_bytes / 1048576:.1f} MiB")
    for p in parts:
        upload_asset(rel["upload_url"], p, token)
        p.unlink()
    shutil.rmtree(stage_dir, ignore_errors=True)
    return 0


def cmd_download(args: argparse.Namespace) -> int:
    token = os.environ["GITHUB_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]
    rel = get_or_create_release(repo, args.tag, token, create=False)
    if rel is None:
        raise RuntimeError(f"Draft release tag not found: {args.tag}")
    parts = sorted(
        [a for a in rel.get("assets", []) if a["name"].startswith(args.prefix + ".tar.zst.part")],
        key=lambda x: x["name"],
    )
    if not parts:
        raise RuntimeError(f"No assets matching {args.prefix}.tar.zst.part* in {args.tag}")

    out_root = pathlib.Path(args.root)
    out_root.mkdir(parents=True, exist_ok=True)
    print(f"Downloading & extracting {len(parts)} chunk(s) from {args.tag}/{args.prefix} -> {out_root}")
    t0 = time.time()
    p_tar = subprocess.Popen(
        ["tar", "--use-compress-program=zstd -d", "-xf", "-", "-C", str(out_root)],
        stdin=subprocess.PIPE,
    )
    assert p_tar.stdin is not None
    try:
        for asset in parts:
            print(f"  streaming {asset['name']} ({asset['size'] / 1048576:.1f} MiB)", flush=True)
            req = urllib.request.Request(
                asset["url"],
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/octet-stream",
                    "User-Agent": "birdiebrowser-ci-state/1.0",
                },
            )
            with urllib.request.urlopen(req, timeout=900) as resp:
                while True:
                    buf = resp.read(1024 * 1024)
                    if not buf:
                        break
                    p_tar.stdin.write(buf)
    finally:
        p_tar.stdin.close()
    rc = p_tar.wait()
    if rc != 0:
        raise RuntimeError(f"tar extract failed with rc={rc}")
    print(f"Restored state in {time.time() - t0:.1f}s")
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    token = os.environ["GITHUB_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]
    rel = get_or_create_release(repo, args.tag, token, create=False)
    if rel is None:
        print(f"State tag {args.tag} not present (nothing to delete).")
        return 0
    st, _ = gh_json("DELETE", f"https://api.github.com/repos/{repo}/releases/{rel['id']}", token)
    print(f"Deleted draft release {args.tag}: HTTP {st}")
    return 0 if st in (200, 204, 404) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upload")
    u.add_argument("--tag", required=True)
    u.add_argument("--prefix", default="state")
    u.add_argument("--root", required=True)
    u.add_argument("--paths", nargs="+", required=True)
    u.add_argument("--tmp-dir", default="/tmp/ci_state_chunks")
    u.set_defaults(func=cmd_upload)
    d = sub.add_parser("download")
    d.add_argument("--tag", required=True)
    d.add_argument("--prefix", default="state")
    d.add_argument("--root", required=True)
    d.set_defaults(func=cmd_download)
    dl = sub.add_parser("delete")
    dl.add_argument("--tag", required=True)
    dl.set_defaults(func=cmd_delete)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
