#!/usr/bin/env python3
"""Run Speedometer 3.1, JetStream 2.2, and MotionMark 1.3 via W3C WebDriver (geckodriver)."""

import argparse
import functools
import http.server
import json
import pathlib
import shutil
import socket
import socketserver
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A002
        pass


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class WebDriver:
    def __init__(self, base_url: str, binary: str, args: list[str], profile_dir: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.session_id = ""
        payload = {
            "capabilities": {
                "alwaysMatch": {
                    "browserName": "firefox",
                    "moz:firefoxOptions": {
                        "binary": binary,
                        "args": args + ["-profile", profile_dir],
                    },
                }
            }
        }
        res = self._req("POST", "/session", payload, timeout=120)
        self.session_id = res["value"]["sessionId"]

    def _req(self, method: str, path: str, body=None, timeout: float = 120.0) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"WebDriver {method} {path} HTTP {e.code}: {e.read().decode('utf-8','replace')[:500]}")

    def navigate(self, url: str) -> None:
        self._req("POST", f"/session/{self.session_id}/url", {"url": url}, timeout=120)

    def execute_js(self, script: str, timeout: float = 300.0):
        res = self._req(
            "POST",
            f"/session/{self.session_id}/execute/sync",
            {"script": script, "args": []},
            timeout=timeout,
        )
        return res.get("value")

    def close(self) -> None:
        if self.session_id:
            try:
                self._req("DELETE", f"/session/{self.session_id}", timeout=20)
            except Exception:
                pass


def wait_port(port: int, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"geckodriver did not listen on port {port}")


def run_suite_once(suite: str, base_http: str, binary: str, geckodriver: str, headless: bool) -> float:
    port = free_port()
    prof = tempfile.mkdtemp(prefix=f"bench-{suite}-")
    pathlib.Path(prof, "user.js").write_text(
        'user_pref("browser.shell.checkDefaultBrowser", false);\n'
        'user_pref("datareporting.policy.dataSubmissionPolicyBypassNotification", true);\n'
        'user_pref("browser.aboutwelcome.enabled", false);\n'
        'user_pref("app.update.enabled", false);\n'
    )
    gd_proc = subprocess.Popen(
        [geckodriver, "--port", str(port), "--log", "fatal"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    drv = None
    try:
        wait_port(port)
        args = ["--headless"] if headless else ["--width=1280", "--height=800"]
        drv = WebDriver(f"http://127.0.0.1:{port}", binary, args, prof)

        if suite == "speedometer3":
            drv.navigate(f"{base_http}/speedometer/index.html?startAutomatically=true")
            deadline = time.time() + 300
            while time.time() < deadline:
                val = drv.execute_js(
                    "const el = document.querySelector('.summary .score') || document.querySelector('#result-number');"
                    "if (el && el.textContent.trim()) return parseFloat(el.textContent.trim());"
                    "return null;"
                )
                if isinstance(val, (int, float)) and val > 0:
                    return float(val)
                time.sleep(2)
            raise TimeoutError("Speedometer 3 did not finish in 300s")

        elif suite == "jetstream2":
            drv.navigate(f"{base_http}/jetstream/index.html")
            time.sleep(2)
            drv.execute_js(
                "if (typeof JetStream !== 'undefined' && JetStream.start) JetStream.start();"
                "else { const b = document.querySelector('.button, #start'); if (b) b.click(); }"
            )
            deadline = time.time() + 480
            while time.time() < deadline:
                val = drv.execute_js(
                    "const el = document.querySelector('#result-summary .score');"
                    "if (el && el.textContent.trim()) return parseFloat(el.textContent.trim());"
                    "return null;"
                )
                if isinstance(val, (int, float)) and val > 0:
                    return float(val)
                time.sleep(3)
            raise TimeoutError("JetStream 2 did not finish in 480s")

        elif suite == "motionmark":
            drv.navigate(f"{base_http}/motionmark/index.html")
            time.sleep(2)
            drv.execute_js(
                "if (typeof benchmarkController !== 'undefined' && benchmarkController.startBenchmark) "
                "benchmarkController.startBenchmark();"
                "else { const b = document.querySelector('button.start-button, #intro .button'); if (b) b.click(); }"
            )
            deadline = time.time() + 420
            while time.time() < deadline:
                val = drv.execute_js(
                    "const el = document.querySelector('.score-container .score') || document.querySelector('#results .score');"
                    "if (el && el.textContent.trim()) return parseFloat(el.textContent.trim());"
                    "return null;"
                )
                if isinstance(val, (int, float)) and val > 0:
                    return float(val)
                time.sleep(3)
            raise TimeoutError("MotionMark 1.3 did not finish in 420s")

        raise ValueError(f"Unknown suite: {suite}")
    finally:
        if drv:
            drv.close()
        gd_proc.terminate()
        try:
            gd_proc.wait(timeout=5)
        except Exception:
            gd_proc.kill()
        shutil.rmtree(prof, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite-dir", required=True)
    ap.add_argument("--geckodriver", required=True)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--suites", nargs="+", default=["speedometer3", "jetstream2", "motionmark"])
    ap.add_argument("--target", action="append", required=True, help="label=/path/to/binary")
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--out-md", required=True)
    args = ap.parse_args()

    http_port = free_port()
    handler = functools.partial(QuietHandler, directory=args.suite_dir)
    srv = ThreadingHTTPServer(("127.0.0.1", http_port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_http = f"http://127.0.0.1:{http_port}"

    suite_dirs = {"speedometer3": "speedometer", "jetstream2": "jetstream", "motionmark": "motionmark"}
    results: dict[str, dict] = {}
    for spec in args.target:
        label, binary = spec.split("=", 1)
        results[label] = {}
        for suite in args.suites:
            if not (pathlib.Path(args.suite_dir) / suite_dirs.get(suite, suite) / "index.html").exists():
                print(f"SKIP {suite}: suite directory missing", file=sys.stderr)
                continue
            headless = suite != "motionmark"
            scores = []
            for i in range(args.runs):
                print(f"[{label}] {suite} run {i+1}/{args.runs} ...", flush=True)
                try:
                    sc = run_suite_once(suite, base_http, binary, args.geckodriver, headless)
                    scores.append(sc)
                    print(f"  -> {sc:.2f}", flush=True)
                except Exception as exc:
                    print(f"  ERROR: {exc}", file=sys.stderr, flush=True)
            if scores:
                results[label][suite] = {
                    "runs": scores,
                    "median": statistics.median(scores),
                    "mean": statistics.mean(scores),
                    "stdev": statistics.stdev(scores) if len(scores) > 1 else 0.0,
                }
            else:
                results[label][suite] = {"runs": [], "error": "all runs failed"}

    srv.shutdown()
    pathlib.Path(args.out_json).write_text(json.dumps(results, indent=2) + "\n")

    lines = ["# BirdieBrowser Headless Benchmark Results", ""]
    labels = list(results.keys())
    lines.append("| Suite | " + " | ".join(labels) + " |")
    lines.append("|---|" + "|".join(["---"] * len(labels)) + "|")
    for suite in args.suites:
        row = [suite]
        for lbl in labels:
            entry = results[lbl].get(suite, {})
            if "median" in entry:
                row.append(f"{entry['median']:.2f} (±{entry['stdev']:.2f}, n={len(entry['runs'])})")
            else:
                row.append("FAILED")
        lines.append("| " + " | ".join(row) + " |")
    md = "\n".join(lines) + "\n"
    pathlib.Path(args.out_md).write_text(md)
    print("\n" + md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
