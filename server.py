#!/usr/bin/env python3
"""WhiteboardForge dashboard backend, stdlib only.
GET /api/options /api/jobs /api/projects /files/<path> ; POST /api/render"""
import json, re, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from forge import STYLES, TEMPLATES, GOOGLE_VOICES, CHANNEL_VOICES, build
ROOT = Path(__file__).parent; JOBS = {}
class H(BaseHTTPRequestHandler):
    def _j(self, obj, code=200):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_OPTIONS(self):
        self.send_response(204); self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type"); self.end_headers()
    def do_GET(self):
        if self.path == "/api/options":
            self._j(dict(styles=list(STYLES), kinds=list(TEMPLATES),
                voices=[dict(name=v[0], character=v[1], gender=v[2]) for v in GOOGLE_VOICES] +
                       [dict(name="Reginald (deep English male)", character="Money pig CTA", gender="M")],
                channel_voices=CHANNEL_VOICES,
                google_video="Flow Veo 3.1 Lite / Gemini Omni Flash - free 50 credits/day",
                tts="Gemini 3.8 Flash TTS (key) / free Piper-edge fallback"))
        elif self.path == "/api/jobs": self._j(JOBS)
        elif self.path == "/api/projects":
            self._j([p.name for p in (ROOT/"projects").glob("*") if p.is_dir()])
        elif self.path.startswith("/files/"):
            f = (ROOT/self.path[7:]).resolve()
            if ROOT in f.parents and f.exists():
                b = f.read_bytes(); self.send_response(200)
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            else: self._j({"error": "not found"}, 404)
        else: self._j({"service": "WhiteboardForge"})
    def do_POST(self):
        if self.path != "/api/render": return self._j({"error": "bad path"}, 404)
        p = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        p["slug"] = p.get("slug") or re.sub(r"[^a-z0-9]+", "-", p["title"].lower()).strip("-")
        if not p.get("script") and p.get("prompt"):
            p["script"] = (f"{p['prompt']}. Here is the simple idea most people miss. "
                "First, look at what actually happens step by step. Next, notice the pattern. "
                f"Then compare the old way with the better way. That is why {p['prompt'].lower()} matters.")
        JOBS[p["slug"]] = {"status": "rendering"}
        def run():
            try:
                m = build(p); JOBS[p["slug"]] = {"status": "done", "duration": m["duration"],
                    "final": f"/files/projects/{p['slug']}/final.mp4", "scenes": len(m["scenes"])}
            except Exception as e: JOBS[p["slug"]] = {"status": "failed", "error": str(e)}
        threading.Thread(target=run, daemon=True).start()
        self._j({"job": p["slug"], "status": "rendering"})
if __name__ == "__main__":
    print("WhiteboardForge backend :8766"); HTTPServer(("0.0.0.0", 8766), H).serve_forever()
