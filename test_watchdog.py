#!/usr/bin/env python3
"""Tests for watchdog.py, mcp_server.py (via subprocess stdio) and the JS SDK.
Stdlib only; all servers are ephemeral localhost fakes, state in temp dirs.
Run: python3 -m unittest test_watchdog -v   (from this directory)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import watchdog  # noqa: E402

TOOL_NAMES = ["whiteboardforge_options", "whiteboardforge_render",
              "whiteboardforge_jobs", "whiteboardforge_projects",
              "whiteboardforge_storyboard", "whiteboardforge_edit"]


class FakeAPI:
    """Ephemeral HTTP API recording requests; replies JSON per path."""

    def __init__(self, replies=None):
        self.requests = []
        self.replies = replies or {}
        outer = self

        class H(BaseHTTPRequestHandler):
            def _reply(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                outer.requests.append((self.command, self.path,
                                       json.loads(body) if body else None))
                payload = outer.replies.get(self.path, {"ok": True, "path": self.path})
                status, payload = payload if isinstance(payload, tuple) else (200, payload)
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = _reply
            do_POST = _reply

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(
            target=lambda: self.server.serve_forever(poll_interval=0.05), daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def closed_base():
    with FakeAPI() as api:
        return api.base  # port closed again on exit


class HealthCheckTests(unittest.TestCase):
    def test_healthy_endpoint_ok(self):
        with FakeAPI({"/api/health": {"ok": True}}) as api:
            result = watchdog.health_check(api.base)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 200)
        self.assertEqual(api.requests, [("GET", "/api/health", None)])

    def test_health_falls_back_to_options_on_404(self):
        with FakeAPI({"/api/health": (404, {"error": "not found"}),
                      "/api/options": {"styles": ["whiteboard"]}}) as api:
            result = watchdog.health_check(api.base)
        self.assertTrue(result["ok"])
        self.assertEqual([r[1] for r in api.requests], ["/api/health", "/api/options"])

    def test_down_endpoint_not_ok(self):
        result = watchdog.health_check(closed_base(), timeout=1.0)
        self.assertFalse(result["ok"])
        self.assertIsNone(result["status"])


class CheckOnceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "watchdog-state.json"
        self.forge_ok = lambda root: {"ok": True, "counts": {"STYLES": 2},
                                      "feature_count": 2, "error": None}

    def tearDown(self):
        self.tmp.cleanup()

    def test_healthy_never_starts_or_kills(self):
        calls = []
        state = watchdog.check_once(
            base="http://127.0.0.1:8766", root=self.tmp.name, state_path=self.state,
            health_fn=lambda base: {"ok": True, "status": 200, "detail": "up"},
            starter_fn=lambda root: calls.append(root) or 123,
            forge_fn=self.forge_ok)
        self.assertEqual(calls, [])  # starter untouched on a healthy server
        self.assertEqual(state["action"], "none")
        self.assertIsNone(state["started_pid"])
        self.assertTrue(state["ok"])
        on_disk = json.loads(self.state.read_text())
        self.assertEqual(on_disk["action"], "none")
        self.assertTrue(on_disk["healthy_before"] and on_disk["healthy_after"])

    def test_down_starts_server_and_rechecks(self):
        health = iter([{"ok": False, "status": None, "detail": "down"},
                       {"ok": True, "status": 200, "detail": "up"}])
        started = []
        state = watchdog.check_once(
            base="http://127.0.0.1:8766", root=self.tmp.name, state_path=self.state,
            health_fn=lambda base: next(health),
            starter_fn=lambda root: started.append(root) or 4242,
            forge_fn=self.forge_ok, wait_seconds=1.0, sleep=lambda s: None)
        self.assertEqual(len(started), 1)
        self.assertEqual(state["action"], "started")
        self.assertEqual(state["started_pid"], 4242)
        self.assertFalse(state["healthy_before"])
        self.assertTrue(state["healthy_after"] and state["ok"])

    def test_down_no_start_reports_only(self):
        state = watchdog.check_once(
            base="http://127.0.0.1:8766", root=self.tmp.name, state_path=self.state,
            start_if_down=False,
            health_fn=lambda base: {"ok": False, "status": None, "detail": "down"},
            starter_fn=lambda root: self.fail("starter must not run with --no-start"),
            forge_fn=self.forge_ok)
        self.assertEqual(state["action"], "down_no_start")
        self.assertFalse(state["ok"])

    def test_start_failure_is_recorded_not_raised(self):
        state = watchdog.check_once(
            base="http://127.0.0.1:8766", root=self.tmp.name, state_path=self.state,
            health_fn=lambda base: {"ok": False, "status": None, "detail": "down"},
            starter_fn=lambda root: (_ for _ in ()).throw(OSError("no server.py")),
            forge_fn=self.forge_ok)
        self.assertEqual(state["action"], "start_failed")
        self.assertIn("no server.py", state["health"]["detail"])
        self.assertFalse(state["ok"])

    def test_unhealthy_forge_fails_overall_ok(self):
        state = watchdog.check_once(
            base="http://127.0.0.1:8766", root=self.tmp.name, state_path=self.state,
            health_fn=lambda base: {"ok": True, "status": 200, "detail": "up"},
            starter_fn=lambda root: self.fail("healthy server must not be touched"),
            forge_fn=lambda root: {"ok": False, "counts": {}, "feature_count": 0,
                                   "error": "ImportError"})
        self.assertTrue(state["healthy_after"])
        self.assertFalse(state["ok"])


class ForgeCheckTests(unittest.TestCase):
    def test_count_features_pure(self):
        self.assertEqual(watchdog.count_features({"STYLES": 8, "TEMPLATES": 10}), 18)
        self.assertEqual(watchdog.count_features({}), 0)

    def test_forge_import_and_feature_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "forge.py").write_text(
                "STYLES={'a':1,'b':2}\nTEMPLATES={'x':[]}\n"
                "GOOGLE_VOICES=[1,2,3]\nCHANNEL_VOICES={'default':'Kore'}\n")
            result = watchdog.forge_check(tmp)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"], {"STYLES": 2, "TEMPLATES": 1,
                                            "GOOGLE_VOICES": 3, "CHANNEL_VOICES": 1})
        self.assertEqual(result["feature_count"], 7)

    def test_broken_forge_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "forge.py").write_text("raise RuntimeError('boom')\n")
            result = watchdog.forge_check(tmp)
        self.assertFalse(result["ok"])
        self.assertIn("boom", result["error"])
        self.assertEqual(result["feature_count"], 0)


def run_mcp(messages, base):
    """Feed newline JSON-RPC to mcp_server.py via subprocess stdin."""
    env = {**os.environ, "WF_API": base}
    proc = subprocess.run([sys.executable, str(ROOT / "mcp_server.py")],
                          input="".join(json.dumps(m) + "\n" for m in messages),
                          capture_output=True, text=True, timeout=20, env=env)
    assert proc.returncode == 0, proc.stderr
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


class McpServerTests(unittest.TestCase):
    def test_initialize_ping_tools_list(self):
        replies = run_mcp([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        ], base=closed_base())  # tools/list must not need the API up
        self.assertEqual([r["id"] for r in replies], [1, 2, 3])  # notification: no reply
        init = replies[0]["result"]
        self.assertEqual(init["protocolVersion"], "2024-11-05")
        self.assertEqual(init["serverInfo"]["name"], "whiteboardforge")
        self.assertEqual(replies[1]["result"], {})
        tools = replies[2]["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], TOOL_NAMES)
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertNotIn("_path", tool)

    def test_tools_call_forwards_to_http_api(self):
        with FakeAPI({"/api/options": {"styles": ["whiteboard"]},
                      "/api/render": {"job": "demo", "status": "rendering"},
                      "/api/projects": ["demo"]}) as api:
            replies = run_mcp([
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                 "params": {"name": "whiteboardforge_options", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": "whiteboardforge_render",
                            "arguments": {"title": "Demo", "prompt": "money"}}},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                 "params": {"name": "whiteboardforge_projects", "arguments": {}}},
            ], base=api.base)
            requests = list(api.requests)
        self.assertEqual(requests, [("GET", "/api/options", None),
                                    ("POST", "/api/render",
                                     {"title": "Demo", "prompt": "money"}),
                                    ("GET", "/api/projects", None)])
        self.assertEqual(replies[0]["result"]["structuredContent"],
                         {"styles": ["whiteboard"]})
        self.assertEqual(replies[1]["result"]["structuredContent"]["job"], "demo")
        self.assertEqual(replies[2]["result"]["structuredContent"], {"result": ["demo"]})
        self.assertTrue(all(r["result"]["isError"] is False for r in replies))

    def test_unknown_tool_and_method_errors(self):
        replies = run_mcp([
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "nope", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 2, "method": "bogus/method"},
        ], base=closed_base())
        self.assertEqual(replies[0]["error"]["code"], -32602)
        self.assertEqual(replies[1]["error"]["code"], -32601)

    def test_api_down_is_tool_error_not_crash(self):
        replies = run_mcp([
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "whiteboardforge_jobs", "arguments": {}}},
        ], base=closed_base())
        self.assertTrue(replies[0]["result"]["isError"])
        self.assertIn("unreachable", replies[0]["result"]["content"][0]["text"])


@unittest.skipUnless(shutil.which("node"), "node not available")
class SdkTests(unittest.TestCase):
    def test_sdk_methods_hit_expected_paths(self):
        script = """
        const { WhiteboardForge } = require(process.argv[1]);
        const calls = [];
        const fakeFetch = async (url, init) => {
          calls.push([init.method, url, init.body ? JSON.parse(init.body) : null]);
          return { ok: true, status: 200, text: async () => JSON.stringify({ ok: true }) };
        };
        (async () => {
          const wf = new WhiteboardForge({ baseUrl: "http://x:1/", fetch: fakeFetch });
          await wf.options(); await wf.render({ title: "T" }); await wf.jobs();
          await wf.projects(); await wf.storyboard({ title: "T" });
          await wf.edit({ slug: "t" });
          console.log(JSON.stringify(calls));
        })().catch((e) => { console.error(e); process.exit(1); });
        """
        proc = subprocess.run(["node", "-e", script, str(ROOT / "sdk" / "whiteboardforge.js")],
                              capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), [
            ["GET", "http://x:1/api/options", None],
            ["POST", "http://x:1/api/render", {"title": "T"}],
            ["GET", "http://x:1/api/jobs", None],
            ["GET", "http://x:1/api/projects", None],
            ["POST", "http://x:1/api/storyboard", {"title": "T"}],
            ["POST", "http://x:1/api/edit", {"slug": "t"}],
        ])


if __name__ == "__main__":
    unittest.main()
