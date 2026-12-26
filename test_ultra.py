import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
import zlib

import ultra
from ultra import (
    CANVAS_STYLES, FEATURES, LANGUAGES, PEN_MODES, SKETCH_STYLES, Team,
    add_scene, apply_natural_language_edit, clear_voice_profiles,
    custom_style, delete_scene, duplicate_scene, extract_document,
    language_variants, list_voice_profiles, merge_scenes, move_scene,
    parse_video_instructions, parse_voice_instructions, podcast_rss,
    register_voice_profile, set_boundary, split_scene,
)


def scenes():
    return [
        {"id": "s1", "title": "Intro", "diagram": "flowchart",
         "timing_ms": 4000, "text": "hello brave new world"},
        {"id": "s2", "title": "Middle", "diagram": "bar_chart",
         "timing_ms": 6000, "text": "the middle part"},
        {"id": "s3", "title": "End", "diagram": "timeline",
         "timing_ms": 3000, "text": "wrap up"},
    ]


class CatalogTests(unittest.TestCase):
    def test_languages_45_plus(self):
        self.assertGreaterEqual(len(LANGUAGES), 45)
        self.assertEqual(LANGUAGES["en"], "English")
        self.assertEqual(LANGUAGES["ja"], "Japanese")
        self.assertTrue(all(len(c) == 2 and n for c, n in LANGUAGES.items()))

    def test_style_dicts_have_base_params(self):
        for catalog in (SKETCH_STYLES, CANVAS_STYLES, PEN_MODES):
            self.assertGreaterEqual(len(catalog), 4)
            for params in catalog.values():
                for key in ("bg", "ink", "accent", "stroke_width"):
                    self.assertIn(key, params)

    def test_features_all_unlocked(self):
        self.assertTrue(FEATURES)
        self.assertTrue(all(f["unlocked"] is True for f in FEATURES))
        names = {f["name"] for f in FEATURES}
        self.assertIn("podcast_rss", names)
        self.assertIn("team_workspace_unlimited", names)


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def _write(self, name, data, mode="w"):
        path = os.path.join(self.dir.name, name)
        with open(path, mode) as f:
            f.write(data)
        return path

    def test_txt_and_md(self):
        self.assertEqual(extract_document(self._write("a.txt", "hello")),
                         "hello")
        self.assertIn("# Title",
                      extract_document(self._write("a.md", "# Title\nbody")))

    def test_csv_and_json(self):
        csv_path = self._write("a.csv", "name,score\nAda,9\n")
        self.assertEqual(extract_document(csv_path), "name | score\nAda | 9")
        json_path = self._write("a.json", json.dumps({"b": 1, "a": "x"}))
        self.assertEqual(json.loads(extract_document(json_path)),
                         {"a": "x", "b": 1})

    def test_docx(self):
        path = os.path.join(self.dir.name, "a.docx")
        xml = (
            '<?xml version="1.0"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main"><w:body>'
            "<w:p><w:r><w:t>Hello docx</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>Second line</w:t></w:r></w:p>"
            "</w:body></w:document>")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("word/document.xml", xml)
        self.assertEqual(extract_document(path), "Hello docx\nSecond line")

    def test_pdf_text_streams_plain_and_flate(self):
        plain = b"BT (Hello PDF) Tj [(wor) 20 (ld)] TJ ET"
        flate = zlib.compress(b"BT (Second page) Tj ET")
        pdf = (b"%%PDF-1.4\n1 0 obj<</Length %d>>stream\n%s\nendstream endobj\n"
               b"2 0 obj<</Filter/FlateDecode>>stream\n%s\nendstream endobj\n"
               b"%%EOF" % (len(plain), plain, flate))
        text = extract_document(self._write("a.pdf", pdf, "wb"))
        self.assertIn("Hello PDF", text)
        self.assertIn("world", text)
        self.assertIn("Second page", text)

    def test_unsupported_raises(self):
        with self.assertRaises(ValueError):
            extract_document(self._write("a.xyz", "nope"))


class InstructionTests(unittest.TestCase):
    def test_voice_defaults_and_keywords(self):
        self.assertEqual(parse_voice_instructions(""),
                         {"rate": 1.0, "pitch": 0.0, "tone": "neutral"})
        fast = parse_voice_instructions("speak fast, warm tone, higher pitch")
        self.assertEqual((fast["rate"], fast["pitch"], fast["tone"]),
                         (1.25, 2.0, "warm"))
        slow = parse_voice_instructions("very slow and calm, lower pitch")
        self.assertEqual((slow["rate"], slow["pitch"], slow["tone"]),
                         (0.6, -2.0, "calm"))

    def test_voice_explicit_numbers_clamped(self):
        got = parse_voice_instructions("rate 1.4 pitch -3 energetic")
        self.assertEqual(got, {"rate": 1.4, "pitch": -3.0,
                               "tone": "energetic"})
        self.assertEqual(parse_voice_instructions("rate 99")["rate"], 3.0)

    def test_video_instructions(self):
        got = parse_video_instructions(
            "focus on pricing and growth; skip the intro; "
            "sections: overview, demo, recap")
        self.assertEqual(got["focus"], ["pricing", "growth"])
        self.assertEqual(got["skip"], ["the intro"])
        self.assertEqual(got["sections"], ["overview", "demo", "recap"])
        self.assertEqual(parse_video_instructions(""),
                         {"focus": [], "skip": [], "sections": []})


class NaturalLanguageEditTests(unittest.TestCase):
    def test_rename_by_index_and_title(self):
        out = apply_natural_language_edit(scenes(), "rename scene 2 to Core")
        self.assertEqual(out[1]["title"], "Core")
        out = apply_natural_language_edit(
            scenes(), 'rename scene "Intro" to Opening')
        self.assertEqual(out[0]["title"], "Opening")

    def test_change_diagram(self):
        out = apply_natural_language_edit(
            scenes(), "change diagram of scene 1 to pie chart")
        self.assertEqual(out[0]["diagram"], "pie_chart")
        out = apply_natural_language_edit(
            scenes(), "set scene 3 diagram to flowchart")
        self.assertEqual(out[2]["diagram"], "flowchart")

    def test_delete_duplicate_move(self):
        self.assertEqual(
            [s["title"] for s in apply_natural_language_edit(
                scenes(), "delete scene 2")], ["Intro", "End"])
        dup = apply_natural_language_edit(scenes(), "duplicate scene 1")
        self.assertEqual(len(dup), 4)
        self.assertEqual(dup[1]["title"], "Intro (copy)")
        self.assertNotEqual(dup[0]["id"], dup[1]["id"])
        moved = apply_natural_language_edit(
            scenes(), "move scene 1 to position 3")
        self.assertEqual([s["title"] for s in moved],
                         ["Middle", "End", "Intro"])

    def test_set_timing_ms_and_seconds(self):
        out = apply_natural_language_edit(
            scenes(), "set timing of scene 1 to 5000 ms")
        self.assertEqual(out[0]["timing_ms"], 5000)
        out = apply_natural_language_edit(
            scenes(), "set scene 2 timing_ms to 2.5s")
        self.assertEqual(out[1]["timing_ms"], 2500)

    def test_add_scene_and_input_not_mutated(self):
        src = scenes()
        out = apply_natural_language_edit(src, "add scene titled Bonus")
        self.assertEqual(out[-1]["title"], "Bonus")
        self.assertEqual(len(src), 3)

    def test_unknown_and_out_of_range_raise(self):
        with self.assertRaises(ValueError):
            apply_natural_language_edit(scenes(), "make it pop")
        with self.assertRaises(ValueError):
            apply_natural_language_edit(scenes(), "delete scene 9")


class StoryboardTests(unittest.TestCase):
    def test_add_delete_move_duplicate(self):
        out = add_scene(scenes(), {"title": "New"}, index=1)
        self.assertEqual([s["title"] for s in out],
                         ["Intro", "New", "Middle", "End"])
        self.assertEqual(len(delete_scene(out, 2)), 3)
        self.assertEqual(move_scene(scenes(), 3, 1)[0]["title"], "End")
        dup = duplicate_scene(scenes(), "Middle")
        self.assertEqual(dup[2]["title"], "Middle (copy)")

    def test_split_and_merge(self):
        out = split_scene(scenes(), 1)
        self.assertEqual(len(out), 4)
        self.assertEqual(out[0]["timing_ms"] + out[1]["timing_ms"], 4000)
        self.assertEqual((out[0]["text"] + " " + out[1]["text"]).strip(),
                         "hello brave new world")
        merged = merge_scenes(out, 1, 2)
        self.assertEqual(len(merged), 3)
        self.assertEqual(merged[0]["timing_ms"], 4000)
        self.assertEqual(merged[0]["text"], "hello brave new world")

    def test_set_boundary(self):
        out = set_boundary(scenes(), 2, 4000, 10000)
        self.assertEqual((out[1]["start_ms"], out[1]["end_ms"],
                          out[1]["timing_ms"]), (4000, 10000, 6000))
        with self.assertRaises(ValueError):
            set_boundary(scenes(), 1, 5000, 5000)

    def test_storyboard_aliases_exist(self):
        for name in ("storyboard_add", "storyboard_delete", "storyboard_move",
                     "storyboard_duplicate", "storyboard_split",
                     "storyboard_merge", "storyboard_set_boundary"):
            self.assertTrue(callable(getattr(ultra, name)), name)


class VariantVoiceRssTests(unittest.TestCase):
    def tearDown(self):
        clear_voice_profiles()

    def test_language_variants_manifests(self):
        project = {"title": "Demo", "scenes": scenes()}
        out = language_variants(project, ["en", "es", "ja"])
        self.assertEqual([m["language"] for m in out], ["en", "es", "ja"])
        self.assertEqual(out[1]["language_name"], "Spanish")
        self.assertEqual(out[0]["scene_count"], 3)
        self.assertEqual(out[0]["project"]["language"], "en")
        self.assertNotIn("language", project)

    def test_language_variants_limits(self):
        with self.assertRaises(ValueError):
            language_variants({}, list(LANGUAGES)[:11])
        with self.assertRaises(ValueError):
            language_variants({}, ["xx"])
        with self.assertRaises(ValueError):
            language_variants({}, [])
        self.assertEqual(len(language_variants({}, list(LANGUAGES)[:10])), 10)

    def test_voice_profile_consent_gated(self):
        with tempfile.NamedTemporaryFile(suffix=".wav") as sample:
            with self.assertRaises(PermissionError):
                register_voice_profile("Mine", sample.name)  # no consent
            with self.assertRaises(PermissionError):
                register_voice_profile("Mine", sample.name, consent="yes")
            with self.assertRaises(ValueError):
                register_voice_profile("Mine", "/no/such.wav", consent=True)
            with self.assertRaises(PermissionError):
                register_voice_profile("Star impersonation", sample.name,
                                       consent=True)
            with self.assertRaises(PermissionError):
                register_voice_profile("Mine", sample.name, consent=True,
                                       impersonation=True)
            profile = register_voice_profile("Mine", sample.name,
                                             consent=True, owner="me")
            self.assertTrue(profile["consent"])
            self.assertEqual([p["name"] for p in list_voice_profiles()],
                             ["Mine"])

    def test_podcast_rss_xml(self):
        rss = podcast_rss(
            [{"title": "Ep <1>", "description": "First & best",
              "audio_url": "https://example.com/ep1.mp3", "audio_bytes": 123,
              "pub_date": "Fri, 25 Dec 2026 00:00:00 GMT",
              "duration": "10:00", "guid": "ep-1"}],
            {"title": "Forge Cast", "link": "https://example.com",
             "description": "A show", "language": "en"})
        root = ET.fromstring(rss)
        channel = root.find("channel")
        self.assertEqual(channel.findtext("title"), "Forge Cast")
        item = channel.find("item")
        self.assertEqual(item.findtext("title"), "Ep <1>")
        self.assertEqual(item.findtext("guid"), "ep-1")
        enclosure = item.find("enclosure")
        self.assertEqual(enclosure.get("url"), "https://example.com/ep1.mp3")
        self.assertEqual(enclosure.get("length"), "123")
        self.assertEqual(enclosure.get("type"), "audio/mpeg")


class TeamAndStyleTests(unittest.TestCase):
    def test_team_unlimited_shared_pool(self):
        team = Team("Forge", owner="ada")
        for i in range(50):  # no member/project caps
            team.add_member("member-%d" % i, "editor")
            team.add_project({"title": "Project %d" % i})
        self.assertEqual(len(team.members), 51)
        self.assertEqual(len(team.projects), 50)
        pool = team.shared_pool
        self.assertTrue(pool["unlimited"])
        self.assertIsNone(pool["member_limit"])
        self.assertIsNone(pool["project_limit"])
        self.assertEqual(team.role_of("ada"), "owner")
        self.assertTrue(team.can_edit("member-1"))
        team.add_member("guest", "viewer")
        self.assertFalse(team.can_edit("guest"))
        team.set_role("guest", "admin")
        self.assertTrue(team.can_edit("guest"))
        team.remove_member("guest")
        team.remove_project("Project 0")
        self.assertNotIn("guest", team.members)
        self.assertNotIn("Project 0", team.projects)

    def test_team_validation(self):
        with self.assertRaises(ValueError):
            Team("  ")
        with self.assertRaises(ValueError):
            Team("X").add_member("ada", "superuser")
        with self.assertRaises(ValueError):
            Team("X").set_role("ghost", "editor")

    def test_custom_style_valid(self):
        style = custom_style("My Style", "#FFFFFF", "#111111", "#FF0000")
        self.assertEqual(style["name"], "My Style")
        self.assertEqual(style["bg"], "#ffffff")
        self.assertTrue(style["custom"])
        for key in ("ink", "accent", "stroke_width", "roughness"):
            self.assertIn(key, style)

    def test_custom_style_validation(self):
        for args in [("", "#ffffff", "#111111", "#ff0000"),
                     ("Ok", "white", "#111111", "#ff0000"),
                     ("Ok", "#fff", "#111111", "#ff0000"),
                     ("Ok", "#ffffff", "#ffffff", "#ff0000"),
                     ("Bad!Name", "#ffffff", "#111111", "#ff0000")]:
            with self.assertRaises(ValueError, msg=str(args)):
                custom_style(*args)


if __name__ == "__main__":
    unittest.main()
