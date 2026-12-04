"""
tests/test_script_generator.py
Unit tests for Phase 2D — Script Generator.
Tests safety gates, script content structure, deterministic generation, file operations, and CLI behaviors.
Runs completely offline without external network or API dependencies.
"""

import sys
import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.getcwd())

from src.script.schemas import validate_brief_input, validate_script_output
from src.script.generator import generate_script, process_brief_file
from src.content.brief_generator import generate_content_brief
import run_script_generator


# ── Helper: generate mock content brief inputs ────────────────────────────────
def _make_brief(
    deity: str = "shiva",
    approved: bool = True,
    confidence: str = "high",
    data_source: str = "youtube_api",
    **kwargs
) -> dict:
    """Helper to build a valid content brief with approval metadata."""
    decision = {
        "approved_for_generation": True,  # always pass brief safety gate
        "selected_topic": "Why Lord Shiva Wears a Snake Around His Neck" if deity == "shiva" else "Why Lord Ganesha Has One Broken Tusk",
        "score": 66,
        "confidence": "high",              # always pass brief safety gate
        "data_source": "youtube_api",       # always pass brief safety gate
        "category": "Stories of deities",
        "deity": deity,
        "suggested_angle": "The snake Vasuki around Shiva's neck represents the mastery of ego.",
        "content_gap": "Possible gap."
    }
    # Run the real content brief generator to get a structurally sound brief
    brief = generate_content_brief(decision)

    # Manually corrupt the approval metadata for testing script safety gates
    if not approved:
        brief["approval_metadata"]["approved_for_generation"] = False
    if confidence != "high":
        brief["approval_metadata"]["confidence"] = confidence
    if data_source != "youtube_api":
        brief["approval_metadata"]["data_source"] = data_source

    if "approval_metadata" in kwargs:
        brief["approval_metadata"] = kwargs["approval_metadata"]
    return brief


# ─────────────────────────────────────────────────────────────────────────────
class TestScriptSafetyGates(unittest.TestCase):
    """Test safety gate rejections on incoming content briefs."""

    def test_1_valid_brief_accepted(self):
        b = _make_brief()
        ok, err = validate_brief_input(b)
        self.assertTrue(ok, f"Should accept valid brief: {err}")

        script = generate_script(b)
        self.assertIsNotNone(script)

    def test_2_missing_approval_metadata_rejected(self):
        b = _make_brief()
        del b["approval_metadata"]
        ok, err = validate_brief_input(b)
        self.assertFalse(ok)
        self.assertIn("approval_metadata", err)

        with self.assertRaises(ValueError):
            generate_script(b)

    def test_3_unapproved_topic_brief_rejected(self):
        b = _make_brief(approved=False)
        ok, err = validate_brief_input(b)
        self.assertFalse(ok)
        self.assertIn("approved_for_generation", err)

        with self.assertRaises(ValueError):
            generate_script(b)

    def test_4_mock_topic_brief_rejected(self):
        b = _make_brief(data_source="mock")
        ok, err = validate_brief_input(b)
        self.assertFalse(ok)
        self.assertIn("data_source", err)

        with self.assertRaises(ValueError):
            generate_script(b)

    def test_5_offline_topic_brief_rejected(self):
        b = _make_brief(data_source="offline")
        ok, err = validate_brief_input(b)
        self.assertFalse(ok)
        self.assertIn("data_source", err)

        with self.assertRaises(ValueError):
            generate_script(b)

    def test_6_low_confidence_topic_brief_rejected(self):
        b = _make_brief(confidence="low")
        ok, err = validate_brief_input(b)
        self.assertFalse(ok)
        self.assertIn("confidence", err)

        with self.assertRaises(ValueError):
            generate_script(b)

    def test_7_missing_selected_topic_brief_rejected(self):
        b = _make_brief()
        b["approval_metadata"]["selected_topic"] = ""
        ok, err = validate_brief_input(b)
        self.assertFalse(ok)
        self.assertIn("selected_topic", err)

        with self.assertRaises(ValueError):
            generate_script(b)

    def test_8_empty_brief_dictionary_rejected(self):
        b = {}
        ok, err = validate_brief_input(b)
        self.assertFalse(ok)
        self.assertIn("Missing required brief field", err)

        with self.assertRaises(ValueError):
            generate_script(b)

    def test_8b_malformed_input_rejected(self):
        ok, err = validate_brief_input("not-a-dictionary")
        self.assertFalse(ok)
        self.assertIn("is not a dictionary", err)

        with self.assertRaises(ValueError):
            generate_script("not-a-dictionary")

    def test_8c_metadata_preservation(self):
        b = _make_brief(deity="shiva")
        s = generate_script(b)
        self.assertIn("approval_metadata", s)
        self.assertEqual(s["approval_metadata"]["selected_topic"], b["approval_metadata"]["selected_topic"])
        self.assertEqual(s["approval_metadata"]["score"], b["approval_metadata"]["score"])

    def test_8d_hook_story_cta_structures(self):
        b = _make_brief(deity="shiva")
        s = generate_script(b)

        # Hook verification
        self.assertTrue(len(s["retention_hooks"]) >= 3)
        for hook in s["retention_hooks"]:
            self.assertIn("At ", hook)

        # Story structure: intro, story, explanation, conclusion
        self.assertIn("Welcome to Divine Dharshanam Daily", s["narration"])
        self.assertIn("Samudra Manthan", s["narration"])
        self.assertIn("Halahala", s["narration"])
        self.assertIn("Vasuki", s["narration"])
        self.assertTrue(
            "As we close our dharshanam today" in s["narration"] or
            "As we conclude our dharshanam today" in s["narration"]
        )

        # CTA verification
        self.assertTrue(
            "Om Namah Shivaya" in s["narration"] or
            "May peace and blessings be with you always" in s["narration"]
        )
        self.assertTrue(any(short["hook"] is not None for short in s["shorts_scripts"]))


# ─────────────────────────────────────────────────────────────────────────────
class TestScriptContentStructure(unittest.TestCase):
    """Test script schema conformity, duration rules, and storytelling elements."""

    def test_9_deterministic_generation(self):
        b1 = _make_brief(deity="shiva")
        b2 = _make_brief(deity="shiva")

        s1 = generate_script(b1)
        s2 = generate_script(b2)

        self.assertEqual(s1, s2)

    def test_10_script_schema_validation(self):
        b = _make_brief(deity="shiva")
        s = generate_script(b)

        ok, err = validate_script_output(s)
        self.assertTrue(ok, f"Generated script fails schema: {err}")

    def test_11_long_video_duration_is_valid(self):
        b = _make_brief(deity="shiva")
        s = generate_script(b)

        # 5-8 minutes is between 300 and 480 seconds inclusive
        self.assertTrue(300 <= s["duration_seconds"] <= 480,
                        f"Duration {s['duration_seconds']} must be 5-8 minutes (300-480s)")

    def test_12_narration_is_substantial(self):
        b = _make_brief(deity="shiva")
        s = generate_script(b)

        # Devotional documentary style needs a solid word count
        words = s["narration"].split()
        self.assertTrue(len(words) >= 300, f"Narration word count {len(words)} is too short")

    def test_13_exactly_three_shorts_scripts_generated(self):
        b = _make_brief(deity="shiva")
        s = generate_script(b)

        self.assertEqual(len(s["shorts_scripts"]), 3)
        for i, short in enumerate(s["shorts_scripts"], 1):
            self.assertIsInstance(short["title"], str)
            self.assertIsInstance(short["hook"], str)
            self.assertIsInstance(short["body"], str)
            self.assertTrue(len(short["body"]) > 0)

    def test_14_scene_scripts_count_and_visuals_match(self):
        b = _make_brief(deity="shiva")
        s = generate_script(b)

        self.assertEqual(len(s["scene_scripts"]), len(b["visual_plan"]))
        for i, scene in enumerate(s["scene_scripts"]):
            self.assertEqual(scene["scene"], i + 1)
            self.assertEqual(scene["visual_reference"], b["visual_plan"][i]["description"])
            self.assertTrue(len(scene["voice_text"]) > 0)
            self.assertTrue(len(scene["emotion"]) > 0)

    def test_15_script_file_writing_works(self):
        b = _make_brief(deity="shiva")

        with tempfile.TemporaryDirectory() as tmp_dir:
            brief_file = Path(tmp_dir) / "brief_test.json"
            brief_file.write_text(json.dumps(b), encoding="utf-8")

            out_dir = Path(tmp_dir) / "scripts"
            out_file = process_brief_file(brief_file, out_dir)

            self.assertTrue(out_file.exists())
            saved_script = json.loads(out_file.read_text(encoding="utf-8"))
            ok, err = validate_script_output(saved_script)
            self.assertTrue(ok, f"Saved script fails schema: {err}")

    def test_16_fallback_script_generation_works(self):
        # Test fallback generation for an unknown topic
        decision = {
            "approved_for_generation": True,
            "selected_topic": "Why We Perform Aarti and Ring Bells in Temples",
            "score": 62,
            "confidence": "high",
            "data_source": "youtube_api",
            "category": "Traditions",
            "deity": "traditions",
            "suggested_angle": "Acoustic resonance and temple ritual origins.",
            "content_gap": "Possible gap."
        }
        b = generate_content_brief(decision)
        s = generate_script(b)

        ok, err = validate_script_output(s)
        self.assertTrue(ok, f"Fallback script output fails schema: {err}")
        self.assertTrue(s["duration_seconds"] >= 300)
        self.assertIn("Aarti", s["title"])


# ─────────────────────────────────────────────────────────────────────────────
class TestScriptCLI(unittest.TestCase):
    """Test run_script_generator.py CLI interface and parameters."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.brief_dir = Path(self.tmp_dir.name) / "content_briefs"
        self.script_dir = Path(self.tmp_dir.name) / "scripts"
        self.brief_dir.mkdir()
        self.script_dir.mkdir()

        # Patch CLI folder paths
        self.patch_brief_dir = patch("run_script_generator.BRIEF_DIR", self.brief_dir)
        self.patch_script_dir = patch("run_script_generator.SCRIPT_DIR", self.script_dir)
        self.patch_brief_dir.start()
        self.patch_script_dir.start()

    def tearDown(self):
        self.patch_brief_dir.stop()
        self.patch_script_dir.stop()
        self.tmp_dir.cleanup()

    def test_cli_auto_discovery(self):
        # Write mock brief JSON
        brief_file = self.brief_dir / "content_brief_20260813_120000.json"
        brief_file.write_text(json.dumps(_make_brief()), encoding="utf-8")

        with patch("sys.argv", ["run_script_generator.py"]):
            run_script_generator.main()

        saved = list(self.script_dir.glob("script_*.json"))
        self.assertEqual(len(saved), 1)
        script_data = json.loads(saved[0].read_text(encoding="utf-8"))
        self.assertEqual(script_data["title"], "Secrets of Shiva's Snake: The Mastery Over Ego and Poison")

    def test_cli_custom_input_works(self):
        custom_brief = Path(self.tmp_dir.name) / "custom_brief.json"
        custom_brief.write_text(json.dumps(_make_brief(deity="ganesha")), encoding="utf-8")

        with patch("sys.argv", ["run_script_generator.py", "--input", str(custom_brief)]):
            run_script_generator.main()

        saved = list(self.script_dir.glob("script_*.json"))
        self.assertEqual(len(saved), 1)
        script_data = json.loads(saved[0].read_text(encoding="utf-8"))
        self.assertEqual(script_data["title"], "The Sacrifice of Ganesha: The Story of the Broken Tusk")

    def test_cli_no_save_works(self):
        brief_file = self.brief_dir / "content_brief_20260813_120000.json"
        brief_file.write_text(json.dumps(_make_brief()), encoding="utf-8")

        with patch("sys.argv", ["run_script_generator.py", "--no-save"]):
            run_script_generator.main()

        saved = list(self.script_dir.glob("script_*.json"))
        self.assertEqual(len(saved), 0)

    def test_rudraksha_beads_topic_propagation(self):
        """Verify 'Why Rudraksha Beads Are Worn' produces a script title about Rudraksha beads and not Shiva's Snake."""
        decision = {
            "approved_for_generation": True,
            "selected_topic": "Why Rudraksha Beads Are Worn",
            "score": 85,
            "confidence": "high",
            "data_source": "youtube_api",
            "category": "Stories of deities",
            "deity": "shiva",
            "suggested_angle": "The spiritual and physical significance of wearing Rudraksha beads.",
            "content_gap": "Low competition"
        }
        brief = generate_content_brief(decision)
        self.assertIn("Rudraksha", brief["primary_title"])
        self.assertNotIn("Snake", brief["primary_title"])

        script = generate_script(brief)
        self.assertIn("Rudraksha", script["title"])
        self.assertNotIn("Snake", script["title"])
        self.assertEqual(script["approval_metadata"]["selected_topic"], "Why Rudraksha Beads Are Worn")

    def test_mismatched_title_early_rejection(self):
        """Verify an unrelated script title for a given topic triggers early safety gate rejection."""
        brief = _make_brief(deity="shiva")
        brief["approval_metadata"]["selected_topic"] = "Why Rudraksha Beads Are Worn"
        # Manually force primary_title to mismatched Shiva's Snake title
        brief["primary_title"] = "Secrets of Shiva's Snake: The Mastery Over Ego and Poison"

        with self.assertRaises(ValueError) as ctx:
            generate_script(brief)
        self.assertIn("Early Safety Gate Rejection", str(ctx.exception))

    def test_vamana_mahabali_hindi_title_accepted(self):
        """Regression test: semantically relevant Hindi title for Vamana/Mahabali passes early safety gate."""
        brief = _make_brief(deity="vishnu")
        brief["approval_metadata"]["selected_topic"] = "How Vamana Avatar Humbled King Mahabali in Three Steps"
        brief["approval_metadata"]["language_code"] = "hi-IN"
        brief["primary_title"] = "वामन अवतार और महाबली: तीन पगों की दिव्य कथा"

        mock_hindi_script = {
            "title": "वामन अवतार और महाबली: तीन पगों की दिव्य कथा",
            "duration_seconds": 45,
            "narration": "भगवान वामन ने राजा महाबली के अहंकार को तीन पग भूमि में शांत किया। यह कथा हमें सत्य और समर्पण सिखाती है।",
            "scene_scripts": [
                {
                    "scene": 1,
                    "duration_seconds": 45,
                    "visual_reference": "वामन अवतार राजा महाबली के समक्ष तीन पग भूमि मांगते हुए",
                    "voice_text": "भगवान वामन ने राजा महाबली के अहंकार को तीन पग भूमि में शांत किया। यह कथा हमें सत्य और समर्पण सिखाती है।",
                    "emotion": "दिव्य और शांत",
                }
            ],
            "retention_hooks": ["वामन अवतार का रहस्य"],
            "shorts_scripts": [{"title": "लघु कथा 1", "hook": "क्या आप जानते हैं?", "body": "भगवान वामन और राजा महाबली की दिव्य कथा।"}],
            "language_code": "hi-IN",
            "generation_source": "gemini",
        }

        with patch("src.content.gemini_provider.generate_script_with_gemini", return_value=mock_hindi_script):
            script = generate_script(brief, language_code="hi-IN")
        self.assertIn("वामन", script["title"])
        self.assertEqual(script["approval_metadata"]["selected_topic"], "How Vamana Avatar Humbled King Mahabali in Three Steps")

    def test_vamana_mahabali_telugu_title_accepted(self):
        """Regression test: semantically relevant Telugu title for Vamana/Mahabali passes early safety gate."""
        brief = _make_brief(deity="vishnu")
        brief["approval_metadata"]["selected_topic"] = "How Vamana Avatar Humbled King Mahabali in Three Steps"
        brief["approval_metadata"]["language_code"] = "te-IN"
        brief["primary_title"] = "వామన అవతారం మరియు మహాబలి: మూడు అడుగుల దివ్య కథ"

        mock_telugu_script = {
            "title": "వామన అవతారం మరియు మహాబలి: మూడు అడుగుల దివ్య కథ",
            "duration_seconds": 45,
            "narration": "వామన అవతారంలో శ్రీమహావిష్ణువు బలి చక్రవర్తి అహంకారాన్ని మూడు అడుగుల భూమితో అణచివేసిన దివ్య చరిత్ర.",
            "scene_scripts": [
                {
                    "scene": 1,
                    "duration_seconds": 45,
                    "visual_reference": "వామన అవతార దృశ్యం",
                    "voice_text": "వామన అవతారంలో శ్రీమహావిష్ణువు బలి చక్రవర్తి అహంకారాన్ని మూడు అడుగుల భూమితో అణచివేసిన దివ్య చరిత్ర.",
                    "emotion": "భక్తిరసం",
                }
            ],
            "retention_hooks": ["వామన అవతార రహస్యం"],
            "shorts_scripts": [{"title": "లఘు కథ 1", "hook": "మీకు తెలుసా?", "body": "వామన అవతారం మరియు మహాబలి కథ."}],
            "language_code": "te-IN",
            "generation_source": "gemini",
        }

        with patch("src.content.gemini_provider.generate_script_with_gemini", return_value=mock_telugu_script):
            script = generate_script(brief, language_code="te-IN")
        self.assertIn("వామన", script["title"])
        self.assertEqual(script["approval_metadata"]["selected_topic"], "How Vamana Avatar Humbled King Mahabali in Three Steps")

    def test_vamana_mahabali_unrelated_hindi_title_rejected(self):
        """Negative test: unrelated Hindi Shiva title for Vamana topic is rejected by early safety gate."""
        brief = _make_brief(deity="vishnu")
        brief["approval_metadata"]["selected_topic"] = "How Vamana Avatar Humbled King Mahabali in Three Steps"
        brief["approval_metadata"]["language_code"] = "hi-IN"
        brief["primary_title"] = "भगवान शिव और नाग वासुकि की कथा"

        mock_unrelated_hindi = {
            "title": "भगवान शिव और नाग वासुकि की कथा",
            "duration_seconds": 45,
            "narration": "भगवान शिव के गले में वासुकि नाग सुशोभित है।",
            "scene_scripts": [
                {
                    "scene": 1,
                    "duration_seconds": 45,
                    "visual_reference": "भगवान शिव कैलाश पर",
                    "voice_text": "भगवान शिव के गले में वासुकि नाग सुशोभित है।",
                    "emotion": "शांत",
                }
            ],
            "retention_hooks": ["शिव का रहस्य"],
            "shorts_scripts": [{"title": "लघु कथा 1", "hook": "क्या आप जानते हैं?", "body": "भगवान शिव और नाग वासुकि की कथा।"}],
            "language_code": "hi-IN",
            "generation_source": "gemini",
        }

        with patch("src.content.gemini_provider.generate_script_with_gemini", return_value=mock_unrelated_hindi):
            with self.assertRaises(ValueError) as ctx:
                generate_script(brief, language_code="hi-IN")
        self.assertIn("Early Safety Gate Rejection", str(ctx.exception))

    def test_vamana_mahabali_unrelated_telugu_title_rejected(self):
        """Negative test: unrelated Telugu Ganesha title for Vamana topic is rejected by early safety gate."""
        brief = _make_brief(deity="vishnu")
        brief["approval_metadata"]["selected_topic"] = "How Vamana Avatar Humbled King Mahabali in Three Steps"
        brief["approval_metadata"]["language_code"] = "te-IN"
        brief["primary_title"] = "వినాయకుని ఏకదంత రహస్యం మరియు మహాభారత రచన"

        mock_unrelated_telugu = {
            "title": "వినాయకుని ఏకదంత రహస్యం మరియు మహాభారత రచన",
            "duration_seconds": 45,
            "narration": "వినాయకుడు తన దంతాన్ని విరిచి మహాభారతం రచించిన దివ్య కథ.",
            "scene_scripts": [
                {
                    "scene": 1,
                    "duration_seconds": 45,
                    "visual_reference": "వినాయకుడు",
                    "voice_text": "వినాయకుడు తన దంతాన్ని విరిచి మహాభారతం రచించిన దివ్య కథ.",
                    "emotion": "భక్తి",
                }
            ],
            "retention_hooks": ["వినాయకుని రహస్యం"],
            "shorts_scripts": [{"title": "లఘు కథ 1", "hook": "మీకు తెలుసా?", "body": "వినాయకుని దివ్య లీలలు మరియు కథ."}],
            "language_code": "te-IN",
            "generation_source": "gemini",
        }

        with patch("src.content.gemini_provider.generate_script_with_gemini", return_value=mock_unrelated_telugu):
            with self.assertRaises(ValueError) as ctx:
                generate_script(brief, language_code="te-IN")
        self.assertIn("Early Safety Gate Rejection", str(ctx.exception))

    def test_multilingual_semantic_alignment_helper_positive_and_negative(self):
        """Directly test cross-lingual semantic alignment logic across positive and negative cases."""
        from src.script.generator import check_title_topic_semantic_alignment

        # Positive Hindi Shiva
        ok, reason = check_title_topic_semantic_alignment(
            "Why Lord Shiva Wears a Snake Around His Neck",
            "भगवान शिव और नाग वासुकि: अहंकार पर विजय की कथा"
        )
        self.assertTrue(ok)
        self.assertTrue("subject" in reason.lower() or "concept" in reason.lower())

        # Positive Telugu Ganesha
        ok, reason = check_title_topic_semantic_alignment(
            "Why Lord Ganesha Has One Broken Tusk",
            "గణపతి ఏకదంత రహస్యం మరియు దివ్య లీలలు"
        )
        self.assertTrue(ok)
        self.assertTrue("subject" in reason.lower() or "concept" in reason.lower())

        # Positive Telugu Golden Deer / Maricha
        ok, reason = check_title_topic_semantic_alignment(
            "The Lesson of Golden Deer Why Illusion Traps the Mind",
            "మాయా లేడి రహస్యం: భ్రమలలో చిక్కుకున్న మనసు"
        )
        self.assertTrue(ok)
        self.assertTrue("subject" in reason.lower())

        # Positive Telugu Raas Leela / Krishna
        ok, reason = check_title_topic_semantic_alignment(
            "The Sacred Mystery of Raas Leela Pure Soul Devotion",
            "గోపికల రాసలీలల అంతరార్థం: శ్రీకృష్ణుని దివ్య ప్రేమ రహస్యం",
            deity_hint="krishna"
        )
        self.assertTrue(ok)
        self.assertTrue("subject" in reason.lower() or "deity" in reason.lower())

        # Positive Hindi Aarti & Temple (matches specific subject 'aarti' and 'bell')
        ok, reason = check_title_topic_semantic_alignment(
            "Why We Perform Aarti and Ring Bells in Temples",
            "मंदिर में आरती और घंटी बजाने का आध्यात्मिक रहस्य"
        )
        self.assertTrue(ok)

        # Negative: Aarti topic with Shiva title
        ok, reason = check_title_topic_semantic_alignment(
            "Why We Perform Aarti and Ring Bells in Temples",
            "भगवान शिव और नाग वासुकि की कथा"
        )
        self.assertFalse(ok)
        self.assertTrue("no keyword" in reason or "rejected" in reason.lower())

        # Negative: Vamana topic with arbitrary unrelated Hindi string
        ok, reason = check_title_topic_semantic_alignment(
            "How Vamana Avatar Humbled King Mahabali in Three Steps",
            "सुंदर सुबह की ताज़ा हवा और शांति"
        )
        self.assertFalse(ok)
        self.assertIn("no keyword or deity connection", reason)

        # Regression Negative: Sharing broad concept 'avatar' between unrelated topics must reject
        ok, reason = check_title_topic_semantic_alignment(
            "Why Kalki Avatar Will Restore Cosmic Dharma",
            "भगवान शिव का रुद्र अवतार और संहार"
        )
        self.assertFalse(ok)
        self.assertTrue("shares only broad generic concept" in reason or "conflicting" in reason.lower())

        # Regression Negative: Sharing broad concept 'three' (तीन) between unrelated topics must reject
        ok, reason = check_title_topic_semantic_alignment(
            "Three Hidden Lessons from Lord Shiva's Cosmic Dance",
            "भगवान गणेश के तीन दिव्य रहस्य"
        )
        self.assertFalse(ok)
        self.assertTrue("shares only broad generic concept" in reason or "conflicting" in reason.lower())

        # Regression Negative: Sharing broad concept 'temple' (मंदिर) between unrelated topics must reject
        ok, reason = check_title_topic_semantic_alignment(
            "Why We Perform Aarti and Ring Bells in Temples",
            "भगवान शिव और नाग वासुकि की कथा: सोमनाथ मंदिर का इतिहास"
        )
        self.assertFalse(ok)
        self.assertTrue("shares only broad generic concept" in reason or "conflicting" in reason.lower())

        # Regression Negative: Pure broad generic concepts alone with no deity or specific subject must reject
        ok, reason = check_title_topic_semantic_alignment(
            "Three Sacred Life Lessons from Ancient Indian Dharma",
            "सनातन धर्म में तीन दिव्य रहस्यों की कथा"
        )
        self.assertFalse(ok)
        self.assertIn("shares only broad generic concept", reason)

        # Regression Negative: Conflicting story subjects under same deity (Matsya Avatar vs Kalki Avatar) must reject
        ok, reason = check_title_topic_semantic_alignment(
            "How Matsya Avatar Saved Manu from the Great Deluge",
            "भगवान विष्णु के कल्कि अवतार का रहस्य"
        )
        self.assertFalse(ok)
        self.assertIn("conflicting story subjects", reason.lower())

    def test_unrelated_topic_sharing_broad_concept_fails_early_safety_gate(self):
        """Regression test: LLM returning a title that shares only a broad concept (e.g. 'avatar') fails safety gate."""
        brief = _make_brief(deity="vishnu")
        brief["approval_metadata"]["selected_topic"] = "Why Kalki Avatar Will Restore Cosmic Dharma"
        brief["approval_metadata"]["language_code"] = "hi-IN"
        brief["primary_title"] = "भगवान शिव का रुद्र अवतार और संहार"

        mock_unrelated_script = {
            "title": "भगवान शिव का रुद्र अवतार और संहार",
            "duration_seconds": 45,
            "narration": "भगवान शिव का रुद्र अवतार सृष्टि के कल्याण के लिए हुआ।",
            "scene_scripts": [
                {
                    "scene": 1,
                    "duration_seconds": 45,
                    "visual_reference": "भगवान शिव",
                    "voice_text": "भगवान शिव का रुद्र अवतार सृष्टि के कल्याण के लिए हुआ।",
                    "emotion": "शांत",
                }
            ],
            "retention_hooks": ["रुद्र अवतार"],
            "shorts_scripts": [{"title": "लघु कथा 1", "hook": "क्या आप जानते हैं?", "body": "भगवान शिव का रुद्र अवतार।"}],
            "language_code": "hi-IN",
            "generation_source": "gemini",
        }

        with patch("src.content.gemini_provider.generate_script_with_gemini", return_value=mock_unrelated_script):
            with self.assertRaises(ValueError) as ctx:
                generate_script(brief, language_code="hi-IN")
        self.assertIn("Early Safety Gate Rejection", str(ctx.exception))
        self.assertTrue("broad generic concept" in str(ctx.exception) or "conflicting" in str(ctx.exception).lower())

    def test_deity_aliases_do_not_classify_mahabali_as_vishnu_and_avatars_not_interchangeable(self):
        """Verifies Mahabali is not treated as Vishnu and different Vishnu avatars are not interchangeable."""
        from src.assets.selector import resolve_deity
        from src.script.generator import check_title_topic_semantic_alignment

        # Mahabali alone is not Lord Vishnu
        self.assertIsNone(resolve_deity("King Mahabali's Sacrifice", default=None))
        self.assertIsNone(resolve_deity("महाबली की कथा", default=None))

        # Different avatars under Vishnu cannot be swapped
        ok, reason = check_title_topic_semantic_alignment(
            "How Vamana Avatar Humbled King Mahabali in Three Steps",
            "भगवान विष्णु का वराह अवतार और हिरण्याक्ष वध"
        )
        self.assertFalse(ok)
        self.assertIn("conflicting story subjects", reason.lower())

        # Valid Vamana-Mahabali cross-language match continues to pass
        ok, reason = check_title_topic_semantic_alignment(
            "How Vamana Avatar Humbled King Mahabali in Three Steps",
            "वामन अवतार और महाबली: तीन पगों की दिव्य कथा"
        )
        self.assertTrue(ok)

    def test_kedarnath_and_telugu_semantic_alignment_regression(self):
        """
        Phase 5H Regression Tests:
        Validates cross-lingual semantic matching for Kedarnath Temple and Bhim Shila,
        ensuring authentic Telugu spellings and transliterations match correctly while
        strictly rejecting generic-only titles, unrelated deities, and incorrect transliterations.
        """
        from src.script.generator import check_title_topic_semantic_alignment

        # 1. Exact Kedarnath Telugu title and English topic (Phase 5H reported incident)
        ok, reason = check_title_topic_semantic_alignment(
            "The Mystery of Kedarnath Temple Surviving Himalayan Flood",
            "కేదారనాథ్ ప్రళయం: భీమ్ శిల రక్షించిన అద్భుత రహస్యం",
            deity_hint="shiva",
        )
        self.assertTrue(ok, f"Expected exact Kedarnath Telugu title to match topic, got: {reason}")
        self.assertIn("specific subject", reason.lower())

        # 2. Telugu title with matching English subject (Kedarnath + Bhim Shila)
        ok, reason = check_title_topic_semantic_alignment(
            "The Miracle of Kedarnath and Bhim Shila",
            "కేదారనాథ్ భీమ్ శిల దివ్య రహస్యం",
            deity_hint="shiva",
        )
        self.assertTrue(ok, f"Expected matching Kedarnath & Bhim Shila title to pass, got: {reason}")
        self.assertIn("specific subject", reason.lower())

        # 3. English title with matching Telugu topic
        ok, reason = check_title_topic_semantic_alignment(
            "కేదారనాథ్ ఆలయ దివ్య రహస్యాలు",
            "The Sacred Mystery of Kedarnath Temple",
            deity_hint="shiva",
        )
        self.assertTrue(ok, f"Expected English title to match Telugu Kedarnath topic, got: {reason}")
        self.assertIn("specific subject", reason.lower())

        # 4. Generic mystery title without a specific subject — MUST REJECT
        ok, reason = check_title_topic_semantic_alignment(
            "The Mystery of Kedarnath Temple Surviving Himalayan Flood",
            "ఆలయాల అద్భుత రహస్యాలు మరియు కథ",
            deity_hint="shiva",
        )
        self.assertFalse(ok, "Generic temple mystery title lacking deity/subject must be rejected")
        self.assertIn("shares only broad generic concept", reason)

        # 5. Unrelated deity/title — MUST REJECT
        ok, reason = check_title_topic_semantic_alignment(
            "The Mystery of Kedarnath Temple Surviving Himalayan Flood",
            "వినాయకుడి ఏకదంత రహస్యం మరియు పూజా విధానం",
            deity_hint="shiva",
        )
        self.assertFalse(ok, "Unrelated deity (Ganesha) title on Kedarnath topic must be rejected")
        self.assertTrue("conflicting" in reason.lower() or "rejected" in reason.lower())

        # 6. Incorrect transliteration — must NOT create a false match
        ok, reason = check_title_topic_semantic_alignment(
            "The Mystery of Kedarnath Temple Surviving Himalayan Flood",
            "కేదరి కొండల అద్భుత రహస్యం",
            deity_hint="shiva",
        )
        self.assertFalse(ok, "Incorrect transliteration must not create a false match")

        # 7. Existing valid Telugu titles continue passing
        # Ganesha broken tusk
        ok, reason = check_title_topic_semantic_alignment(
            "Why Lord Ganesha Has One Broken Tusk",
            "గణపతి ఏకదంత రహస్యం మరియు దివ్య లీలలు",
        )
        self.assertTrue(ok)
        # Golden deer
        ok, reason = check_title_topic_semantic_alignment(
            "The Lesson of Golden Deer Why Illusion Traps the Mind",
            "మాయా లేడి రహస్యం: భ్రమలలో చిక్కుకున్న మనసు",
        )
        self.assertTrue(ok)
        # Raas leela
        ok, reason = check_title_topic_semantic_alignment(
            "The Sacred Mystery of Raas Leela Pure Soul Devotion",
            "గోపికల రాసలీలల అంతరార్థం: శ్రీకృష్ణుని దివ్య ప్రేమ రహస్యం",
            deity_hint="krishna",
        )
        self.assertTrue(ok)

        # 8. Existing unrelated-title rejection tests continue passing
        ok, reason = check_title_topic_semantic_alignment(
            "Why We Perform Aarti and Ring Bells in Temples",
            "भगवान शिव और नाग वासुकि की कथा",
        )
        self.assertFalse(ok)
        ok, reason = check_title_topic_semantic_alignment(
            "How Matsya Avatar Saved Manu from the Great Deluge",
            "भगवान विष्णु के कल्कि अवतार का रहस्य",
        )
        self.assertFalse(ok)
        self.assertIn("conflicting story subjects", reason.lower())

    def test_markandeya_and_seed_topics_telugu_semantic_alignment_regression(self):
        """
        Regression tests for Run 290 incident:
        Markandeya and other seed topics translated into Telugu titles must pass
        check_title_topic_semantic_alignment without false-positive generic-concept rejections.
        """
        from src.script.generator import check_title_topic_semantic_alignment

        # Exact Run 290 failing case
        ok, reason = check_title_topic_semantic_alignment(
            "The Story of Markandeya How Shiva Defeated Death",
            "మృత్యువునే జయించిన భక్తి: మార్కండేయ మహర్షి దివ్య కథ",
            deity_hint="shiva",
        )
        self.assertTrue(ok, f"Expected Markandeya Telugu title to match topic, got: {reason}")

        # Other previously uncovered seed topics in Telugu
        cases = [
            ("Why Garuda Is Vishnu's Eternal Vahana", "గరుత్మంతుడు విష్ణువుకు వాహనంగా ఎలా మారాడు?", "garuda"),
            ("Why Lord Shiva Applies Sacred Ash Bhasma on His Entire Body", "శివుడు శరీరమంతా విభూతి భస్మం ఎందుకు ధరిస్తాడు?", "shiva"),
            ("Why Lord Shiva Manifested as Ardhanarishvara Half Man Half Woman", "అర్ధనారీశ్వర తత్వం: శివశక్తుల ఏకత్వ రహస్యం", "shiva"),
            ("How Krishna Subdued Kaliya the Giant Water Serpent", "కాళీయ మర్దనం: శ్రీకృష్ణుడు సర్పాన్ని ఎలా అణచివేశాడు?", "krishna"),
            ("The Unbreakable Friendship of Krishna and Poor Brahmin Sudama", "సుదాముని అటుకులు: స్నేహానికి నిలువెత్తు నిదర్శనం", "krishna"),
        ]
        for topic, title, hint in cases:
            ok, reason = check_title_topic_semantic_alignment(topic, title, deity_hint=hint)
            self.assertTrue(ok, f"Expected '{title}' to match '{topic}', got: {reason}")

        # Conflicting subject must still be rejected
        ok, reason = check_title_topic_semantic_alignment(
            "The Story of Markandeya How Shiva Defeated Death",
            "వినాయకుడి ఏకదంత రహస్యం మరియు దివ్య కథ",
            deity_hint="shiva",
        )
        self.assertFalse(ok)

        # All 98 seed topics must synthesize cleanly and pass alignment + pre-voice QA without substring collisions
        from src.research.report import SUGGESTED_TOPICS
        from src.content.telugu_blueprints import synthesize_telugu_brief, synthesize_telugu_script_from_brief
        from src.script.script_qa_gate import run_pre_voice_script_qa

        for item in SUGGESTED_TOPICS:
            topic = item["topic"]
            deity = item.get("deity", "")
            brief = synthesize_telugu_brief(topic, deity_hint=deity)
            script = synthesize_telugu_script_from_brief(brief, content_type="short")
            script["language_code"] = "te-IN"
            script["approval_metadata"] = {"selected_topic": topic, "deity": deity, "language_code": "te-IN"}
            ok, reason = check_title_topic_semantic_alignment(topic, script["title"], deity_hint=deity)
            self.assertTrue(ok, f"Alignment failed for '{topic}' -> '{script['title']}': {reason}")
            qa_ok, _, qa_errs = run_pre_voice_script_qa(
                script,
                canonical_topic=topic,
                deity_hint=deity,
                language_code="te-IN",
                content_type="short",
                fail_fast=False,
            )
            self.assertTrue(qa_ok, f"Pre-voice QA failed for '{topic}': {qa_errs}")



# ─────────────────────────────────────────────────────────────────────────────
class TestIndicLanguageScriptIntegrityRegression(unittest.TestCase):
    """
    Regression tests for Workflow #168 incident:
    English narration was produced for a hi-IN run because:
      (a) _generate_fallback_script() was called silently for Indic languages
      (b) There was no post-generation Indic-script integrity guard

    These tests ensure that hi-IN and te-IN ALWAYS produce Indic-script content.
    """

    def _make_indic_brief(self, language_code: str) -> dict:
        """Build a minimal valid brief with approval_metadata for Indic generation."""
        from src.content.gemini_provider import _OFFLINE_BRIEFS, _OFFLINE_SCRIPTS
        # Use the offline Indic template as the basis for the brief
        tmpl = json.loads(json.dumps(_OFFLINE_BRIEFS[language_code]))
        tmpl["approval_metadata"] = {
            "approved_for_generation": True,
            "selected_topic": "Why Lord Shiva Wears a Snake Around His Neck",
            "deity": "shiva",
            "score": 82,
            "confidence": "high",
            "data_source": "youtube_api",
            "category": "mythology",
            "language_code": language_code,
        }
        tmpl["language_code"] = language_code
        tmpl["content_type"] = "short"
        tmpl["format"] = "narrated"
        return tmpl

    def test_hindi_script_contains_devanagari(self):
        """generate_script() with hi-IN must always return Devanagari narration."""
        import re
        brief = self._make_indic_brief("hi-IN")
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            script = generate_script(brief, language_code="hi-IN")
        self.assertIn("language_code", script)
        self.assertEqual(script["language_code"], "hi-IN")
        narration = script.get("narration", "")
        has_devanagari = bool(re.search(r"[\u0900-\u097F]", narration))
        self.assertTrue(
            has_devanagari,
            f"Hindi narration must contain Devanagari script. Got: '{narration[:120]}'"
        )

    def test_telugu_script_contains_telugu_glyphs(self):
        """generate_script() with te-IN must always return Telugu-script narration."""
        import re
        brief = self._make_indic_brief("te-IN")
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            script = generate_script(brief, language_code="te-IN")
        self.assertEqual(script["language_code"], "te-IN")
        narration = script.get("narration", "")
        has_telugu = bool(re.search(r"[\u0C00-\u0C7F]", narration))
        self.assertTrue(
            has_telugu,
            f"Telugu narration must contain Telugu script glyphs. Got: '{narration[:120]}'"
        )

    def test_generate_fallback_script_raises_for_hindi(self):
        """_generate_fallback_script() must raise ValueError for hi-IN."""
        from src.script.generator import _generate_fallback_script
        brief = self._make_indic_brief("hi-IN")
        with self.assertRaises(ValueError) as ctx:
            _generate_fallback_script(brief, language_code="hi-IN")
        self.assertIn("hi-IN", str(ctx.exception))
        self.assertIn("English fallback scripts are not permitted", str(ctx.exception))

    def test_generate_fallback_script_raises_for_telugu(self):
        """_generate_fallback_script() must raise ValueError for te-IN."""
        from src.script.generator import _generate_fallback_script
        brief = self._make_indic_brief("te-IN")
        with self.assertRaises(ValueError) as ctx:
            _generate_fallback_script(brief, language_code="te-IN")
        self.assertIn("te-IN", str(ctx.exception))

    def test_language_integrity_guard_fires_for_english_narration(self):
        """Language integrity guard must block English narration when language is hi-IN."""
        import re
        from src.content.gemini_provider import _OFFLINE_SCRIPTS
        # Inject an English narration into the Gemini offline template to simulate
        # the Workflow #168 failure mode: Gemini returns English → offline template
        # also returns English (hypothetically corrupt scenario).
        corrupted_script = json.loads(json.dumps(_OFFLINE_SCRIPTS["hi-IN"]))
        corrupted_script["narration"] = (
            "Welcome to Divine Dharshanam Daily. Today, we investigate the profound "
            "mystery of Lord Shiva and the serpent Vasuki."
        )
        brief = self._make_indic_brief("hi-IN")

        # generate_script_with_gemini is lazily imported inside the if-block in generator.py,
        # so we must patch it at its origin module where Python will look up the name.
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            with patch(
                "src.content.gemini_provider.generate_script_with_gemini",
                return_value=corrupted_script,
            ):
                with self.assertRaises(ValueError) as ctx:
                    generate_script(brief, language_code="hi-IN")
        self.assertIn("Language Integrity Failure", str(ctx.exception))
        self.assertIn("hi-IN", str(ctx.exception))

    def test_indic_script_never_routed_to_english_fallback(self):
        """For hi-IN/te-IN, generate_script() must NEVER call _generate_fallback_script."""
        from src.script import generator as gen_mod
        brief = self._make_indic_brief("hi-IN")
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            with patch.object(gen_mod, "_generate_fallback_script", wraps=gen_mod._generate_fallback_script) as mock_fallback:
                generate_script(brief, language_code="hi-IN")
                mock_fallback.assert_not_called()

    def test_offline_template_is_genuine_indic_script(self):
        """Verify the offline Indic script templates contain legitimate native glyphs."""
        import re
        from src.content.gemini_provider import _OFFLINE_SCRIPTS
        for lang, script in _OFFLINE_SCRIPTS.items():
            narration = script.get("narration", "")
            if lang == "hi-IN":
                has_script = bool(re.search(r"[\u0900-\u097F]", narration))
                self.assertTrue(has_script, f"hi-IN offline template missing Devanagari")
            elif lang == "te-IN":
                has_script = bool(re.search(r"[\u0C00-\u0C7F]", narration))
                self.assertTrue(has_script, f"te-IN offline template missing Telugu glyphs")

    def test_predominantly_english_with_single_indic_char_fails(self):
        """A single Indic character in predominantly English narration must NOT pass."""
        from src.content.gemini_provider import _OFFLINE_SCRIPTS
        corrupted = json.loads(json.dumps(_OFFLINE_SCRIPTS["hi-IN"]))
        # 99% English with a single Hindi character
        corrupted["narration"] = (
            "Welcome to Divine Dharshanam Daily. Today we explore Lord Shiva and Vasuki snake ॐ. "
            "This is completely English text with just one symbol."
        )
        brief = self._make_indic_brief("hi-IN")
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            with patch(
                "src.content.gemini_provider.generate_script_with_gemini",
                return_value=corrupted,
            ):
                with self.assertRaises(ValueError) as ctx:
                    generate_script(brief, language_code="hi-IN")
        self.assertIn("Language Integrity Failure", str(ctx.exception))
        self.assertIn("predominantly non-Devanagari", str(ctx.exception))

    def test_corrupted_scene_voice_text_fails(self):
        """Even if narration is Hindi, any corrupted or English scene voice_text must fail."""
        from src.content.gemini_provider import _OFFLINE_SCRIPTS
        corrupted = json.loads(json.dumps(_OFFLINE_SCRIPTS["hi-IN"]))
        # Scene 1 is corrupted with English text
        corrupted["scene_scripts"][0]["voice_text"] = "This scene text is accidentally in English."
        brief = self._make_indic_brief("hi-IN")
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            with patch(
                "src.content.gemini_provider.generate_script_with_gemini",
                return_value=corrupted,
            ):
                with self.assertRaises(ValueError) as ctx:
                    generate_script(brief, language_code="hi-IN")
        self.assertIn("Language Integrity Failure", str(ctx.exception))
        self.assertIn("scene_scripts[0].voice_text", str(ctx.exception))

    def test_empty_scene_voice_text_fails(self):
        """Empty or whitespace-only scene voice_text must fail."""
        from src.content.gemini_provider import _OFFLINE_SCRIPTS
        corrupted = json.loads(json.dumps(_OFFLINE_SCRIPTS["hi-IN"]))
        corrupted["scene_scripts"][0]["voice_text"] = "   "
        brief = self._make_indic_brief("hi-IN")
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            with patch(
                "src.content.gemini_provider.generate_script_with_gemini",
                return_value=corrupted,
            ):
                with self.assertRaises(ValueError) as ctx:
                    generate_script(brief, language_code="hi-IN")
        self.assertIn("Language Integrity Failure", str(ctx.exception))
        self.assertIn("empty or not a valid string", str(ctx.exception))

    def test_legitimate_borrowed_words_and_numbers_pass(self):
        """Legitimate borrowed words, URLs, numbers, and brand names must pass."""
        from src.script.generator import validate_text_language_integrity
        hindi_with_branding = (
            "YouTube पर Divine Dharshanam Daily में आपका हार्दिक स्वागत है। "
            "आज हम भगवान शिव के 108 पावन नामों और वासुकी नाग के रहस्य को समझेंगे। "
            "https://youtube.com/@DivineDharshanamDaily पर अधिक जानकारी देखें।"
        )
        ok, err = validate_text_language_integrity(hindi_with_branding, "hi-IN", "narration")
        self.assertTrue(ok, f"Expected legitimate Hindi with branding to pass, got error: {err}")

        telugu_with_branding = (
            "YouTube లో Divine Dharshanam Daily కి స్వాగతం. "
            "ఈ రోజు మనం పరమశివుని 108 దివ్య నామాలు మరియు వాసుకి పాము రహస్యం తెలుసుకుందాం."
        )
        ok, err = validate_text_language_integrity(telugu_with_branding, "te-IN", "narration")
        self.assertTrue(ok, f"Expected legitimate Telugu with branding to pass, got error: {err}")

    def test_english_runs_unaffected_by_indic_guard(self):
        """English scripts must not be subjected to Indic language validation."""
        from src.script.generator import validate_script_language_integrity
        english_script = {
            "title": "Lord Shiva and the Snake",
            "narration": "Welcome to Divine Dharshanam Daily. Today we explore Lord Shiva.",
            "scene_scripts": [{"scene": 1, "voice_text": "This is scene one in English."}],
        }
        ok, err = validate_script_language_integrity(english_script, "en-US")
        self.assertTrue(ok)
        ok, err = validate_script_language_integrity(english_script, None)
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
