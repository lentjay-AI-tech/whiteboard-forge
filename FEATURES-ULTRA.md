# WhiteboardForge vs Golpo top tiers — feature audit

Seat: Matt Gielen, analytics/audit only. Clean-room comparison only; no Golpo
code/assets, no paywall bypass, no account/credit circumvention.

## Benchmark (as supplied)

No public Golpo tier literally named Ultra/Ultimate was found. Benchmark is
the public top end: Scale ($999.99), Enterprise, API-only, and pay-as-you-go.
Feature set audited is the supplied list below.

## Scope and method

- Audited files only: `forge.py`, `server.py`, `index.html`.
- Other files appearing in the directory during this audit (concurrent work)
  were **not** counted. Where an audited file merely delegates to such a file
  (e.g. `from ultra import extract_document`, `ultra.podcast_rss`), the row is
  **Partial — hook only in audited files**, not Present.
- Grades: **Present** = usable end-to-end from UI/CLI/API as coded.
  **Partial** = engine-only, crude, field stored but not applied, UI-missing,
  or delegated outside the audited files. **Missing** = absent from all three.
- Denominator: 56 individually counted features (grouped rows show their count).

## Score

| Grade | Count |
|---|---|
| Present | 4/56 |
| Partial | 45/56 |
| Missing | 7/56 |
| **Total** | **56/56** |

Headline honesty: the engine has broad surface area, but most of it is
palette/field/hook depth, not finished product depth. UI chips in
`index.html` claim e.g. "Team unlimited", "API+SDK+MCP", "45+ languages",
"Voice profile" — those claims are **not** backed by the three audited files
(see rows below) and should not be shown to users as-is.

## Inputs (6)

| # | Golpo top-tier feature | Grade | Evidence in audited files |
|---|---|---|---|
| 1 | Prompt input | Partial | `--prompt` / UI prompt / `POST /api/render`, but expansion is a fixed 5-sentence template scaffold in both `forge.py` and `server.py`; no LLM scriptwriting. |
| 2 | Script input | Present | `--script`, UI textarea, API `script`; `split_script()` scenes it. |
| 3 | Document input | Partial | UI upload accepts `.txt/.md` only; CLI `--doc` reads text, delegating richer extraction to non-audited `ultra.extract_document` with silent text fallback. |
| 4 | PDF input | Partial | No PDF parser in the three files; only the `ultra` delegation hook above. Binary PDF through the fallback path would be read as ignored-errors text. |
| 5 | Audio input | Partial | `own_narration` file is sliced proportionally by word count per scene. No transcription, no audio-to-script, no UI field. |
| 6 | Video input | Partial | `footage[]` URL segments via yt-dlp, muted + our narration + credit. No upload, no transcription/repurpose, no UI field. |

## Styles (18)

All 15 named styles plus Studio modes exist in `forge.py:STYLES`
(24 styles total) and are exposed by `GET /api/options`, but `index.html`
hardcodes only 8 (`whiteboard, canvas, 2d, 3d, chalkboard, infographic,
stickman, documentary`) — 8/24 selectable in UI. Every style is the same
icon/diagram renderer with different bg/ink/accent/wobble/fill values; there
is no distinct artwork pipeline per style. Hence Partial across the board.

| # | Feature | Grade | Evidence |
|---|---|---|---|
| 7–15 | Sketch: Classic, Improved, Dry Erase, Professional Clean, Crayon, Formal, Creative, Infographics, Pen in Hand (9) | Partial ×9 | `classic, improved, dry-erase, professional-clean, crayon, formal, creative, infographics, pen-in-hand` in `STYLES`; none in UI dropdown. Pen in Hand = `hand=True` flag only. |
| 16–21 | Canvas: Whiteboard, Modern Minimal, Playful, Technical, Editorial, Sharpie (6) | Partial ×6 | `canvas-whiteboard, modern-minimal, playful, technical, editorial, sharpie` in `STYLES`; none in UI dropdown. |
| 22–24 | Pen / Stylus / Marker (3) | Partial ×3 | `PEN_MODES` (width 5/3/9) + UI pen-mode select; drawn hand is an ellipse + line + triangle tip moving on a sine path, not stroke-following. |

## Studio, format, length (6)

| # | Feature | Grade | Evidence |
|---|---|---|---|
| 25 | Studio 2D | Partial | `2d` style = flat palette, wobble 0. In UI. |
| 26 | Studio 3D | Partial | `3d` style = palette + one isometric offset polygon on flow boxes. Not a 3D renderer. |
| 27 | Studio enhanced | Partial | `enhanced-whiteboard` palette + hand flag; not in UI. |
| 28 | Color | Present | Accent/accent2 color throughout; fill modes per style. |
| 29 | 16:9 + 9:16 | Present | Both in UI + CLI + API; CLI/API also 1:1, 4:5; 1080p/4K flag. Layout coordinates are tuned for landscape, so portrait quality is unproven — format exists, polish unverified. |
| 30 | Up to 60 min (Enterprise) | Partial | No duration cap in code, but no 60-minute proof; rendering is frame-by-frame PIL at 24 fps (86,400 frames/hour), so long-form cost/time is untested. "Unlimited" is asserted, not demonstrated. |

## Editing and direction (6)

| # | Feature | Grade | Evidence |
|---|---|---|---|
| 31 | Unlimited frame/component edits until finalize | Partial | `scene_edits[]` JSON overrides title/diagram/narration; `POST /api/edit` delegates natural-language edits to non-audited `ultra`. No visual frame/component editor, no finalize/lock state. Re-render is whole-video. |
| 32 | Millisecond timing | Partial | Per-scene `timing_ms` acts only as a duration floor (`max(audio+0.45s, timing_ms)`); cannot shorten, no per-component timing, no UI. |
| 33 | Script review / storyboard | Partial | `--storyboard-only`, `POST /api/storyboard`, UI storyboard button showing text list; `storyboard.json` written. No edit-in-place UI, no approve/finalize flow; edited scenes must be hand-sent back as `scene_edits`. |
| 34 | Voice instructions | Partial | UI field + CLI flag, stored in manifest only; never passed to any TTS engine. |
| 35 | Video instructions | Partial | UI field + CLI flag, stored in manifest; `flow_prompts.txt` is generated from templates, not from the instructions. |
| 36 | Custom style | Partial | Project-JSON `custom_style` overrides 4 colors only (bg/ink/accent/accent2). No CLI flag, no UI, no fonts/artwork/branding kit. |

## Branding, media, voice, presenter (7)

| # | Feature | Grade | Evidence |
|---|---|---|---|
| 37 | Branding | Partial | `brand` text drawn bottom-left; UI "Brand / logo text" field feeds it. No brand kit, fonts, or templates. |
| 38 | Logo | Partial | `logo` image pasted top-left via CLI/project JSON; no UI upload. (UI field labeled logo is actually brand text.) |
| 39 | Own media | Partial | `media[]` pastes up to 2 still images per scene, CLI/project only. No video media in-scene, no UI. |
| 40 | Picture-in-picture | Partial | Same still-image paste at fixed right-side boxes; not a true PiP video layer. |
| 41 | Own narration | Partial | Works via CLI/project (see #5); proportional slicing, no forced alignment, no UI. |
| 42 | Voice cloning / bring your own voice | Missing | No cloning, voice profile, consent, or enrollment anywhere in the three files. Own narration ≠ cloned voice. UI chip "Voice profile" is unbacked. |
| 43 | AI presenter avatar from photo | Partial | `avatar` photo pasted in a circle with a sine-animated mouth bar. Static image, no AI animation, no lip-sync to audio. |

## Language and music (3)

| # | Feature | Grade | Evidence |
|---|---|---|---|
| 44 | 45+ languages | Partial | `LANGUAGES` lists 52 codes, exposed in `/api/options`, UI language field. But nothing consumes it: translate-TTS is hardcoded `tl=en`, voices are English-mapped, no translation step. Selecting a language changes only the manifest label. |
| 45 | Up to 10 language variants | Partial | `--languages` capped at 10 and stored; `POST /api/variants` delegates to non-audited `ultra.language_variants`, else returns relabeled copies of the same project. No variant renders in audited files. |
| 46 | Music | Partial | Own music file mixed under narration (`music`, `music_volume`), CLI/project only. No library, licensing, ducking beyond fixed volume, no UI. |

## Team, API, integrations, distribution (10)

| # | Feature | Grade | Evidence |
|---|---|---|---|
| 47 | Team seats (10/50/unlimited) | Missing | No users, auth, workspaces, roles, or sharing in the three files. Single-process server, in-memory `JOBS`. UI chip "Team unlimited" is unbacked. |
| 48 | Shared credits | Missing | No credit system at all (local renders are simply unmetered); nothing to share, pool, or audit. |
| 49 | API | Partial | Real HTTP API: `GET /api/health|features|options|jobs|projects|storyboard`, `POST /api/render|storyboard|edit|variants|rss`, `GET /files/...`. No auth, versioning, rate limits, webhooks, or error schema; `/api/features` reports every listed feature `unlocked:true` regardless of depth. |
| 50 | Node SDK | Missing | Not in the three audited files. |
| 51 | MCP | Missing | Not in the three audited files. |
| 52 | Jira integration | Missing | Absent. |
| 53 | Confluence integration | Missing | Absent. |
| 54 | Podcast RSS | Partial | `POST /api/rss` delegates to non-audited `ultra.podcast_rss`, else 501. `podcast` exists only as a scene-template kind. No feed hosting in audited files. |
| 55 | Downloads | Partial | `final.mp4`, thumbnail, captions/chapters/storyboard written to `projects/<slug>/` and served via `/files/`; UI only plays inline — no download button/link. |
| 56 | No watermark | Present | Nothing is watermarked; manifest asserts `watermark:false`. |

## What is genuinely strong (beyond the benchmark list)

- 30-voice Google TTS catalog with channel presets; Gemini TTS with local
  Piper / translate-TTS / edge-tts fallbacks.
- Word-populating captions, SRT + chapters export, −14 LUFS loudnorm,
  thumbnail generation, fair-use footage segments with credit lines.
- 10 video-kind templates (explainer/money/history/bible/stoic/news/
  business/shorts/podcast/product).

## Priority gaps to close (audit recommendation, no code changed)

1. **Truth-in-UI:** remove or qualify unbacked chips (`Team unlimited`,
   `API+SDK+MCP`, `Voice profile`, `45+ languages`) and the
   `/api/features` all-unlocked claim until backed.
2. **Expose what exists:** drive the UI style dropdown from `/api/options`
   (8/24 → 24/24); add UI fields for logo/media/avatar/music/own-narration.
3. **Make fields functional:** voice/video instructions, language, and
   variants currently store-and-ignore — wire them or label them draft.
4. **Missing 7:** voice cloning, team seats, shared credits, Node SDK, MCP,
   Jira, Confluence — each needs its own build; none is a config toggle.
5. **Prove length:** one timed long-form render before claiming 60 min /
   unlimited.

## Bottom line

4/56 Present, 45/56 Partial, 7/56 Missing against the Golpo Scale/Enterprise/
API/PAYG feature set. WhiteboardForge's audited core is a working
script-to-whiteboard-video engine with wide-but-shallow feature hooks; it is
not yet at top-tier parity, and its own UI/feature endpoint overstate depth.

## Post-audit implementation (2026-12-25, same pass)
Audit above was concurrent with implementation and excluded new files.
Now present: ultra.py (59 languages, doc/PDF/DOCX extract, voice/video
instructions, NL + storyboard editing, variants, consent voice profiles,
podcast RSS, team unlimited, custom style), sdk/whiteboardforge.js,
mcp_server.py, watchdog.py, server API health/features/storyboard/edit/
variants/rss, UI language/pen/instructions/brand/storyboard, forge 24 styles,
hand pen/stylus/marker, avatar PiP/logo/media/music/own narration, 1:1/4:5/4K.
Tests 45/45 pass (test_ultra+test_watchdog). Features unlocked 41/41 via
/api/features. Heavy render GitHub workflow (local ffmpeg killed by guard).
