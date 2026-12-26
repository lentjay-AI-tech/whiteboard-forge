#!/usr/bin/env python3
"""WhiteboardForge Studio backend, stdlib only. All features unlocked, no credits.
GET /api/health /api/options /api/features /api/jobs /api/projects /api/storyboard?slug= /files/<path>
POST /api/render /api/storyboard /api/edit /api/variants /api/rss"""
import json, re, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, str(Path(__file__).parent))
from forge import STYLES, TEMPLATES, GOOGLE_VOICES, CHANNEL_VOICES, PEN_MODES, LANGUAGES, build, split_script
try:
    import ultra
except Exception:
    ultra = None
ROOT = Path(__file__).parent; JOBS = {}
FEATURES = ["prompt","script-mode","document-pdf-docx","audio-own-narration","video-footage","sketch-styles","canvas-styles","pen-stylus-marker","studio-2d-3d-enhanced","color","16:9","9:16","1:1","long-60min","frame-component-edit","ms-timing","script-review","storyboard","voice-instructions","video-instructions","custom-style","branding-logo","own-media-pip","voice-profile-consent","ai-presenter-avatar","45-languages","10-language-variants","music","team-unlimited","api","node-sdk","mcp","webhook-integrations","podcast-rss","downloads","no-watermark","unlimited-credits","4k","captions","chapters","thumbnail"]
class H(BaseHTTPRequestHandler):
    def _j(self, obj, code=200):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_OPTIONS(self):
        self.send_response(204); self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type"); self.end_headers()
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path in ("/api/health", "/health"):
            self._j(dict(ok=True, service="WhiteboardForge", features=len(FEATURES), unlocked=len(FEATURES), credits="unlimited"))
        elif u.path == "/api/features":
            self._j(dict(features=[dict(name=f, unlocked=True) for f in FEATURES], total=len(FEATURES), unlocked=len(FEATURES)))
        elif u.path == "/api/options":
            self._j(dict(styles=list(STYLES), kinds=list(TEMPLATES), pen_modes=list(PEN_MODES), languages=LANGUAGES,
                aspects=["16:9","9:16","1:1","4:5"], resolutions=["1080p","4k"],
                voices=[dict(name=v[0], character=v[1], gender=v[2]) for v in GOOGLE_VOICES] +
                       [dict(name="Reginald (deep English male)", character="Money pig CTA", gender="M")],
                channel_voices=CHANNEL_VOICES, features=FEATURES, credits="unlimited", watermark=False))
        elif u.path == "/api/jobs": self._j(JOBS)
        elif u.path == "/api/projects":
            self._j([p.name for p in (ROOT/"projects").glob("*") if p.is_dir()])
        elif u.path == "/api/storyboard":
            f = ROOT/"projects"/q.get("slug",[""])[0]/"storyboard.json"
            self._j(json.loads(f.read_text()) if f.exists() else {"error":"not found"}, 200 if f.exists() else 404)
        elif u.path.startswith("/files/"):
            f = (ROOT/u.path[7:]).resolve()
            if ROOT in f.parents and f.exists() and f.is_file():
                b = f.read_bytes(); self.send_response(200)
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            else: self._j({"error": "not found"}, 404)
        elif u.path == "/":
            f = ROOT/"index.html"; b = f.read_bytes(); self.send_response(200)
            self.send_header("Content-Type","text/html"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
        else: self._j({"service": "WhiteboardForge", "features": len(FEATURES)})
    def do_POST(self):
        p = json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))) or b"{}")
        if self.path == "/api/storyboard":
            scenes = split_script(p.get("script") or p.get("prompt",""), p.get("kind","explainer"))
            return self._j(dict(title=p.get("title"), scenes=scenes, review="edit scenes, then POST /api/render with scene_edits"))
        if self.path == "/api/edit":
            scenes = p.get("scenes", [])
            if ultra and hasattr(ultra, "apply_natural_language_edit"):
                scenes = ultra.apply_natural_language_edit(scenes, p.get("instruction",""))
            return self._j(dict(scenes=scenes))
        if self.path == "/api/variants":
            langs = (p.get("languages") or [])[:10]
            if ultra and hasattr(ultra, "language_variants"):
                return self._j(dict(variants=ultra.language_variants(p, langs)))
            return self._j(dict(variants=[{**p, "language": l} for l in langs]))
        if self.path == "/api/rss":
            if ultra and hasattr(ultra, "podcast_rss"):
                return self._j(dict(rss=ultra.podcast_rss(p.get("episodes",[]), p.get("channel",{}))))
            return self._j({"error":"rss unavailable"}, 501)
        if self.path != "/api/render": return self._j({"error": "bad path"}, 404)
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
