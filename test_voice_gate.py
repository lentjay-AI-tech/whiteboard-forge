import forge
GOOD={"voice":"Algenib","engine":"gemini-3.8-flash-tts:Algenib","sample_sha256":"b"*64,"sample_seconds":30,"tts":{"rate_pct":-5,"pitch_hz":0},"humanizer":{"seat":"humanizer_vocals_timing","modeled_on":"Kristin Linklater","listened_full_sample":True,"score":94,"pacing_score":93,"breathing_score":93},"wpm":140,"max_breath_words":18,"scene_gap_s":0.45,"caption_max_lead_s":0.0,"final_listen":{"seat":"humanizer_vocals_timing","modeled_on":"Kristin Linklater","listened_full":True,"score":94,"pacing_score":93,"breathing_score":93,"final_sha256":"a"*64}}
def test_scripture_preset_algenib(): assert forge.CHANNEL_VOICES["written-in-scripture"]=="Algenib"
def test_all_presets_algenib(): assert set(forge.CHANNEL_VOICES.values())=={"Algenib"}
def test_gacrux_banned():
    try: forge.resolve_voice({"voice":"Gacrux"}); assert False
    except forge.VoiceGateError: pass
def test_good_evidence_passes(): assert forge.voice_gate_reasons(GOOD,"a"*64,"written-in-scripture")==[]
def test_translate_fallback_send_back(): assert forge.voice_gate_reasons(dict(GOOD,engine="google-translate-tts (mapped Gacrux)"),"a"*64)
def test_hash_mismatch_send_back(): assert forge.voice_gate_reasons(GOOD,"c"*64)
def test_missing_evidence_send_back(): assert forge.voice_gate_reasons(None)
def test_score_90_send_back():
    import copy; e=copy.deepcopy(GOOD); e["humanizer"]["score"]=90; assert forge.voice_gate_reasons(e,"a"*64)
def test_captions_never_ahead(): assert forge.caption_words_shown(0,10,5)==0 and forge.caption_words_shown(2.5,10,5)<=5
