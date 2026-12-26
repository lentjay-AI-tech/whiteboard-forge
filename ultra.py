"""WhiteboardForge Ultra feature library (clean-room, stdlib + Pillow only).

Deterministic helpers: languages/styles, document extraction, instruction
parsing, natural-language scene edits, storyboard ops, language variants,
consent-gated voice profiles, podcast RSS, team workspace, custom styles.
Scenes are plain dicts, e.g. {"id": "s1", "title": "Intro",
"diagram": "flowchart", "timing_ms": 4000, "text": "..."}.
Scene references in instructions are 1-based indexes or quoted titles.
"""
import copy
import csv
import io
import json
import os
import re
import zipfile
import zlib
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as _xml_escape

try:  # Pillow is the only third-party dependency; used for colour checks.
    from PIL import ImageColor
except Exception:  # pragma: no cover
    ImageColor = None

__all__ = [
    "LANGUAGES", "SKETCH_STYLES", "CANVAS_STYLES", "PEN_MODES", "FEATURES",
    "extract_document", "parse_voice_instructions", "parse_video_instructions",
    "apply_natural_language_edit", "add_scene", "delete_scene", "move_scene",
    "duplicate_scene", "split_scene", "merge_scenes", "set_boundary",
    "storyboard_add", "storyboard_delete", "storyboard_move",
    "storyboard_duplicate", "storyboard_split", "storyboard_merge",
    "storyboard_set_boundary", "language_variants", "register_voice_profile",
    "list_voice_profiles", "clear_voice_profiles", "podcast_rss", "Team",
    "custom_style",
]

# ---------------------------------------------------------------- languages
_LANG_DATA = [
    ("en", "English"), ("es", "Spanish"), ("fr", "French"), ("de", "German"),
    ("it", "Italian"), ("pt", "Portuguese"), ("nl", "Dutch"), ("ru", "Russian"),
    ("uk", "Ukrainian"), ("pl", "Polish"), ("cs", "Czech"), ("sk", "Slovak"),
    ("hu", "Hungarian"), ("ro", "Romanian"), ("bg", "Bulgarian"),
    ("el", "Greek"), ("tr", "Turkish"), ("ar", "Arabic"), ("he", "Hebrew"),
    ("fa", "Persian"), ("ur", "Urdu"), ("hi", "Hindi"), ("bn", "Bengali"),
    ("ta", "Tamil"), ("te", "Telugu"), ("mr", "Marathi"), ("pa", "Punjabi"),
    ("gu", "Gujarati"), ("kn", "Kannada"), ("ml", "Malayalam"),
    ("zh", "Chinese"), ("ja", "Japanese"), ("ko", "Korean"),
    ("vi", "Vietnamese"), ("th", "Thai"), ("id", "Indonesian"),
    ("ms", "Malay"), ("tl", "Tagalog"), ("sw", "Swahili"), ("am", "Amharic"),
    ("ha", "Hausa"), ("yo", "Yoruba"), ("ig", "Igbo"), ("sv", "Swedish"),
    ("no", "Norwegian"), ("da", "Danish"), ("fi", "Finnish"),
    ("is", "Icelandic"), ("ga", "Irish"), ("cy", "Welsh"), ("ca", "Catalan"),
    ("eu", "Basque"), ("gl", "Galician"), ("hr", "Croatian"),
    ("sr", "Serbian"), ("sl", "Slovenian"), ("lt", "Lithuanian"),
    ("lv", "Latvian"), ("et", "Estonian"),
]
LANGUAGES = {code: name for code, name in _LANG_DATA}  # 59 entries

# ------------------------------------------------------------------- styles
def _style(bg, ink, accent, width, roughness, fill):
    return {"bg": bg, "ink": ink, "accent": accent, "stroke_width": width,
            "roughness": roughness, "fill": fill}

SKETCH_STYLES = {
    "classic": _style("#ffffff", "#1a1a1a", "#d94f30", 3, 0.6, "none"),
    "doodle": _style("#fffdf5", "#222222", "#2b7bbb", 2, 0.9, "hatch"),
    "blueprint": _style("#17456b", "#ffffff", "#ffd166", 2, 0.2, "none"),
    "chalkboard": _style("#24382e", "#f5f5f0", "#ffe08a", 3, 0.8, "none"),
    "minimal": _style("#ffffff", "#111111", "#111111", 2, 0.0, "none"),
    "color_pop": _style("#ffffff", "#1a1a1a", "#e63946", 4, 0.4, "solid"),
    "sepia": _style("#f4ead5", "#4a3520", "#a0522d", 3, 0.7, "hatch"),
    "neon": _style("#101018", "#e8e8ff", "#00e5ff", 3, 0.1, "none"),
}
CANVAS_STYLES = {
    "whiteboard": _style("#ffffff", "#1a1a1a", "#d94f30", 3, 0.5, "none"),
    "paper": _style("#fdfaf2", "#2a2a2a", "#2b7bbb", 2, 0.7, "none"),
    "grid": _style("#ffffff", "#1a1a1a", "#3a86ff", 2, 0.3, "grid"),
    "dark": _style("#16181d", "#f0f0f0", "#ffb703", 3, 0.2, "none"),
    "kraft": _style("#d9b98a", "#3b2a1a", "#8c4a1f", 3, 0.8, "none"),
    "glass": _style("#eef4f6", "#16323f", "#0f7b8a", 2, 0.1, "none"),
}
PEN_MODES = {
    "marker": {"stroke_width": 4, "opacity": 1.0, "texture": "smooth",
               "pressure": False, "bg": "#ffffff", "ink": "#1a1a1a",
               "accent": "#d94f30"},
    "pencil": {"stroke_width": 2, "opacity": 0.75, "texture": "grain",
               "pressure": True, "bg": "#fdfaf2", "ink": "#444444",
               "accent": "#888888"},
    "brush": {"stroke_width": 6, "opacity": 0.95, "texture": "bristle",
              "pressure": True, "bg": "#ffffff", "ink": "#111111",
              "accent": "#6a4c93"},
    "chalk": {"stroke_width": 5, "opacity": 0.85, "texture": "dusty",
              "pressure": False, "bg": "#24382e", "ink": "#f5f5f0",
              "accent": "#ffe08a"},
    "fine_liner": {"stroke_width": 1, "opacity": 1.0, "texture": "smooth",
                   "pressure": False, "bg": "#ffffff", "ink": "#000000",
                   "accent": "#2b7bbb"},
    "highlighter": {"stroke_width": 10, "opacity": 0.35, "texture": "flat",
                    "pressure": False, "bg": "#ffffff", "ink": "#f9c74f",
                    "accent": "#f9c74f"},
}

_FEATURE_NAMES = [
    "languages_45_plus", "sketch_styles", "canvas_styles", "pen_modes",
    "document_extraction", "voice_instructions", "video_instructions",
    "natural_language_edit", "storyboard_ops", "language_variants_10",
    "voice_profiles_consent_gated", "podcast_rss", "team_workspace_unlimited",
    "custom_styles",
]
FEATURES = [{"name": n, "unlocked": True} for n in _FEATURE_NAMES]

# -------------------------------------------------------- document extraction
def extract_document(path):
    """Extract plain text from txt/md/csv/json/docx/pdf (text streams)."""
    ext = os.path.splitext(str(path))[1].lower()
    if ext in (".txt", ".md", ".markdown"):
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            return "\n".join(" | ".join(row) for row in csv.reader(f))
    if ext == ".json":
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, str):
            return data
        return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    if ext == ".docx":
        return _extract_docx(path)
    if ext == ".pdf":
        return _extract_pdf(path)
    raise ValueError("unsupported document type: %s" % (ext or path))


def _extract_docx(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paras = []
    for p in root.iter("{%s}p" % ns["w"]):
        text = "".join(t.text or "" for t in p.iter("{%s}t" % ns["w"]))
        if text:
            paras.append(text)
    return "\n".join(paras)


def _pdf_unescape(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"n": "\n", "r": "\r", "t": "\t"}.get(n, n))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _extract_pdf(path):
    """Pull text from (optionally FlateDecode) PDF content streams: Tj/TJ."""
    with open(path, "rb") as f:
        raw = f.read()
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S):
        data = m.group(1)
        try:
            data = zlib.decompress(data)
        except zlib.error:
            pass  # uncompressed stream
        text = data.decode("latin-1", "replace")
        for lit in re.finditer(r"\((?:\\.|[^\\()])*\)\s*(?:Tj|')", text):
            chunks.append(_pdf_unescape(lit.group(0)[1:lit.group(0).rindex(")")]))
        for arr in re.finditer(r"\[(.*?)\]\s*TJ", text, re.S):
            parts = re.findall(r"\((?:\\.|[^\\()])*\)", arr.group(1))
            chunks.append("".join(_pdf_unescape(p[1:-1]) for p in parts))
        if re.search(r"\bT\*|\bTd\b|\bTD\b", text) and chunks:
            chunks.append("\n")
    return " ".join(c for c in chunks if c != "\n").strip() or "\n".join(chunks).strip()

# ------------------------------------------------------- instruction parsing
_TONES = ("warm", "calm", "energetic", "serious", "playful", "professional",
          "friendly", "dramatic", "neutral", "cheerful", "authoritative")


def parse_voice_instructions(text):
    """Return {'rate': float, 'pitch': float (semitones), 'tone': str}."""
    t = (text or "").lower()
    rate, pitch, tone = 1.0, 0.0, "neutral"
    m = re.search(r"rate\s*(?:of|=|:)?\s*([0-9]*\.?[0-9]+)\s*x?", t)
    if m:
        rate = float(m.group(1))
    elif re.search(r"\b(very|much|extra)\s+(fast|quick)\b", t):
        rate = 1.5
    elif re.search(r"\b(fast|quick|faster|speed up|brisk)\b", t):
        rate = 1.25
    elif re.search(r"\b(very|much|extra)\s+slow\b", t):
        rate = 0.6
    elif re.search(r"\b(slow|slower|slow down)\b", t):
        rate = 0.8
    m = re.search(r"pitch\s*(?:of|=|:)?\s*([+-]?[0-9]*\.?[0-9]+)", t)
    if m:
        pitch = float(m.group(1))
    elif re.search(r"\b(higher|high)\s*(pitch|voice)?\b", t) and "pitch" in t or "higher pitch" in t:
        pitch = 2.0
    elif re.search(r"\b(lower|low|deeper)\s*(pitch|voice)?\b", t) and ("pitch" in t or "deeper" in t):
        pitch = -2.0
    for candidate in _TONES:
        if re.search(r"\b%s\b" % candidate, t):
            tone = candidate
            break
    return {"rate": max(0.25, min(3.0, rate)),
            "pitch": max(-12.0, min(12.0, pitch)), "tone": tone}


def parse_video_instructions(text):
    """Return {'focus': [...], 'skip': [...], 'sections': [...]}."""
    t = (text or "").strip()
    low = t.lower()

    def _list_after(pattern):
        m = re.search(pattern, low)
        if not m:
            return []
        raw = m.group(1).strip(" .")
        return [p.strip(" .") for p in re.split(r",|\band\b", raw) if p.strip(" .")]

    focus = _list_after(r"focus(?:\s+only)?\s+on\s+([^.;]+)")
    skip = _list_after(r"(?:skip|exclude|omit|remove)\s+([^.;]+)")
    sections = _list_after(r"(?:sections?|chapters?)\s*[:=]\s*([^.;]+)")
    if not sections:
        sections = _list_after(r"(?:include|only)\s+(?:the\s+)?sections?\s+([^.;]+)")
    return {"focus": focus, "skip": skip, "sections": sections}

# ------------------------------------------------------------- scene helpers
def _scene_index(scenes, ref):
    """Resolve 1-based int, numeric str, quoted title, or id to an index."""
    if isinstance(ref, int):
        idx = ref - 1
    elif str(ref).strip().isdigit():
        idx = int(str(ref).strip()) - 1
    else:
        name = str(ref).strip().strip("\"'")
        for i, s in enumerate(scenes):
            if s.get("title") == name or s.get("id") == name:
                return i
        raise ValueError("scene not found: %r" % ref)
    if not 0 <= idx < len(scenes):
        raise ValueError("scene index out of range: %r" % ref)
    return idx


def _fresh_id(scenes, base="scene"):
    ids = {s.get("id") for s in scenes}
    n = len(scenes) + 1
    while "%s-%d" % (base, n) in ids:
        n += 1
    return "%s-%d" % (base, n)


# --------------------------------------------------------- storyboard ops
def add_scene(scenes, scene, index=None):
    out = copy.deepcopy(list(scenes))
    new = copy.deepcopy(dict(scene))
    new.setdefault("id", _fresh_id(out))
    new.setdefault("title", "Untitled")
    new.setdefault("diagram", "flowchart")
    new.setdefault("timing_ms", 4000)
    out.insert(len(out) if index is None else max(0, min(index, len(out))), new)
    return out


def delete_scene(scenes, ref):
    out = copy.deepcopy(list(scenes))
    out.pop(_scene_index(out, ref))
    return out


def move_scene(scenes, ref, to_position):
    """Move scene to 1-based to_position."""
    out = copy.deepcopy(list(scenes))
    item = out.pop(_scene_index(out, ref))
    pos = max(1, min(int(to_position), len(out) + 1))
    out.insert(pos - 1, item)
    return out


def duplicate_scene(scenes, ref):
    out = copy.deepcopy(list(scenes))
    idx = _scene_index(out, ref)
    dup = copy.deepcopy(out[idx])
    dup["id"] = _fresh_id(out, str(dup.get("id", "scene")) + "-copy")
    dup["title"] = str(dup.get("title", "Untitled")) + " (copy)"
    out.insert(idx + 1, dup)
    return out


def split_scene(scenes, ref, at=None):
    """Split a scene's text (at char offset / midpoint) and timing in two."""
    out = copy.deepcopy(list(scenes))
    idx = _scene_index(out, ref)
    scene = out[idx]
    text = str(scene.get("text", ""))
    cut = len(text) // 2 if at is None else max(0, min(int(at), len(text)))
    if at is None and text:  # prefer a word boundary near the midpoint
        space = text.rfind(" ", 0, cut + 1)
        if space > 0:
            cut = space
    first, second = copy.deepcopy(scene), copy.deepcopy(scene)
    first["text"], second["text"] = text[:cut].strip(), text[cut:].strip()
    total = int(scene.get("timing_ms", 4000))
    first["timing_ms"], second["timing_ms"] = total // 2, total - total // 2
    second["id"] = _fresh_id(out, str(scene.get("id", "scene")) + "-b")
    second["title"] = str(scene.get("title", "Untitled")) + " (part 2)"
    out[idx:idx + 1] = [first, second]
    return out


def merge_scenes(scenes, ref_a, ref_b=None):
    """Merge two scenes (default: ref_a and the next) into the earlier slot."""
    out = copy.deepcopy(list(scenes))
    i = _scene_index(out, ref_a)
    j = i + 1 if ref_b is None else _scene_index(out, ref_b)
    if i == j or not 0 <= j < len(out):
        raise ValueError("merge needs two distinct scenes")
    a, b = out[min(i, j)], out[max(i, j)]
    merged = copy.deepcopy(a)
    merged["text"] = " ".join(x for x in (str(a.get("text", "")).strip(),
                                           str(b.get("text", "")).strip()) if x)
    merged["timing_ms"] = int(a.get("timing_ms", 0)) + int(b.get("timing_ms", 0))
    for idx in sorted((i, j), reverse=True):
        out.pop(idx)
    out.insert(min(i, j), merged)
    return out


def set_boundary(scenes, ref, start_ms, end_ms):
    """Set a scene's start/end boundary (ms); timing_ms follows duration."""
    start_ms, end_ms = int(start_ms), int(end_ms)
    if start_ms < 0 or end_ms <= start_ms:
        raise ValueError("boundary requires 0 <= start_ms < end_ms")
    out = copy.deepcopy(list(scenes))
    scene = out[_scene_index(out, ref)]
    scene["start_ms"], scene["end_ms"] = start_ms, end_ms
    scene["timing_ms"] = end_ms - start_ms
    return out


storyboard_add, storyboard_delete = add_scene, delete_scene
storyboard_move, storyboard_duplicate = move_scene, duplicate_scene
storyboard_split, storyboard_merge = split_scene, merge_scenes
storyboard_set_boundary = set_boundary

# ------------------------------------------------- natural-language editing
_REF = r"(?:scene\s+)?(?:(\d+)|\"([^\"]+)\"|'([^']+)')"


def _ref_from(match, start=1):
    for g in match.groups()[start - 1:start + 2]:
        if g is not None:
            return int(g) if g.isdigit() else g
    raise ValueError("missing scene reference")


def apply_natural_language_edit(scenes, instruction):
    """Apply one deterministic edit; returns a new scene list.

    Supported: 'rename scene 2 to X', 'change diagram of scene 1 to pie',
    'delete scene 2', 'duplicate scene 1', 'move scene 1 to position 3',
    'set timing of scene 1 to 5000 ms' (or '5s'), 'add scene titled X'.
    Titles may be quoted instead of numbers. Unknown edits raise ValueError.
    """
    text = (instruction or "").strip()
    low = text.lower()
    out = copy.deepcopy(list(scenes))

    m = re.match(r"rename\s+" + _REF + r"\s+to\s+(.+)$", text, re.I)
    if m:
        out[_scene_index(out, _ref_from(m))]["title"] = m.group(4).strip().strip("\"'")
        return out
    m = re.match(r"(?:change|set)\s+(?:the\s+)?diagram\s+(?:of\s+|for\s+)?"
                 + _REF + r"\s+to\s+([\w -]+)$", text, re.I)
    if not m:
        m = re.match(r"(?:change|set)\s+" + _REF +
                     r"\s+diagram\s+to\s+([\w -]+)$", text, re.I)
    if m:
        out[_scene_index(out, _ref_from(m))]["diagram"] = \
            m.group(4).strip().lower().replace(" ", "_")
        return out
    m = re.match(r"(?:delete|remove)\s+" + _REF + r"$", text, re.I)
    if m:
        return delete_scene(out, _ref_from(m))
    m = re.match(r"(?:duplicate|copy)\s+" + _REF + r"$", text, re.I)
    if m:
        return duplicate_scene(out, _ref_from(m))
    m = re.match(r"move\s+" + _REF +
                 r"\s+to\s+(?:position\s+)?(\d+)$", text, re.I)
    if m:
        return move_scene(out, _ref_from(m), int(m.group(4)))
    m = re.match(r"set\s+(?:the\s+)?(?:timing_ms|timing|duration)\s+"
                 r"(?:of\s+|for\s+)?" + _REF +
                 r"\s+to\s+([0-9]*\.?[0-9]+)\s*(ms|s|seconds?)?$", text, re.I)
    if not m:
        m = re.match(r"set\s+" + _REF +
                     r"\s+(?:timing_ms|timing|duration)\s+to\s+"
                     r"([0-9]*\.?[0-9]+)\s*(ms|s|seconds?)?$", text, re.I)
    if m:
        value = float(m.group(4))
        unit = (m.group(5) or "ms").lower()
        ms = int(round(value * 1000)) if unit.startswith("s") else int(round(value))
        if ms <= 0:
            raise ValueError("timing_ms must be positive")
        out[_scene_index(out, _ref_from(m))]["timing_ms"] = ms
        return out
    m = re.match(r"add\s+(?:a\s+)?scene\s+(?:titled|called|named)\s+(.+)$",
                 text, re.I)
    if m:
        return add_scene(out, {"title": m.group(1).strip().strip("\"'")})
    raise ValueError("unrecognized edit instruction: %r" % instruction)

# ---------------------------------------------------------- language variants
def language_variants(project, langs):
    """Manifests for up to 10 language variants of a project dict."""
    langs = list(langs or [])
    if not langs:
        raise ValueError("at least one language is required")
    if len(langs) > 10:
        raise ValueError("at most 10 language variants per project")
    manifests = []
    for code in langs:
        code = str(code).strip().lower()
        if code not in LANGUAGES:
            raise ValueError("unknown language code: %r" % code)
        variant = copy.deepcopy(dict(project))
        variant["language"] = code
        variant["language_name"] = LANGUAGES[code]
        manifests.append({
            "language": code, "language_name": LANGUAGES[code],
            "title": project.get("title", "Untitled"),
            "scene_count": len(project.get("scenes", [])),
            "status": "manifest_ready", "project": variant,
        })
    return manifests

# ------------------------------------------------------------- voice profiles
VOICE_PROFILES = {}


def register_voice_profile(name, sample_path, consent=False, owner=None,
                           impersonation=False):
    """Register a voice profile. Consent-gated; impersonation is refused."""
    if consent is not True:
        raise PermissionError("voice profile requires explicit consent=True")
    if impersonation or "impersonat" in str(name).lower():
        raise PermissionError("impersonation voice profiles are not allowed")
    if not str(name).strip():
        raise ValueError("voice profile name is required")
    if not sample_path or not os.path.isfile(str(sample_path)):
        raise ValueError("voice profile requires an existing sample path")
    profile = {"name": str(name).strip(), "sample_path": str(sample_path),
               "consent": True, "owner": owner, "impersonation": False}
    VOICE_PROFILES[profile["name"]] = profile
    return dict(profile)


def list_voice_profiles():
    return [dict(p) for p in VOICE_PROFILES.values()]


def clear_voice_profiles():
    VOICE_PROFILES.clear()

# ---------------------------------------------------------------- podcast RSS
def podcast_rss(episodes, channel):
    """Build a podcast RSS 2.0 XML string from episode/channel dicts."""
    channel = dict(channel or {})
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<rss version="2.0" '
             'xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">',
             "<channel>",
             "<title>%s</title>" % _xml_escape(str(channel.get("title", "Podcast"))),
             "<link>%s</link>" % _xml_escape(str(channel.get("link", ""))),
             "<description>%s</description>"
             % _xml_escape(str(channel.get("description", ""))),
             "<language>%s</language>"
             % _xml_escape(str(channel.get("language", "en")))]
    for ep in episodes or []:
        ep = dict(ep)
        lines.append("<item>")
        lines.append("<title>%s</title>" % _xml_escape(str(ep.get("title", ""))))
        lines.append("<description>%s</description>"
                     % _xml_escape(str(ep.get("description", ""))))
        if ep.get("pub_date"):
            lines.append("<pubDate>%s</pubDate>" % _xml_escape(str(ep["pub_date"])))
        guid = ep.get("guid") or ep.get("audio_url") or ep.get("title", "")
        lines.append('<guid isPermaLink="false">%s</guid>' % _xml_escape(str(guid)))
        if ep.get("audio_url"):
            lines.append('<enclosure url="%s" length="%s" type="%s"/>' % (
                _xml_escape(str(ep["audio_url"]), {'"': "&quot;"}),
                int(ep.get("audio_bytes", 0)),
                _xml_escape(str(ep.get("audio_type", "audio/mpeg")))))
        if ep.get("duration"):
            lines.append("<itunes:duration>%s</itunes:duration>"
                         % _xml_escape(str(ep["duration"])))
        lines.append("</item>")
    lines += ["</channel>", "</rss>"]
    return "\n".join(lines)

# ----------------------------------------------------------------------- team
class Team:
    """Team workspace with an unlimited shared pool of members/projects."""
    ROLES = ("owner", "admin", "editor", "viewer")

    def __init__(self, name, owner=None):
        if not str(name).strip():
            raise ValueError("team name is required")
        self.name = str(name).strip()
        self.members = {}   # member -> role (unlimited)
        self.projects = {}  # project name -> project dict (unlimited)
        if owner:
            self.add_member(owner, "owner")

    @property
    def shared_pool(self):
        return {"members": dict(self.members),
                "projects": copy.deepcopy(self.projects),
                "unlimited": True, "member_limit": None, "project_limit": None}

    def add_member(self, member, role="editor"):
        if role not in self.ROLES:
            raise ValueError("unknown role: %r" % role)
        if not str(member).strip():
            raise ValueError("member is required")
        self.members[str(member)] = role
        return self

    def remove_member(self, member):
        self.members.pop(str(member), None)
        return self

    def set_role(self, member, role):
        if str(member) not in self.members:
            raise ValueError("not a team member: %r" % member)
        return self.add_member(member, role)

    def role_of(self, member):
        return self.members.get(str(member))

    def can_edit(self, member):
        return self.role_of(member) in ("owner", "admin", "editor")

    def add_project(self, project, name=None):
        project = copy.deepcopy(dict(project))
        key = name or project.get("title") or "project-%d" % (len(self.projects) + 1)
        project.setdefault("title", key)
        self.projects[str(key)] = project
        return self.projects[str(key)]

    def remove_project(self, name):
        self.projects.pop(str(name), None)
        return self

# --------------------------------------------------------------- custom style
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def custom_style(name, bg, ink, accent):
    """Validate and return a custom style dict in base-style shape."""
    if not re.match(r"^[\w][\w -]{0,63}$", str(name or "").strip()):
        raise ValueError("style name must be 1-64 word/space/hyphen chars")
    for label, value in (("bg", bg), ("ink", ink), ("accent", accent)):
        if not _HEX.match(str(value or "")):
            raise ValueError("%s must be a #RRGGBB hex colour" % label)
        if ImageColor is not None:
            ImageColor.getrgb(str(value))  # Pillow validation
    if bg.lower() == ink.lower():
        raise ValueError("bg and ink must differ for legibility")
    return {"name": str(name).strip(),
            **_style(bg.lower(), ink.lower(), accent.lower(), 3, 0.5, "none"),
            "custom": True}
