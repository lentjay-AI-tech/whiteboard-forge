#!/usr/bin/env python3
"""WhiteboardForge watchdog (Gene Dodaro seat) — clean-room, stdlib only.

Checks the local server health endpoint (GET <WF_API>/api/options, default
http://127.0.0.1:8766); if down, starts server.py as a detached subprocess
and re-checks. Also verifies forge.py imports (in a subprocess, so a broken
forge cannot wedge the watchdog) and counts its features. Writes
watchdog-state.json atomically next to this file (override with --state).

A healthy server is never killed, restarted, or signalled — this module
contains no kill/terminate path at all. --once runs one check and exits
0 (healthy + forge ok) or 1; without it, checks repeat every --interval.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_BASE = "http://127.0.0.1:8766"
FEATURE_ATTRS = ("STYLES", "TEMPLATES", "GOOGLE_VOICES", "CHANNEL_VOICES",
                 "PEN_MODES", "LANGUAGES")


def api_base(base=None):
    return (base or os.environ.get("WF_API") or DEFAULT_BASE).rstrip("/")


# Local API only: never route through http_proxy env vars.
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def health_check(base=None, timeout=2.0, opener=_DIRECT_OPENER):
    """GET /api/health (fallback /api/options on 404). Returns {ok, status, detail}."""
    for path in ("/api/health", "/api/options"):
        url = api_base(base) + path
        try:
            with opener(urllib.request.Request(url, headers={"Accept": "application/json"}),
                        timeout=timeout) as resp:
                resp.read(65536)
                return {"ok": 200 <= resp.status < 300, "status": resp.status, "detail": url}
        except urllib.error.HTTPError as e:
            if e.code == 404 and path == "/api/health":
                continue  # older server without a health endpoint
            return {"ok": False, "status": e.code, "detail": f"{url}: HTTP {e.code}"}
        except (urllib.error.URLError, OSError) as e:
            return {"ok": False, "status": None, "detail": f"{url}: {e}"}


def count_features(counts):
    """Sum a {attr: count} mapping into one feature total (pure, testable)."""
    return sum(int(v) for v in counts.values())


_FORGE_PROBE = (
    "import json,sys; sys.path.insert(0, sys.argv[1]); import forge;"
    "attrs=%r;"
    "print(json.dumps({a: len(getattr(forge, a)) for a in attrs if hasattr(forge, a)}))"
    % (FEATURE_ATTRS,)
)


def forge_check(root=ROOT, timeout=15.0, runner=subprocess.run):
    """Import forge.py in a subprocess; return {ok, counts, feature_count, error}."""
    try:
        proc = runner([sys.executable, "-c", _FORGE_PROBE, str(root)],
                      capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ok": False, "counts": {}, "feature_count": 0, "error": str(e)}
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        return {"ok": False, "counts": {}, "feature_count": 0,
                "error": tail[-1] if tail else f"exit {proc.returncode}"}
    try:
        counts = json.loads(proc.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError) as e:
        return {"ok": False, "counts": {}, "feature_count": 0, "error": f"bad probe output: {e}"}
    return {"ok": bool(counts), "counts": counts,
            "feature_count": count_features(counts), "error": None}


def start_server(root=ROOT, popen=subprocess.Popen):
    """Start server.py detached; return its pid. Caller re-checks health."""
    proc = popen([sys.executable, str(Path(root) / "server.py")],
                 cwd=str(root), stdout=subprocess.DEVNULL,
                 stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                 start_new_session=True)
    return proc.pid


def write_state(state, state_path):
    state_path = Path(state_path)
    tmp = state_path.with_name(state_path.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    tmp.replace(state_path)  # atomic on same filesystem
    return state_path


def check_once(base=None, root=ROOT, state_path=None, start_if_down=True,
               health_fn=health_check, starter_fn=start_server,
               forge_fn=forge_check, wait_seconds=5.0, sleep=time.sleep):
    """One watchdog pass. Healthy server: starter is never called, nothing killed."""
    base = api_base(base)
    root = Path(root)
    state_path = Path(state_path) if state_path else root / "watchdog-state.json"
    before = health_fn(base)
    action, pid, after = "none", None, before
    if not before["ok"]:
        if start_if_down:
            try:
                pid = starter_fn(root)
            except OSError as e:
                action, after = "start_failed", {**before, "detail": f"start failed: {e}"}
            else:
                deadline = time.monotonic() + wait_seconds
                after = health_fn(base)
                while not after["ok"] and time.monotonic() < deadline:
                    sleep(0.25)
                    after = health_fn(base)
                action = "started" if after["ok"] else "start_failed"
        else:
            action = "down_no_start"
    forge = forge_fn(root)
    state = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "base": base,
        "healthy_before": before["ok"],
        "healthy_after": after["ok"],
        "health": after,
        "action": action,
        "started_pid": pid,
        "forge": forge,
        "ok": bool(after["ok"] and forge["ok"]),
    }
    write_state(state, state_path)
    return state


def main(argv=None):
    ap = argparse.ArgumentParser(description="WhiteboardForge watchdog")
    ap.add_argument("--once", action="store_true", help="one check, then exit 0/1")
    ap.add_argument("--interval", type=float, default=30.0, help="seconds between checks")
    ap.add_argument("--base", default=None, help="API base (default env WF_API or :8766)")
    ap.add_argument("--root", default=str(ROOT), help="whiteboard-forge directory")
    ap.add_argument("--state", default=None, help="state file (default <root>/watchdog-state.json)")
    ap.add_argument("--no-start", action="store_true", help="report only; never start server.py")
    args = ap.parse_args(argv)
    while True:
        state = check_once(base=args.base, root=args.root, state_path=args.state,
                           start_if_down=not args.no_start)
        print(json.dumps({k: state[k] for k in
                          ("checked_at", "base", "healthy_after", "action", "ok")}))
        if args.once:
            return 0 if state["ok"] else 1
        try:
            time.sleep(max(1.0, args.interval))
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    sys.exit(main())
