#!/usr/bin/env python3
"""WhiteboardForge — clean-room Golpo-style explainer engine. Free/self-hosted.
Prompt/doc/script -> storyboard -> narrated animated explainer (draw-on visuals,
word-synced captions, -14 LUFS). No Golpo code/assets; original implementation.
Styles: whiteboard, canvas, 2d, 3d, chalkboard, infographic, stickman, documentary.
Voices: VOICE-LAW Algenib narrator every channel; 30-voice catalog is for
distinct caller/host roles only. Gacrux BANNED (owner rejected 2026-12-22).
No silent TTS fallback: an engine that cannot render Algenib SEND_BACKs.
Build requires voice-audition evidence (sample + humanizer listen >90);
publishable requires final listen >90 bound to final sha256. See
pipeline-core/VOICE-AUDITION-GATE-LAW.md.
Google video option: Flow Veo 3.1 Lite / Gemini Omni Flash (free 50 credits/day)
scene-clip prompts exported for pipeline Flow seats.
"""
import argparse, asyncio, hashlib, json, math, os, random, re, subprocess, sys, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).parent
GOOGLE_VOICES = [  # name, character, gender, free fallback edge voice
 ("Zephyr","Bright","F","en-US-AriaNeural"),("Puck","Upbeat","M","en-US-GuyNeural"),
 ("Charon","Informative","M","en-US-ChristopherNeural"),("Kore","Firm","F","en-US-JennyNeural"),
 ("Fenrir","Excitable","M","en-US-EricNeural"),("Leda","Youthful","F","en-US-AnaNeural"),
 ("Orus","Firm","M","en-US-RogerNeural"),("Aoede","Breezy","F","en-US-MichelleNeural"),
 ("Callirrhoe","Easy-going","F","en-US-SaraNeural"),("Autonoe","Bright","F","en-GB-SoniaNeural"),
 ("Enceladus","Breathy","M","en-US-SteffanNeural"),("Iapetus","Clear","M","en-GB-RyanNeural"),
 ("Umbriel","Easy-going","M","en-AU-WilliamNeural"),("Algieba","Smooth","M","en-US-DavisNeural"),
 ("Despina","Smooth","F","en-US-AmberNeural"),("Erinome","Clear","F","en-GB-LibbyNeural"),
 ("Algenib","Gravelly","M","en-US-ChristopherNeural"),("Rasalgethi","Informative","M","en-US-BrianNeural"),
 ("Laomedeia","Upbeat","F","en-AU-NatashaNeural"),("Achernar","Soft","F","en-US-AshleyNeural"),
 ("Alnilam","Firm","M","en-US-AndrewNeural"),("Schedar","Even","M","en-CA-LiamNeural"),
 ("Gacrux","Mature","F","en-US-ElizabethNeural"),("Pulcherrima","Forward","F","en-US-CoraNeural"),
 ("Achird","Friendly","M","en-US-BrandonNeural"),("Zubenelgenubi","Casual","M","en-US-JasonNeural"),
 ("Vindemiatrix","Gentle","F","en-US-EmmaNeural"),("Sadachbia","Lively","M","en-IE-ConnorNeural"),
 ("Sadaltager","Knowledgeable","M","en-GB-ThomasNeural"),("Sulafat","Warm","F","en-US-NancyNeural")]
CHANNEL_VOICES = {c: "Algenib" for c in (  # VOICE-LAW 2026-12-15, all channels
 "chronos-ledger","under-10-minute-money","under-10-minute-truths",
 "closed-for-business","ai-automation","stoic-sovereign-composite",
 "written-in-scripture","revelation-show","rabbit-hole-radio",
 "sadie-on-a-budget","atlas-files","grid-down-protocol","default")}
CTA_VOICES = {"under-10-minute-money": "Reginald (deep English male)"}  # CTA only, never narrator
NARRATOR_VOICE = "Algenib"
BANNED_NARRATOR_VOICES = ("gacrux", "enceladus", "avocado")  # Gacrux owner-rejected 2026-12-22
NON_RENDERING_ENGINES = ("piper", "google-translate-tts", "translate_tts", "edge-tts", "edge_tts")
class VoiceGateError(RuntimeError): pass

def _humanizer_reasons(where, h, full_key):
    r=[]; h=h or {}; seat=str(h.get("seat") or ""); modeled=str(h.get("modeled_on") or "")
    if not seat or not modeled or any(g in (seat+modeled).lower() for g in ("generic","tbd","unknown","unnamed","agent","team")):
        r.append(f"{where}: named humanizer seat/modeled_on missing/generic")
    if h.get(full_key) is not True: r.append(f"{where}.{full_key}!=True (no full listen)")
    for k in ("score","pacing_score","breathing_score"):
        v=h.get(k)
        if not isinstance(v,(int,float)) or isinstance(v,bool) or v<=90: r.append(f"{where}.{k}={v!r} not >90")
    return r

def voice_gate_reasons(ev, final_sha256=None, channel="", require_final=True):
    """Audition+listen gate; [] = PASS. See VOICE-AUDITION-GATE-LAW.md."""
    if not isinstance(ev,dict) or not ev:
        return ["voice_audition evidence missing: run --audition, humanizer listens, scores >90"]
    r=[]; voice=str(ev.get("voice") or "")
    if voice.lower() in BANNED_NARRATOR_VOICES: r.append(f"narrator voice {voice!r} BANNED (owner-rejected)")
    elif voice!=NARRATOR_VOICE: r.append(f"narrator voice {voice!r} != {NARRATOR_VOICE!r} (VOICE-LAW)")
    engine=str(ev.get("engine") or "")
    if not engine: r.append("engine missing")
    elif any(e in engine.lower() for e in NON_RENDERING_ENGINES):
        r.append(f"engine {engine!r} cannot render {NARRATOR_VOICE}; silent fallback substitution")
    elif NARRATOR_VOICE.lower() not in engine.lower(): r.append(f"engine {engine!r} does not name actual voice {NARRATOR_VOICE}")
    if not re.fullmatch(r"[0-9a-f]{64}",str(ev.get("sample_sha256") or "")): r.append("sample_sha256 missing/not sha256")
    if not isinstance(ev.get("sample_seconds"),(int,float)) or ev["sample_seconds"]<20: r.append("sample_seconds <20")
    tts=ev.get("tts") or {}
    for k,lo,hi in (("rate_pct",-20,10),("pitch_hz",-10,10)):
        v=tts.get(k)
        if not isinstance(v,(int,float)) or not lo<=v<=hi: r.append(f"tts.{k}={v!r} outside [{lo},{hi}]")
    r+=_humanizer_reasons("humanizer",ev.get("humanizer"),"listened_full_sample")
    lo,hi=(100,165) if "scripture" in str(channel) else (100,175)
    if not isinstance(ev.get("wpm"),(int,float)) or not lo<=ev["wpm"]<=hi: r.append(f"wpm={ev.get('wpm')!r} outside [{lo},{hi}]")
    if not isinstance(ev.get("max_breath_words"),(int,float)) or ev["max_breath_words"]>26: r.append(f"max_breath_words={ev.get('max_breath_words')!r} >26")
    if not isinstance(ev.get("scene_gap_s"),(int,float)) or not 0.3<=ev["scene_gap_s"]<=1.0: r.append(f"scene_gap_s={ev.get('scene_gap_s')!r} outside [0.3,1.0]")
    if not isinstance(ev.get("caption_max_lead_s"),(int,float)) or ev["caption_max_lead_s"]>0.05: r.append(f"caption_max_lead_s={ev.get('caption_max_lead_s')!r} >0.05 (captions ahead)")
    if require_final:
        fl=ev.get("final_listen") or {}; fsha=str(fl.get("final_sha256") or "")
        if not re.fullmatch(r"[0-9a-f]{64}",fsha): r.append("final_listen.final_sha256 missing")
        elif final_sha256 and fsha!=final_sha256: r.append("final_listen hash != final file hash (rebuild invalidates listen)")
        r+=_humanizer_reasons("final_listen",fl,"listened_full")
    return r

def max_breath_words(text):
    return max((len(g.split()) for g in re.split(r"[.!?,;:]",text)),default=0)

def resolve_voice(project):
    voice=project.get("voice") or CHANNEL_VOICES.get(project.get("channel","default"),NARRATOR_VOICE)
    if str(voice).lower() in BANNED_NARRATOR_VOICES or voice!=NARRATOR_VOICE:
        raise VoiceGateError(f"SEND_BACK narrator voice {voice!r}: Algenib only, Gacrux/Enceladus/avocado banned")
    return voice

def caption_words_shown(t, nwords, speech_dur, words=None):
    """Words populate as spoken, NEVER ahead (0 at t=0)."""
    if words: return sum(1 for off,_,_ in words if off<=t)
    if t<=0 or speech_dur<=0: return 0
    return min(nwords,int(max(0.0,t-0.15)/speech_dur*nwords))

STYLES = {
 "whiteboard": dict(bg=(252,252,248),ink=(25,25,30),accent=(200,40,40),accent2=(30,90,200),wobble=2.2,fill=False),
 "canvas":     dict(bg=(250,246,235),ink=(35,35,45),accent=(230,120,30),accent2=(20,150,140),wobble=1.2,fill=True),
 "2d":         dict(bg=(240,248,255),ink=(20,30,60),accent=(255,90,90),accent2=(60,170,255),wobble=0,fill=True),
 "3d":         dict(bg=(235,240,250),ink=(25,35,70),accent=(120,80,255),accent2=(0,190,200),wobble=0,fill=True,iso=True),
 "chalkboard": dict(bg=(38,70,58),ink=(245,245,240),accent=(255,220,90),accent2=(160,230,255),wobble=2.6,fill=False),
 "infographic":dict(bg=(255,255,255),ink=(15,20,35),accent=(0,170,120),accent2=(255,160,0),wobble=0,fill=True),
 "stickman":   dict(bg=(255,255,252),ink=(20,20,20),accent=(220,50,50),accent2=(50,120,220),wobble=3.0,fill=False,stick=True),
 "documentary":dict(bg=(242,238,230),ink=(40,35,30),accent=(160,60,40),accent2=(90,110,90),wobble=0.6,fill=True),
 # Sketch family (clean-room equivalents, all unlocked)
 "classic":dict(bg=(255,255,255),ink=(20,20,20),accent=(20,20,20),accent2=(120,120,120),wobble=2.0,fill=False),
 "improved":dict(bg=(252,252,248),ink=(25,25,30),accent=(200,40,40),accent2=(30,90,200),wobble=1.6,fill=True),
 "dry-erase":dict(bg=(248,252,255),ink=(30,60,140),accent=(220,40,40),accent2=(20,160,90),wobble=1.4,fill=False),
 "professional-clean":dict(bg=(255,255,255),ink=(30,35,50),accent=(0,110,200),accent2=(0,180,160),wobble=0.4,fill=True),
 "crayon":dict(bg=(255,250,235),ink=(90,50,30),accent=(240,90,40),accent2=(60,170,80),wobble=3.4,fill=True),
 "formal":dict(bg=(245,243,238),ink=(35,35,45),accent=(120,90,30),accent2=(70,80,110),wobble=0.5,fill=False),
 "creative":dict(bg=(255,244,250),ink=(60,30,90),accent=(240,60,160),accent2=(40,200,220),wobble=2.4,fill=True),
 "infographics":dict(bg=(255,255,255),ink=(15,20,35),accent=(0,170,120),accent2=(255,160,0),wobble=0,fill=True),
 "pen-in-hand":dict(bg=(252,252,248),ink=(25,25,30),accent=(200,40,40),accent2=(30,90,200),wobble=2.2,fill=False,hand=True),
 # Canvas family
 "canvas-whiteboard":dict(bg=(252,252,248),ink=(25,25,30),accent=(200,40,40),accent2=(30,90,200),wobble=1.2,fill=True),
 "modern-minimal":dict(bg=(250,250,250),ink=(25,25,25),accent=(255,90,60),accent2=(40,40,40),wobble=0,fill=True),
 "playful":dict(bg=(255,248,220),ink=(50,40,90),accent=(255,110,60),accent2=(60,190,220),wobble=1.8,fill=True),
 "technical":dict(bg=(235,245,255),ink=(15,45,90),accent=(0,120,220),accent2=(255,140,0),wobble=0.3,fill=True),
 "editorial":dict(bg=(248,244,236),ink=(30,28,25),accent=(180,40,40),accent2=(90,90,90),wobble=0.6,fill=True),
 "sharpie":dict(bg=(255,255,255),ink=(10,10,10),accent=(220,30,30),accent2=(30,30,220),wobble=1.0,fill=False),
 "enhanced-whiteboard":dict(bg=(250,252,255),ink=(20,30,60),accent=(230,60,60),accent2=(30,140,220),wobble=1.0,fill=True,hand=True)}
PEN_MODES={"pen":dict(width=5,hand=True),"stylus":dict(width=3,hand=True),"marker":dict(width=9,hand=True),"none":dict(width=5,hand=False)}
LANGUAGES=["en","es","fr","de","it","pt","nl","pl","ru","uk","tr","ar","he","fa","ur","hi","bn","ta","te","mr","pa","gu","kn","ml","zh","ja","ko","vi","th","id","ms","tl","sw","ha","yo","ig","am","sv","no","da","fi","cs","sk","hu","ro","bg","hr","sr","el","ca","eu","gl"]
TEMPLATES = {  # video kind -> scene diagram rotation + hook pattern
 "explainer":["title","flow","list","compare","stat","cycle","recap"],
 "money":["title","stat","compare","flow","list","recap"],
 "history":["title","timeline","flow","compare","recap"],
 "bible":["title","timeline","list","flow","recap"],
 "stoic":["title","list","compare","cycle","recap"],
 "news":["title","stat","flow","compare","recap"],
 "business":["title","flow","stat","compare","list","recap"],
 "shorts":["title","stat","list","recap"],
 "podcast":["title","list","compare","recap"],
 "product":["title","list","compare","stat","recap"]}
FONT_B="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def font(sz,bold=True): return ImageFont.truetype(FONT_B if bold else FONT_R,sz)

def split_script(text, kind="explainer"):
    text=re.sub(r"\s+"," ",text.strip())
    sents=[s.strip() for s in re.split(r"(?<=[.!?])\s+",text) if len(s.split())>=3]
    if not sents: sents=[text]
    scenes=[]
    for i,s in enumerate(sents):
        words=s.split()
        title=" ".join(words[:6]).strip(" ,.;:").title()
        STOP=set("that this with from they them then than what when where which while about would there their these those into over under again most more much many means start starts heavy quietly single every really actually just like gets make makes take takes look looks come comes goes going".split())
        kws=[w.strip(".,!?").lower() for w in words if len(w)>4 and w.strip(".,!?").lower() not in STOP][:4]
        scenes.append(dict(idx=i,narration=s,title=title,keywords=kws,
                           diagram=(TEMPLATES.get(kind,TEMPLATES["explainer"])[1+(i%(len(TEMPLATES.get(kind,TEMPLATES["explainer"]))-1))] if i else "title")))
    return scenes

def wob_line(d,p1,p2,ink,w=5,wob=2.0,rng=None):
    rng=rng or random
    pts=[]
    for t in [i/12 for i in range(13)]:
        x=p1[0]+(p2[0]-p1[0])*t+(rng.uniform(-wob,wob) if 0<t<1 else 0)
        y=p1[1]+(p2[1]-p1[1])*t+(rng.uniform(-wob,wob) if 0<t<1 else 0)
        pts.append((x,y))
    d.line(pts,fill=ink,width=w,joint="curve")

def wob_box(d,box,ink,w=5,wob=2.0,fill=None,rng=None):
    x0,y0,x1,y1=box
    if fill: d.rounded_rectangle(box,radius=22,fill=fill)
    for a,b in [((x0,y0),(x1,y0)),((x1,y0),(x1,y1)),((x1,y1),(x0,y1)),((x0,y1),(x0,y0))]:
        wob_line(d,a,b,ink,w,wob,rng)

def arrow(d,p1,p2,ink,w=6,wob=2.0,rng=None):
    wob_line(d,p1,p2,ink,w,wob,rng)
    ang=math.atan2(p2[1]-p1[1],p2[0]-p1[0])
    for da in (2.6,-2.6):
        d.line([p2,(p2[0]+34*math.cos(ang+da),p2[1]+34*math.sin(ang+da))],fill=ink,width=w)

def wrap(d,text,f,maxw):
    lines=[]
    for para in text.split("\n"):
        cur=""
        for w in para.split():
            t=(cur+" "+w).strip()
            if d.textlength(t,font=f)<=maxw: cur=t
            else: lines.append(cur); cur=w
        if cur: lines.append(cur)
    return lines

def draw_icon(d,cx,cy,r,kind,ink,acc,wob,rng):
    if kind=="money":
        d.ellipse([cx-r,cy-r,cx+r,cy+r],outline=ink,width=6)
        d.text((cx,cy),"$",font=font(int(r*1.2)),fill=acc,anchor="mm")
    elif kind=="chart":
        for i,h in enumerate([.4,.65,.9]):
            x=cx-r+i*r*0.8; wob_box(d,[x,cy+r-h*2*r,x+r*.55,cy+r],ink,5,wob,acc if i==2 else None,rng)
        arrow(d,(cx-r,cy+r*.2),(cx+r,cy-r),acc,6,wob,rng)
    elif kind=="clock":
        d.ellipse([cx-r,cy-r,cx+r,cy+r],outline=ink,width=6)
        wob_line(d,(cx,cy),(cx,cy-r*.65),ink,6,wob,rng); wob_line(d,(cx,cy),(cx+r*.5,cy+r*.25),acc,6,wob,rng)
    elif kind=="book":
        wob_box(d,[cx-r,cy-r*.75,cx+r,cy+r*.75],ink,6,wob,None,rng)
        wob_line(d,(cx,cy-r*.75),(cx,cy+r*.75),ink,5,wob,rng)
    elif kind=="people":
        for dx in (-r*.55,r*.55):
            d.ellipse([cx+dx-r*.32,cy-r,cx+dx+r*.32,cy-r*.36],outline=ink,width=6)
            d.arc([cx+dx-r*.55,cy-r*.2,cx+dx+r*.55,cy+r],180,360,fill=ink,width=6)
    elif kind=="shield":
        pts=[(cx,cy-r),(cx+r*.8,cy-r*.55),(cx+r*.8,cy+r*.3),(cx,cy+r),(cx-r*.8,cy+r*.3),(cx-r*.8,cy-r*.55)]
        d.polygon(pts,outline=ink,width=6); d.line([(cx-r*.35,cy),(cx-r*.05,cy+r*.35),(cx+r*.45,cy-r*.4)],fill=acc,width=8)
    elif kind=="bulb":
        d.ellipse([cx-r*.7,cy-r,cx+r*.7,cy+r*.4],outline=ink,width=6)
        for a in range(0,360,45):
            x1,y1=cx+math.cos(math.radians(a))*r*.95,cy-r*.3+math.sin(math.radians(a))*r*.95
            x2,y2=cx+math.cos(math.radians(a))*r*1.2,cy-r*.3+math.sin(math.radians(a))*r*1.2
            wob_line(d,(x1,y1),(x2,y2),acc,5,wob,rng)
        wob_box(d,[cx-r*.3,cy+r*.45,cx+r*.3,cy+r*.85],ink,5,wob,None,rng)
    else:  # star / idea
        pts=[]
        for i in range(10):
            a=-math.pi/2+i*math.pi/5; rr=r if i%2==0 else r*.45
            pts.append((cx+rr*math.cos(a),cy+rr*math.sin(a)))
        d.polygon(pts,outline=ink,width=6)

ICON_MAP=[("money|dollar|price|cost|pay|bank|market|stock|invest","money"),
 ("grow|rise|chart|percent|rate|gain|crash|fall","chart"),("time|year|day|history|when|first|then","clock"),
 ("book|story|bible|read|learn|teach","book"),("people|man|woman|family|team|they|we","people"),
 ("safe|protect|risk|guard|rule|law","shield"),("idea|think|mind|know|why|how","bulb")]
def pick_icon(scene):
    t=(scene["narration"]+" "+" ".join(scene["keywords"])).lower()
    for pat,k in ICON_MAP:
        if re.search(pat,t): return k
    return "star"

def render_scene(scene,style_name,W,H,progress,words_shown,total_words,video_title,overlay=None):
    overlay=overlay or {}
    st=dict(STYLES.get(style_name,STYLES["whiteboard"]))
    if overlay.get("custom_style"):
        cs=overlay["custom_style"]
        for k in ("bg","ink","accent","accent2"):
            if k in cs: st[k]=tuple(cs[k]) if isinstance(cs[k],(list,tuple)) else cs[k]
    rng=random.Random(scene["idx"]*77+3)
    img=Image.new("RGB",(W,H),st["bg"]); d=ImageDraw.Draw(img,"RGBA")
    ink,acc,acc2,wob=st["ink"],st["accent"],st["accent2"],st["wobble"]
    # paper grid dots
    for x in range(60,W,90):
        for y in range(60,H-140,90): d.ellipse([x,y,x+4,y+4],fill=ink+(28,))
    d.ellipse([-160,H-420,240,H-20],fill=acc2+(26,)); d.ellipse([W-260,-180,W+140,220],fill=acc+(22,))
    # header bar + scene number
    d.rectangle([0,0,W,14],fill=acc)
    d.text((W-70,44),f"{scene['idx']+1}",font=font(44),fill=acc,anchor="mm")
    d.ellipse([W-112,8,W-28,92],outline=acc,width=5)
    diag=scene["diagram"]; p=min(1.0,progress*1.6)  # draw-on completes early, hold rest
    title_lines=wrap(d,scene["title"] if diag!="title" else video_title,font(64 if diag=="title" else 54),W-260)
    ty=120 if diag!="title" else H//2-260
    for i,ln in enumerate(title_lines[:3]):
        if p> i*0.18:
            d.text((W//2,ty+i*72),ln,font=font(64 if diag=="title" else 54),fill=ink,anchor="mm")
    # underline draw-on
    if title_lines:
        uw=min(W-400,max(d.textlength(l,font=font(54)) for l in title_lines)+40)
        wob_line(d,(W//2-uw/2*p,ty+len(title_lines[:3])*72-6),(W//2+uw/2*p,ty+len(title_lines[:3])*72-6),acc,7,wob,rng)
    cy=H//2+60; icon=pick_icon(scene)
    kws=scene["keywords"] or ["idea"]
    if diag=="title":
        d.ellipse([W//2-210,cy-40,W//2+210,cy+380],fill=acc+(28,))
        if p>0.35: draw_icon(d,W//2,cy+140,150,icon,ink,acc,wob,rng)
    elif diag in ("flow","timeline"):
        n=min(4,max(2,len(kws))); bw=(W-320)//n
        for i in range(n):
            if p < 0.25+i*0.18: break
            x=160+i*bw; fill=(acc2+(60,)) if st["fill"] else None
            if st.get("iso"): d.polygon([(x+18,cy-90),(x+bw-70+18,cy-90),(x+bw-70,cy-64),(x,cy-64)],fill=acc2+(120,))
            wob_box(d,[x,cy-130,x+bw-88,cy+150],ink,6,wob,fill,rng)
            draw_icon(d,x+(bw-88)//2,cy-20,64,icon if i==0 else "star",ink,acc,wob,rng)
            lbl=(kws[i] if i<len(kws) else f"step {i+1}").title()
            d.text((x+(bw-88)//2,cy+92),lbl[:14],font=font(38),fill=ink,anchor="mm")
            if i<n-1 and p>0.4+i*0.18: arrow(d,(x+bw-80,cy+16),(x+bw-8,cy+16),acc,7,wob,rng)
    elif diag=="list":
        items=[w.title() for w in kws[:4]] or ["Key point"]
        for i,it in enumerate(items):
            if p<0.25+i*0.18: break
            y=cy-190+i*130
            d.ellipse([300,y-34,368,y+34],outline=acc,width=6)
            d.text((334,y),str(i+1),font=font(40),fill=acc,anchor="mm")
            d.text((410,y),it,font=font(56),fill=ink,anchor="lm")
            wob_line(d,(410,y+42),(410+min(700,120+len(it)*26)*p,y+42),acc2,5,wob,rng)
    elif diag=="compare":
        for i,(lbl,col) in enumerate([(kws[0].title() if kws else "Before",acc),
                                      (kws[1].title() if len(kws)>1 else "After",acc2)]):
            if p<0.25+i*0.3: break
            x=240+i*(W//2-160)
            wob_box(d,[x,cy-170,x+W//2-320,cy+150],ink,6,wob,(col+(45,)) if st["fill"] else None,rng)
            draw_icon(d,x+(W//2-320)//2,cy-40,70,icon if i==0 else "chart",ink,col,wob,rng)
            d.text((x+(W//2-320)//2,cy+92),lbl[:18],font=font(42),fill=ink,anchor="mm")
        if p>0.6: d.text((W//2,cy),"VS",font=font(56),fill=acc,anchor="mm")
    elif diag=="stat":
        nums=re.findall(r"\d[\d,.]*%?",scene["narration"])
        big=nums[0] if nums else f"{len(scene['narration'].split())}"
        if p>0.3:
            d.text((W//2-260,cy),big,font=font(190),fill=acc,anchor="mm")
            draw_icon(d,W//2+330,cy,110,"chart",ink,acc2,wob,rng)
            d.text((W//2,cy+190),(kws[0].title() if kws else "Key number"),font=font(44),fill=ink,anchor="mm")
    elif diag=="cycle":
        n=4
        for i in range(n):
            if p<0.25+i*0.18: break
            a=-math.pi/2+i*math.pi/2; x,y=W//2+330*math.cos(a),cy+210*math.sin(a)
            d.ellipse([x-95,y-95,x+95,y+95],outline=ink,width=6)
            draw_icon(d,x,y-18,40,icon if i==0 else "star",ink,acc,wob,rng)
            d.text((x,y+52),(kws[i].title() if i<len(kws) else str(i+1))[:12],font=font(30),fill=ink,anchor="mm")
            a2=a+math.pi/2; arrow(d,(W//2+330*math.cos(a+0.5),cy+210*math.sin(a+0.5)),
                                   (W//2+330*math.cos(a2-0.5),cy+210*math.sin(a2-0.5)),acc,6,wob,rng)
    else:  # recap
        if p>0.3: draw_icon(d,W//2,cy-60,120,"shield",ink,acc,wob,rng)
        d.text((W//2,cy+150),"Remember this",font=font(52),fill=ink,anchor="mm")
    if st.get("stick"):
        sx,sy=170,H-330
        d.ellipse([sx-42,sy-150,sx+42,sy-66],outline=ink,width=7)
        wob_line(d,(sx,sy-66),(sx,sy+60),ink,7,wob,rng)
        wob_line(d,(sx,sy-30),(sx+95,sy-95),ink,7,wob,rng)  # pointing arm
        wob_line(d,(sx,sy-30),(sx-70,sy+25),ink,7,wob,rng)
        wob_line(d,(sx,sy+60),(sx-65,sy+150),ink,7,wob,rng)
        wob_line(d,(sx,sy+60),(sx+65,sy+150),ink,7,wob,rng)
    # own media / PiP / avatar presenter / logo / branding (all unlocked)
    def _paste(path,box,circle=False):
        try:
            im=Image.open(path).convert("RGBA"); im.thumbnail((box[2]-box[0],box[3]-box[1]))
            x=box[0]+(box[2]-box[0]-im.width)//2; y=box[1]+(box[3]-box[1]-im.height)//2
            if circle:
                m=Image.new("L",im.size,0); ImageDraw.Draw(m).ellipse([0,0,im.width,im.height],fill=255); im.putalpha(m)
            img.paste(im,(x,y),im)
        except Exception: pass
    media=(scene.get("media") or overlay.get("media") or [])
    if isinstance(media,str): media=[media]
    for i,mp in enumerate(media[:2]):
        _paste(mp,(W-470,120+i*330,W-90,430+i*330))
    if overlay.get("avatar"):
        d.ellipse([W-330,H-560,W-60,H-290],fill=acc+(70,),outline=acc,width=6)
        _paste(overlay["avatar"],(W-320,H-550,W-70,H-300),circle=True)
        # presenter mouth bar animates with progress (simple lip-sync cue)
        mh=8+int(18*abs(math.sin(progress*22)))
        d.rounded_rectangle([W-235,H-345-mh//2,W-155,H-345+mh//2],radius=8,fill=(180,40,40))
    if overlay.get("logo"): _paste(overlay["logo"],(36,30,300,150))
    if overlay.get("brand"):
        d.text((44,H-210),str(overlay["brand"])[:40],font=font(36),fill=acc,anchor="lm")
    pen=PEN_MODES.get(overlay.get("pen_mode","pen" if st.get("hand") else "none"),PEN_MODES["none"])
    if pen.get("hand") and progress<0.98:
        hx=int(W*0.18+W*0.64*min(1,progress*1.6)); hy=int(H*0.62-120*math.sin(progress*9))
        d.ellipse([hx-46,hy-46,hx+46,hy+46],fill=(242,194,155),outline=ink,width=5)  # hand
        d.line([(hx,hy),(hx+120,hy-170)],fill=ink,width=pen["width"]+7)  # pen/stylus/marker
        d.polygon([(hx,hy),(hx+22,hy-34),(hx-14,hy-22)],fill=acc)
    # captions: words populate as spoken, 1 line bottom size ~60 (scaled)
    cap=" ".join(scene["narration"].split()[:words_shown])
    if cap:
        cf=font(46); lines=wrap(d,cap,cf,W-240)[-2:]
        bh=len(lines)*58+26
        d.rounded_rectangle([90,H-bh-36,W-90,H-36],radius=18,fill=(0,0,0,185))
        for i,ln in enumerate(lines):
            d.text((W//2,H-bh-36+16+i*58),ln,font=cf,fill=(255,255,255),anchor="ma")
    return img

async def tts_scene(text,voice_name,out_mp3,rate_pct=-5,pitch_hz=0):
    """Render the NAMED voice or SEND_BACK. No Piper/Translate/edge fallback:
    those cannot render Algenib and silently substituted a generic voice
    (Babylon/Plagues 97/97 scenes google-translate-tts, owner-rejected).
    Rotate Gemini account/key on quota; never substitute the voice."""
    if voice_name!=NARRATOR_VOICE:
        raise VoiceGateError(f"SEND_BACK tts voice {voice_name!r} != {NARRATOR_VOICE}")
    if not (-20<=rate_pct<=10 and -10<=pitch_hz<=10):
        raise VoiceGateError(f"SEND_BACK tts rate_pct={rate_pct} pitch_hz={pitch_hz} out of range")
    key=os.environ.get("GEMINI_API_KEY")
    if not key:
        raise VoiceGateError("SEND_BACK GEMINI_API_KEY unset: cannot render Algenib; rotate account/key, no fallback voice")
    import urllib.request, base64
    body=json.dumps({"contents":[{"parts":[{"text":text}]}],
      "generationConfig":{"responseModalities":["AUDIO"],"speechConfig":
        {"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":voice_name}}}}}).encode()
    req=urllib.request.Request(
      "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-tts:generateContent",
      data=body,headers={"Content-Type":"application/json","x-goog-api-key":key})
    try:
        r=json.load(urllib.request.urlopen(req,timeout=120))
        pcm=base64.b64decode(r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    except Exception as e:
        raise VoiceGateError(f"SEND_BACK Gemini TTS failed ({e}); rotate account/key, no fallback voice")
    raw=str(out_mp3)+".pcm"; Path(raw).write_bytes(pcm)
    subprocess.run(["ffmpeg","-y","-f","s16le","-ar","24000","-ac","1","-i",raw,
                    "-codec:a","libmp3lame",str(out_mp3)],check=True,capture_output=True)
    return f"gemini-3.8-flash-tts:{voice_name}",None

def dur(path):
    r=subprocess.run(["ffprobe","-v","quiet","-show_entries","format=duration","-of","csv=p=0",str(path)],
                     capture_output=True,text=True)
    return float(r.stdout.strip())

def fetch_footage(url,outdir):
    """Download fair-use source once (yt-dlp on runner). Returns path or None."""
    import hashlib
    out=outdir/f"src-{hashlib.md5(url.encode()).hexdigest()[:8]}.mp4"
    if out.exists() and out.stat().st_size>100000: return out
    r=subprocess.run([sys.executable,"-m","yt_dlp","--extractor-args","youtube:player_client=android,web_safari,tv",
        "-f","bv*[height<=720]+ba/b[height<=720]/b",
        "--merge-output-format","mp4","-o",str(out),url],capture_output=True,text=True,timeout=600)
    if out.exists() and out.stat().st_size>100000: return out
    print(f"footage fetch FAIL {url}: {(r.stderr or r.stdout)[-400:]}"); return None

def footage_segment(src,start,d,mp3,raw,W,H,caption,credit):
    """Cue-clipped muted fair-use clip + our narration. Captions chunked
    ~6 words, each enabled only in its speech window (never ahead;
    was full narration static from t=0)."""
    words=caption.split(); chunks=[" ".join(words[i:i+6]) for i in range(0,len(words),6)] or [""]
    esc=lambda c:c.replace("'","").replace(":","\\:").replace(",","\\,")
    caps=",".join(f"drawtext=fontfile={FONT_B}:text='{esc(c)}':fontsize=40:fontcolor=white:"
                  f"x=(w-text_w)/2:y={H-128}:enable='between(t,{d*i/len(chunks):.3f},{d*(i+1)/len(chunks):.3f})'"
                  for i,c in enumerate(chunks))
    vf=(f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=24,"
        f"drawbox=x=90:y={H-150}:w={W-180}:h=110:color=black@0.72:t=fill,{caps},"
        f"drawtext=fontfile={FONT_R}:text='{esc(credit)}':fontsize=26:fontcolor=white@0.85:x=24:y=20")
    r=subprocess.run(["ffmpeg","-y","-ss",str(start),"-t",f"{d:.3f}","-i",str(src),"-i",str(mp3),
        "-filter:v",vf,"-filter:a",f"apad=whole_dur={d:.3f}","-map","0:v","-map","1:a",
        "-c:v","libx264","-pix_fmt","yuv420p","-crf","19","-preset","veryfast","-c:a","aac",
        "-t",f"{d:.3f}",str(raw)],capture_output=True,text=True)
    return r.returncode==0 and Path(raw).exists()

def make_thumbnail(lines,W,H):
    img=Image.new("RGB",(W,H),(18,16,28)); d=ImageDraw.Draw(img,"RGBA")
    for y in range(H): d.line([(0,y),(W,y)],fill=(18+int(30*y/H),16,28+int(40*(1-y/H))))
    d.ellipse([W-620,-260,W+220,580],fill=(255,190,40,42)); d.ellipse([-300,H-420,420,H+240],fill=(200,40,40,38))
    y=max(60,(720-sum(190 if i==0 else 150 for i in range(len(lines))))//2)
    for i,ln in enumerate(lines):
        col=(255,200,40) if i==0 else (255,255,255) if i==1 else (255,70,60)
        sz=210 if i==0 else 150 if i==1 else 96
        while d.textlength(ln,font=font(sz))>W-160 and sz>40: sz-=8
        d.text((84,y),ln,font=font(sz),fill=(0,0,0),stroke_width=10,stroke_fill=(0,0,0))
        d.text((80,y-4),ln,font=font(sz),fill=col,stroke_width=3,stroke_fill=(0,0,0))
        y+=sz+46
    d.rectangle([0,H-26,W,H],fill=(255,200,40))
    return img


def build(project):
    W,H={"9:16":(1080,1920),"1:1":(1080,1080),"4:5":(1080,1350)}.get(project.get("aspect"),(1920,1080))
    if project.get("resolution")=="4k": W,H=W*2,H*2
    overlay={k:project.get(k) for k in ("logo","avatar","brand","media","pen_mode","custom_style") if project.get(k)}
    fps=24; style=project.get("style","whiteboard"); kind=project.get("kind","explainer")
    voice=resolve_voice(project); voice_render=voice
    rate_pct=project.get("tts_rate_pct",-5); pitch_hz=project.get("tts_pitch_hz",0)
    ev=project.get("voice_audition")
    reasons=voice_gate_reasons(ev,channel=project.get("channel",""),require_final=False)
    if ev and (ev.get("tts") or {})!={"rate_pct":rate_pct,"pitch_hz":pitch_hz}:
        reasons.append("tts settings changed since audition; re-audition")
    if reasons: raise VoiceGateError("SEND_BACK voice gate: "+"; ".join(reasons))
    text=project["script"]
    scenes=split_script(text,kind)
    for s in project.get("scene_edits",[]):  # editing controls: override title/diagram/narration
        if s["idx"]<len(scenes): scenes[s["idx"]].update({k:v for k,v in s.items() if k!="idx"})
    outdir=ROOT/"projects"/project["slug"]; (outdir/"scenes").mkdir(parents=True,exist_ok=True)
    if project.get("storyboard_only"):
        sb={"title":project["title"],"style":style,"kind":kind,"voice":voice,"scenes":scenes,"review":"edit scenes then render"}
        (outdir/"storyboard.json").write_text(json.dumps(sb,indent=1)); print(json.dumps({"storyboard":str(outdir/"storyboard.json"),"scenes":len(scenes)})); return {**sb,"duration":0,"final":None}
    foot={f["scene"]:f for f in project.get("footage",[])}; foot_src={}
    seg_files=[]; manifest={"title":project["title"],"style":style,"kind":kind,"voice":voice,"language":project.get("language","en"),
        "languages_variants":project.get("languages",[]),"voice_instructions":project.get("voice_instructions",""),
        "video_instructions":project.get("video_instructions",""),"aspect":project.get("aspect","16:9"),
        "resolution":project.get("resolution","1080p"),"watermark":False,"unlimited":True,"credits":"unlimited",
        "google_video_option":"Flow Veo 3.1 Lite / Gemini Omni Flash (free 50 credits/day) — scene prompts in flow_prompts.txt",
        "scenes":[]}
    flow=[]
    for sc in scenes:
        mp3=outdir/"scenes"/f"s{sc['idx']:02d}.mp3"
        if project.get("own_narration") and Path(project["own_narration"]).exists():
            total_w=sum(len(x["narration"].split()) for x in scenes); before=sum(len(x["narration"].split()) for x in scenes[:sc["idx"]])
            src_d=dur(project["own_narration"]); start=src_d*before/max(total_w,1); seg=src_d*len(sc["narration"].split())/max(total_w,1)
            subprocess.run(["ffmpeg","-y","-ss",f"{start:.3f}","-t",f"{seg:.3f}","-i",project["own_narration"],"-codec:a","libmp3lame",str(mp3)],check=True,capture_output=True)
            engine,words="own-narration",None
        else:
            engine,words=asyncio.run(tts_scene(sc["narration"],voice_render,mp3,rate_pct,pitch_hz))
        if engine!="own-narration" and engine!=ev.get("engine"):
            raise VoiceGateError(f"SEND_BACK engine {engine!r} != auditioned {ev.get('engine')!r}")
        speech=dur(mp3); d=max(speech+0.45, sc.get("timing_ms",0)/1000.0)  # breathing gap / ms timing
        wpm=len(sc["narration"].split())/max(speech,0.1)*60
        lo,hi=(100,165) if "scripture" in str(project.get("channel","")) else (100,175)
        if not lo<=wpm<=hi:
            raise VoiceGateError(f"SEND_BACK scene {sc['idx']+1} pacing {wpm:.0f} wpm outside [{lo},{hi}]")
        sc["wpm"]=round(wpm,1)
        nwords=len(sc["narration"].split())
        frames=int(d*fps)
        # word timing: real boundaries if available else even spread
        def shown(t): return caption_words_shown(t,nwords,max(d-0.45,0.1),words)
        raw=outdir/"scenes"/f"s{sc['idx']:02d}.mp4"
        if sc["idx"] in foot:
            f=foot[sc["idx"]]
            if f["url"] not in foot_src: foot_src[f["url"]]=fetch_footage(f["url"],outdir)
            src=foot_src[f["url"]]
            if src and footage_segment(src,f.get("start",0),d,mp3,raw,W,H,sc["narration"],f.get("credit","Fair-use footage, credited")):
                seg_files.append(raw); manifest["scenes"].append({**sc,"duration":round(d,2),"tts_engine":engine,"footage":f})
                flow.append(f"Scene {sc['idx']+1}: fair-use clip {f['url']} @{f.get('start',0)}s, our narration. {sc['narration']}")
                print(f"scene {sc['idx']+1}/{len(scenes)} {d:.1f}s FOOTAGE {engine}"); continue
            print(f"scene {sc['idx']+1} footage fallback to whiteboard",file=sys.stderr)
        silent=str(raw)+".silent.mp4"
        ff=subprocess.Popen(["ffmpeg","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
            "-r",str(fps),"-i","-","-an",
            "-c:v","libx264","-pix_fmt","yuv420p","-crf","19","-preset","veryfast",
            "-t",f"{d:.3f}",silent],stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,stderr=open(str(raw)+".log","wb"))
        for fr in range(frames):
            t=fr/fps
            img=render_scene(sc,style,W,H,min(1,t/1.4),shown(t),nwords,project["title"],overlay)
            try: ff.stdin.write(img.tobytes())
            except BrokenPipeError: break
        ff.stdin.close(); ff.wait()
        subprocess.run(["ffmpeg","-y","-i",silent,"-i",str(mp3),"-filter:a",f"apad=whole_dur={d:.3f}",
            "-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-t",f"{d:.3f}",str(raw)],
            check=True,capture_output=True)
        seg_files.append(raw)
        manifest["scenes"].append({**sc,"duration":round(d,2),"tts_engine":engine})
        flow.append(f"Scene {sc['idx']+1}: {sc['title']} — whiteboard explainer, hand draws {pick_icon(sc)} diagram, "
                    f"clean joins, no text overlay. Narration: {sc['narration']}")
        print(f"scene {sc['idx']+1}/{len(scenes)} {d:.1f}s {engine}")
    lst=outdir/"concat.txt"; lst.write_text("".join(f"file '{p.resolve()}'\n" for p in seg_files))
    final=outdir/"final.mp4"
    raw_final=outdir/"final-raw.mp4"
    subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(lst),
        "-af","loudnorm=I=-14:TP=-2:LRA=11,alimiter=limit=0.7,alimiter=limit=0.89","-c:v","copy","-c:a","aac",str(raw_final)],
        check=True,capture_output=True)
    if project.get("music") and Path(project["music"]).exists():
        vol=float(project.get("music_volume",0.12))
        r=subprocess.run(["ffmpeg","-y","-i",str(raw_final),"-stream_loop","-1","-i",project["music"],
          "-filter_complex",f"[1:a]volume={vol}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=2[a]",
          "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-shortest",str(final)],capture_output=True)
        if r.returncode!=0: raw_final.replace(final)
    else:
        raw_final.replace(final)
    # chapters + captions srt + flow prompts + storyboard
    t=0; chapters=[]; srt=[]
    for i,sc in enumerate(manifest["scenes"]):
        chapters.append(f"{int(t//60):02d}:{int(t%60):02d} {sc['title']}")
        ws=sc["narration"].split(); ch=[" ".join(ws[j:j+6]) for j in range(0,len(ws),6)] or [""]
        for ci,c in enumerate(ch):
            cs=t+sc["duration"]*ci/len(ch); ce=t+sc["duration"]*(ci+1)/len(ch)
            fmt=lambda x:f"{int(x//3600):02d}:{int(x//60)%60:02d}:{x%60:06.3f}".replace(".",",")
            srt.append(f"{len(srt)+1}\n{fmt(cs)} --> {fmt(ce)}\n{c}\n")
        t+=sc["duration"]
    (outdir/"chapters.txt").write_text("\n".join(chapters))
    (outdir/"captions.srt").write_text("\n".join(srt))
    (outdir/"flow_prompts.txt").write_text("\n".join(flow))
    manifest["duration"]=round(t,2); manifest["final"]=str(final)
    manifest["channel"]=project.get("channel","default")
    manifest["final_sha256"]=hashlib.sha256(final.read_bytes()).hexdigest()
    manifest["voice_audition"]=ev; manifest["tts"]={"rate_pct":rate_pct,"pitch_hz":pitch_hz}
    manifest["max_breath_words"]=max_breath_words(text)
    manifest["publishable"]=False
    manifest["voice_gate"]={"status":"SEND_BACK awaiting humanizer final listen >90 bound to final_sha256",
                            "final_sha256":manifest["final_sha256"]}
    (outdir/"storyboard.json").write_text(json.dumps(manifest,indent=1))
    # thumbnail: title scene frame
    thumb=make_thumbnail(project["thumb_lines"],min(W,1920),min(H,1080)) if project.get("thumb_lines") else render_scene(scenes[0],style,W,H,1.0,0,1,project["title"],overlay)
    thumb.save(outdir/"thumbnail.jpg",quality=92)
    print(json.dumps({"final":str(final),"duration":manifest["duration"],"scenes":len(scenes)}))
    return manifest

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--title"); ap.add_argument("--project"); ap.add_argument("--script")
    ap.add_argument("--prompt"); ap.add_argument("--doc")
    ap.add_argument("--style",default="whiteboard",choices=list(STYLES))
    ap.add_argument("--kind",default="explainer",choices=list(TEMPLATES))
    ap.add_argument("--voice"); ap.add_argument("--channel",default="default")
    ap.add_argument("--aspect",default="16:9",choices=["16:9","9:16","1:1","4:5"]); ap.add_argument("--slug")
    ap.add_argument("--language",default="en"); ap.add_argument("--languages",default="")
    ap.add_argument("--voice-instructions",default=""); ap.add_argument("--video-instructions",default="")
    ap.add_argument("--logo"); ap.add_argument("--avatar"); ap.add_argument("--brand"); ap.add_argument("--media",default="")
    ap.add_argument("--music"); ap.add_argument("--own-narration"); ap.add_argument("--pen-mode",default="pen",choices=list(PEN_MODES))
    ap.add_argument("--resolution",default="1080p",choices=["1080p","4k"]); ap.add_argument("--storyboard-only",action="store_true")
    ap.add_argument("--audition",action="store_true",help="render voice audition sample + evidence template")
    ap.add_argument("--verify-final",nargs=2,metavar=("STORYBOARD","EVIDENCE"))
    a=ap.parse_args()
    if a.verify_final:
        man=json.loads(Path(a.verify_final[0]).read_text())
        ev=json.loads(Path(a.verify_final[1]).read_text())
        rs=voice_gate_reasons(ev,man.get("final_sha256"),man.get("channel",""))
        print(json.dumps({"verdict":"SEND_BACK" if rs else "PASS","reasons":rs,"final_sha256":man.get("final_sha256")}))
        raise SystemExit(1 if rs else 0)
    if a.project:
        proj=json.loads(Path(a.project).read_text())
        if a.audition:
            voice=resolve_voice(proj); sample=" ".join(proj["script"].split()[:75])
            out=ROOT/"projects"/proj["slug"]; out.mkdir(parents=True,exist_ok=True)
            mp3=out/"voice-audition.mp3"
            engine,_=asyncio.run(tts_scene(sample,voice,mp3,proj.get("tts_rate_pct",-5),proj.get("tts_pitch_hz",0)))
            secs=dur(mp3)
            print(json.dumps({"voice_audition":{"voice":voice,"engine":engine,"sample_file":str(mp3),
              "sample_sha256":hashlib.sha256(mp3.read_bytes()).hexdigest(),"sample_seconds":round(secs,2),
              "tts":{"rate_pct":proj.get("tts_rate_pct",-5),"pitch_hz":proj.get("tts_pitch_hz",0)},
              "humanizer":{"seat":"humanizer_vocals_timing","modeled_on":"Kristin Linklater",
                           "listened_full_sample":False,"score":None,"pacing_score":None,"breathing_score":None},
              "wpm":round(len(sample.split())/secs*60,1),"max_breath_words":max_breath_words(proj["script"]),
              "scene_gap_s":0.45,"caption_max_lead_s":0.0}},indent=1))
            raise SystemExit
        build(proj); raise SystemExit
    script=a.script
    if not script and a.doc:
        try:
            from ultra import extract_document; script=extract_document(a.doc)
        except Exception: script=Path(a.doc).read_text(errors="ignore")
    if not script and a.prompt:  # prompt -> script scaffold (LLM seat can replace via --script)
        script=(f"{a.prompt}. Here is the simple idea most people miss. "
                f"First, look at what actually happens step by step. "
                f"Next, notice the pattern that keeps repeating. "
                f"Then compare the old way with the better way. "
                f"That is why {a.prompt.lower()} matters more than it looks.")
    slug=a.slug or re.sub(r"[^a-z0-9]+","-",a.title.lower()).strip("-")
    build(dict(title=a.title,script=script,style=a.style,kind=a.kind,voice=a.voice,
               channel=a.channel,aspect=a.aspect,slug=slug,language=a.language,
               languages=[x for x in a.languages.split(",") if x][:10],
               voice_instructions=a.voice_instructions,video_instructions=a.video_instructions,
               logo=a.logo,avatar=a.avatar,brand=a.brand,media=[x for x in a.media.split(",") if x],
               music=a.music,own_narration=a.own_narration,pen_mode=a.pen_mode,
               resolution=a.resolution,storyboard_only=a.storyboard_only))
