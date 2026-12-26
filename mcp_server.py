#!/usr/bin/env python3
"""WhiteboardForge MCP server — clean-room, stdlib only.

Stdio transport, newline-delimited JSON-RPC 2.0 (MCP stdio framing).
Handles initialize, ping, tools/list, tools/call; notifications get no reply.
Every tool forwards to the local WhiteboardForge HTTP API at env WF_API
(default http://127.0.0.1:8766). No credentials are read or sent.
"""
import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_BASE = "http://127.0.0.1:8766"
PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "whiteboardforge", "version": "1.0.0"}

_OBJ = {"type": "object", "additionalProperties": True}
TOOLS = [
    {"name": "whiteboardforge_options",
     "description": "List WhiteboardForge styles, kinds, voices and channel presets (GET /api/options).",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
     "_method": "GET", "_path": "/api/options"},
    {"name": "whiteboardforge_render",
     "description": "Start a render job (POST /api/render). Provide title plus prompt or script; "
                    "optional style, kind, voice, slug and any other render fields pass through.",
     "inputSchema": {"type": "object",
                     "properties": {"title": {"type": "string"}, "prompt": {"type": "string"},
                                    "script": {"type": "string"}, "style": {"type": "string"},
                                    "kind": {"type": "string"}, "voice": {"type": "string"},
                                    "slug": {"type": "string"}},
                     "additionalProperties": True},
     "_method": "POST", "_path": "/api/render"},
    {"name": "whiteboardforge_jobs",
     "description": "List render jobs and their status (GET /api/jobs).",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
     "_method": "GET", "_path": "/api/jobs"},
    {"name": "whiteboardforge_projects",
     "description": "List rendered projects (GET /api/projects).",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
     "_method": "GET", "_path": "/api/projects"},
    {"name": "whiteboardforge_storyboard",
     "description": "Build a storyboard without rendering (POST /api/storyboard). "
                    "Provide title plus prompt or script; optional style/kind pass through.",
     "inputSchema": {"type": "object",
                     "properties": {"title": {"type": "string"}, "prompt": {"type": "string"},
                                    "script": {"type": "string"}, "style": {"type": "string"},
                                    "kind": {"type": "string"}},
                     "additionalProperties": True},
     "_method": "POST", "_path": "/api/storyboard"},
    {"name": "whiteboardforge_edit",
     "description": "Edit an existing project/scene (POST /api/edit). "
                    "Provide slug or job plus the changes to apply; fields pass through.",
     "inputSchema": {"type": "object",
                     "properties": {"slug": {"type": "string"}, "job": {"type": "string"},
                                    "scene": {"type": ["integer", "string"]}},
                     "additionalProperties": True},
     "_method": "POST", "_path": "/api/edit"},
]
_TOOLS_BY_NAME = {t["name"]: t for t in TOOLS}


def api_base():
    return os.environ.get("WF_API", DEFAULT_BASE).rstrip("/")


def _timeout():
    try:
        return float(os.environ.get("WF_TIMEOUT", "30"))
    except ValueError:
        return 30.0


# Local API only: never route through http_proxy env vars.
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def forward(tool, arguments, base=None, opener=_DIRECT_OPENER):
    """Call the HTTP API for one tool. Returns (data, error_text); one is None."""
    url = (base or api_base()) + tool["_path"]
    body = None
    headers = {"Accept": "application/json"}
    if tool["_method"] == "POST":
        body = json.dumps(arguments or {}).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=tool["_method"])
    try:
        with opener(req, timeout=_timeout()) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace") if e.fp else ""
        return None, f"WhiteboardForge API {tool['_method']} {tool['_path']} -> HTTP {e.code}: {raw}".strip()
    except (urllib.error.URLError, OSError) as e:
        return None, f"WhiteboardForge API unreachable at {url}: {e}"
    if not raw:
        return {}, None
    try:
        return json.loads(raw), None
    except json.JSONDecodeError:
        return {"raw": raw}, None


def _result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def public_tools():
    return [{k: v for k, v in t.items() if not k.startswith("_")} for t in TOOLS]


def handle(msg, base=None):
    """One JSON-RPC message -> response dict, or None for notifications."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
        return _error(msg.get("id") if isinstance(msg, dict) else None,
                      -32600, "invalid request")
    method, req_id, params = msg["method"], msg.get("id"), msg.get("params") or {}
    if "id" not in msg:  # notification, e.g. notifications/initialized
        return None
    if method == "initialize":
        version = params.get("protocolVersion") or PROTOCOL_VERSION
        return _result(req_id, {"protocolVersion": version,
                                "capabilities": {"tools": {}},
                                "serverInfo": SERVER_INFO})
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": public_tools()})
    if method == "tools/call":
        name = params.get("name")
        tool = _TOOLS_BY_NAME.get(name)
        if tool is None:
            return _error(req_id, -32602, f"unknown tool: {name}")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(req_id, -32602, "arguments must be an object")
        data, err = forward(tool, arguments, base=base)
        if err is not None:  # tool-level error, not a protocol error
            return _result(req_id, {"content": [{"type": "text", "text": err}],
                                    "isError": True})
        structured = data if isinstance(data, dict) else {"result": data}
        return _result(req_id, {
            "content": [{"type": "text", "text": json.dumps(data)}],
            "structuredContent": structured,
            "isError": False})
    return _error(req_id, -32601, f"method not found: {method}")


def serve(stdin=None, stdout=None, base=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            responses = [_error(None, -32700, "parse error")]
        else:
            msgs = msg if isinstance(msg, list) else [msg]  # tolerate batches
            responses = [r for r in (handle(m, base=base) for m in msgs) if r is not None]
        for resp in responses:
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()


if __name__ == "__main__":
    serve()
