# WhiteboardForge — our Golpo, free, everything unlocked
Clean-room reverse-engineer of Golpo AI: prompt/doc/script -> narrated animated
explainer. Original code/assets. Paid options FREE: unlimited, no watermark,
color, branding, API, 9:16+16:9, scene editing, captions, chapters, storyboard.
Run: pip install pillow edge-tts piper-tts; python3 forge.py --title X --prompt Y
--style whiteboard --kind explainer ; python3 server.py (dashboard backend :8766)
Styles: whiteboard, canvas, 2d, 3d, chalkboard, infographic, stickman, documentary.
Diagrams: title flow timeline list compare stat cycle recap.
Kinds: explainer money history bible stoic news business shorts podcast product.
Voices: full 30 Google Gemini TTS catalog incl Algenib + channel presets
(Chronos/Revelation=Algenib, Money=Reginald deep English male, Truths=Charon,
CFB=Orus, AI=Puck, Stoic=Sadaltager, Scripture=Algenib (Gacrux BANNED owner-rejected 2026-12-22), Sadie=Sulafat).
Render: Gemini 3.8 Flash TTS if GEMINI_API_KEY, else free Piper/edge mapped.
Free Google video: Flow 50 credits/day, Veo 3.1 Lite + Gemini Omni Flash 1.2;
forge exports flow_prompts.txt per scene. (3.8 = Gemini 3.8 Flash TTS voice.)
Guru/editor: Galloway/Hoyos/Donaldson/Rosenblum structure; Pollard/Sixel/Coates/
Murch/Wall/Schoonmaker editor seats, >90 gate. See GURU-EDITOR-STRUCTURE.md.
Pipeline: pipeline-core/WHITEBOARD-FORGE-LAW.md, all 23 pipelines.

VOICE GATE (2026-12-22): narrator Algenib every channel (VOICE-LAW); no
silent Piper/Translate/edge fallback (cannot render Algenib = SEND_BACK,
rotate Gemini account/key). Build requires project voice_audition evidence:
`forge.py --project X --audition` renders sample+template; humanizer listens
full sample, score/pacing/breathing >90, tts rate/pitch locked to audition.
Final publishable only via `--verify-final storyboard.json evidence.json`:
humanizer final listen >90 bound to final_sha256. Captions never ahead.
