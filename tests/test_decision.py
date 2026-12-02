"""
tests/test_decision.py
Unit tests for Phase 2B.1 — Topic Decision Engine.
Tests all validation gates, deterministic selection priority, JSON output schema, and CLI behavior.
All tests run offline without network access or live API dependencies.
"""

import sys
import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.getcwd())

from src.decision.validator import validate_candidate, validate_candidates
from src.decision.selector  import select_topic
from src.decision.report    import run_decision_pipeline
import run_decision


# ── Helper: generate mock candidate dicts ─────────────────────────────────────
def _make_candidate(
    topic: str = "Test Topic",
    overall_score: int = 70,
    confidence: str = "high",
    data_source: str = "youtube_api",
    category: str = "Hindu mythology",
    **kwargs
) -> dict:
    """Helper to build a structurally valid research candidate."""
    base = {
        "topic": topic,
        "category": category,
        "deity": "shiva",
        "suggested_angle": "Test suggested angle for topic.",
        "data_source": data_source,
        "is_mock": data_source in ("mock", "offline"),
        "confidence": confidence,
        "closest_festival": "Maha Shivratri",
        "days_to_festival": 100,
        "festival_verified": True,
        "festival_source": "test",
        "score_version": "v0.1",
        "overall_score": overall_score,
        "demand_score": 80,
        "relevance_score": 75,
        "competition_score": 70,
        "evergreen_score": 65,
        "freshness_score": 60,
        "curiosity_score": 92,
        "long_form_potential": 70,
        "shorts_potential": 80,
        "content_gap": "Possible gap — low saturation with moderate-to-high demand signals.",
        "related_videos": [],
        "stats": {}
    }
    base.update(kwargs)
    return base


# ─────────────────────────────────────────────────────────────────────────────
class TestDecisionValidator(unittest.TestCase):
    """Test candidate structural completeness and safety gates."""

    def test_valid_candidate_passes(self):
        c = _make_candidate()
        ok, reasons = validate_candidate(c)
        self.assertTrue(ok)
        self.assertEqual(reasons, [])

    def test_mock_topic_rejected(self):
        c = _make_candidate(data_source="mock")
        ok, reasons = validate_candidate(c)
        self.assertFalse(ok)
        self.assertTrue(any("data_source" in r for r in reasons))

    def test_offline_topic_rejected(self):
        c = _make_candidate(data_source="offline")
        ok, reasons = validate_candidate(c)
        self.assertFalse(ok)
        self.assertTrue(any("data_source" in r for r in reasons))

    def test_low_confidence_rejected(self):
        c = _make_candidate(confidence="low")
        ok, reasons = validate_candidate(c)
        self.assertFalse(ok)
        self.assertTrue(any("confidence" in r for r in reasons))

    def test_medium_confidence_rejected(self):
        c = _make_candidate(confidence="medium")
        ok, reasons = validate_candidate(c)
        self.assertFalse(ok)
        self.assertTrue(any("confidence" in r for r in reasons))

    def test_score_below_threshold_rejected(self):
        c = _make_candidate(overall_score=59)
        ok, reasons = validate_candidate(c, min_score=60)
        self.assertFalse(ok)
        self.assertTrue(any("overall_score" in r for r in reasons))

    def test_score_at_threshold_passes(self):
        c = _make_candidate(overall_score=60)
        ok, _ = validate_candidate(c, min_score=60)
        self.assertTrue(ok)

    def test_missing_required_field_rejected(self):
        c = _make_candidate()
        del c["suggested_angle"]
        ok, reasons = validate_candidate(c)
        self.assertFalse(ok)
        self.assertTrue(any("suggested_angle" in r for r in reasons))

    def test_null_required_field_rejected(self):
        c = _make_candidate()
        c["category"] = None
        ok, reasons = validate_candidate(c)
        self.assertFalse(ok)
        self.assertTrue(any("category" in r for r in reasons))


# ─────────────────────────────────────────────────────────────────────────────
class TestDecisionSelector(unittest.TestCase):
    """Test sorting priority, deterministic ranking, and deduplication."""

    def test_highest_valid_topic_selected(self):
        c1 = _make_candidate("Low score", overall_score=65)
        c2 = _make_candidate("High score", overall_score=85)
        c3 = _make_candidate("Mid score", overall_score=75)
        res = select_topic([c1, c2, c3])
        self.assertEqual(res["selected"]["topic"], "High score")

    def test_tie_breakers_evaluated_correctly(self):
        # Tie-breaker order:
        # 1. overall_score (equal)
        # 2. demand_score
        # 3. freshness_score
        # 4. content_gap strength ("possible gap" > "high saturation")
        # 5. relevance_score
        # 6. curiosity_score
        # 7. topic (alphabetical string tie-breaker)

        # Tie 1: demand score beats others
        c1 = _make_candidate("T1 A", overall_score=70, demand_score=80)
        c2 = _make_candidate("T1 B", overall_score=70, demand_score=85)
        res = select_topic([c1, c2])
        self.assertEqual(res["selected"]["topic"], "T1 B")

        # Tie 2: freshness beats relevance
        c3 = _make_candidate("T2 A", overall_score=70, demand_score=80, freshness_score=50)
        c4 = _make_candidate("T2 B", overall_score=70, demand_score=80, freshness_score=60)
        res = select_topic([c3, c4])
        self.assertEqual(res["selected"]["topic"], "T2 B")

        # Tie 3: gap strength beats relevance
        c5 = _make_candidate("T3 A", overall_score=70, demand_score=80, freshness_score=50, content_gap="high saturation")
        c6 = _make_candidate("T3 B", overall_score=70, demand_score=80, freshness_score=50, content_gap="possible gap")
        res = select_topic([c5, c6])
        self.assertEqual(res["selected"]["topic"], "T3 B")

        # Tie 4: alphabetical string fallback
        c7 = _make_candidate("Alpha Topic", overall_score=70, demand_score=80, freshness_score=50, curiosity_score=90)
        c8 = _make_candidate("Beta Topic", overall_score=70, demand_score=80, freshness_score=50, curiosity_score=90)
        res = select_topic([c7, c8])
        self.assertEqual(res["selected"]["topic"], "Alpha Topic")

    def test_duplicate_topics_deduplicated_safely(self):
        # Two topics sharing >= 2 non-stop-words are near-duplicates
        c1 = _make_candidate("Why Lord Ganesha Has One Broken Tusk", overall_score=80)
        c2 = _make_candidate("Story of Ganesha and His Broken Tusk", overall_score=75) # Near-duplicate
        c3 = _make_candidate("Why Lord Shiva Wears a Snake Around His Neck", overall_score=70) # Distinct

        res = select_topic([c1, c2, c3])
        self.assertEqual(res["selected"]["topic"], "Why Lord Ganesha Has One Broken Tusk")
        self.assertEqual(len(res["ranked"]), 3)
        # Verify c2 was dropped as duplicate
        deduped_topics = [x["topic"] for x in res["dedup_removed"]]
        self.assertIn("Story of Ganesha and His Broken Tusk", deduped_topics)

        # Verify c3 remains in unique rank candidates list implicitly via final select length
        # Unique list count can be derived from ranked minus dedup_removed
        self.assertEqual(len(res["ranked"]) - len(res["dedup_removed"]), 2)

    def test_deterministic_selection_order(self):
        # Shuffled order of identical lists must yield identical selection
        c1 = _make_candidate("A", overall_score=80, demand_score=90)
        c2 = _make_candidate("B", overall_score=80, demand_score=85)
        c3 = _make_candidate("C", overall_score=70, demand_score=95)

        res1 = select_topic([c1, c2, c3])
        res2 = select_topic([c3, c2, c1])
        self.assertEqual(res1["selected"]["topic"], res2["selected"]["topic"])
        self.assertEqual(res1["selected"]["topic"], "A")


# ─────────────────────────────────────────────────────────────────────────────
def _seed_decision_test_records():
    from src.assets.approval_registry import get_trusted_registry, TrustedAssetApprovalRecord
    reg = get_trusted_registry()
    seeds = [
        ("assets/gods/lakshmi_devi/test_l.jpg", "lakshmi_devi"),
        ("assets/gods/durga/test_d.jpg", "durga"),
        ("assets/gods/lord_shiva/test_s.jpg", "lord_shiva"),
        ("assets/gods/ganesha/test_g.jpg", "ganesha"),
        ("assets/gods/hanuman/test_h.jpg", "hanuman"),
        ("assets/gods/krishna/test_k.jpg", "krishna"),
        ("assets/gods/lord_vishnu/test_v.jpg", "lord_vishnu"),
        ("assets/gods/santoshi_ma/test_sm.jpg", "santoshi_ma"),
        ("assets/gods/annapurneshwari/test_ap.jpg", "annapurneshwari"),
        ("assets/gods/surya/test_su.jpg", "surya"),
        ("assets/gods/kaal_bhairav/test_kb.jpg", "kaal_bhairav"),
        ("assets/gods/shani/test_shani.jpg", "shani"),
        ("assets/gods/kali/test_kali.jpg", "kali"),
        ("assets/gods/subramanya/test_sub.jpg", "subramanya"),
        ("assets/gods/budha/test_budha.jpg", "budha"),
        ("assets/gods/parvathi/test_parvathi.jpg", "parvathi"),
        ("assets/gods/chandra/test_chandra.jpg", "chandra"),
    ]
    for p, d in seeds:
        sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        rec = TrustedAssetApprovalRecord(
            record_id=f"APPR-DEC-{d.upper()}-001",
            exact_rel_path=p,
            canonical_deity=d,
            approval_status="APPROVED",
            provenance="Decision test seed record",
            aspect_ratio="9:16",
            content_type="image",
            reviewer="REV-TEST-01",
            review_timestamp="2026-11-20T10:00:00Z",
            sha256=sha,
        )
        source_dec = {
            "decision": "APPROVED",
            "reviewer": "REV-TEST-01",
            "candidate_deity": d,
            "asset_path": p,
            "sha256": sha,
            "timestamp": "2026-11-20T10:00:00Z",
        }
        reg.register_record(rec, source_decision=source_dec)


def _cleanup_decision_test_records():
    from src.assets.approval_registry import get_trusted_registry
    get_trusted_registry().reset_to_builtins()


class TestDecisionPipeline(unittest.TestCase):
    """Test full decision pipeline output schema and edge cases."""

    def setUp(self):
        _seed_decision_test_records()

    def tearDown(self):
        _cleanup_decision_test_records()

    def test_valid_decision_json_generated(self):
        c1 = _make_candidate("Valid", overall_score=75)
        c2 = _make_candidate("Mock", overall_score=85, data_source="mock")

        with tempfile.TemporaryDirectory() as tmp_dir:
            orig_output = run_decision.decision_report.OUTPUT_DIR
            run_decision.decision_report.OUTPUT_DIR = Path(tmp_dir)
            try:
                decision = run_decision_pipeline([c1, c2], min_score=60, save=True)

                # Check memory schema
                self.assertTrue(decision["approved_for_generation"])
                self.assertEqual(decision["selected_topic"], "Valid")
                self.assertEqual(decision["score"], 75)
                self.assertEqual(decision["confidence"], "high")
                self.assertEqual(decision["data_source"], "youtube_api")
                self.assertEqual(decision["category"], "Hindu mythology")
                self.assertIsNotNone(decision["selected_at"])
                self.assertEqual(len(decision["rejected_candidates"]), 1)
                self.assertEqual(decision["rejected_candidates"][0]["topic"], "Mock")

                # Check persistence
                saved_files = list(Path(tmp_dir).glob("decision_*.json"))
                self.assertEqual(len(saved_files), 1)
                saved_data = json.loads(saved_files[0].read_text(encoding="utf-8"))
                self.assertEqual(saved_data["selected_topic"], "Valid")
            finally:
                run_decision.decision_report.OUTPUT_DIR = orig_output

    def test_completely_unsafe_research_fails_closed(self):
        c1 = _make_candidate("Mock", overall_score=85, data_source="mock")
        c2 = _make_candidate("Low Conf", overall_score=90, confidence="low")
        c3 = _make_candidate("Offline", overall_score=95, data_source="offline")

        decision = run_decision_pipeline([c1, c2, c3], min_score=60, save=False)
        self.assertFalse(decision["approved_for_generation"])
        self.assertIsNone(decision["selected_topic"])
        self.assertIn("No research candidate passed", decision["reason"])

    def test_mixed_real_and_mock_selects_only_real(self):
        # Mock candidate has higher score, but must be bypassed for the valid candidate
        c_mock = _make_candidate("Mock Topic", overall_score=95, data_source="mock")
        c_real = _make_candidate("Real Topic", overall_score=65, data_source="youtube_api")

        decision = run_decision_pipeline([c_mock, c_real], min_score=60, save=False)
        self.assertTrue(decision["approved_for_generation"])
        self.assertEqual(decision["selected_topic"], "Real Topic")

    def test_sunday_scheduled_deity_fails_closed_when_assets_missing(self):
        """On Sunday when neither Surya nor Kaal Bhairav has assets, pipeline fails closed."""
        from src.decision.weekday_deity import KOLKATA_TZ
        from datetime import datetime
        sunday_dt = datetime(2026, 11, 22, 12, 0, tzinfo=KOLKATA_TZ)
        with patch("src.assets.approval_registry.TrustedAssetApprovalRegistry.has_approved_assets_for_deity", return_value=False), \
             patch("src.decision.weekday_deity.get_current_kolkata_datetime", return_value=sunday_dt), \
             patch("src.decision.report.get_current_kolkata_datetime", return_value=sunday_dt):
            c1 = _make_candidate("Valid Topic on Sunday", overall_score=75)
            decision = run_decision_pipeline([c1], min_score=60, save=False)
            self.assertFalse(decision["approved_for_generation"])
            self.assertIn("Generation skipped", decision["reason"])
            self.assertIn("Sunday", decision["reason"])


# ─────────────────────────────────────────────────────────────────────────────
class TestDecisionCLI(unittest.TestCase):
    """Test run_decision.py CLI inputs, outputs, and auto-discovery."""

    def setUp(self):
        _seed_decision_test_records()
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.research_dir = Path(self.tmp_dir.name) / "research"
        self.decision_dir = Path(self.tmp_dir.name) / "decision"
        self.research_dir.mkdir()
        self.decision_dir.mkdir()

        # Patch paths in run_decision and report modules
        self.patch_research_dir = patch("run_decision.RESEARCH_DIR", self.research_dir)
        self.patch_decision_dir = patch("src.decision.report.OUTPUT_DIR", self.decision_dir)
        self.patch_research_dir.start()
        self.patch_decision_dir.start()

    def tearDown(self):
        self.patch_research_dir.stop()
        self.patch_decision_dir.stop()
        self.tmp_dir.cleanup()
        _cleanup_decision_test_records()

    def test_cli_auto_locates_latest_research_file(self):
        # Write two mock research files with chronological names
        f1 = self.research_dir / "research_results_20260810_120000.json"
        f2 = self.research_dir / "research_results_20260812_120000.json"

        # f1 has a topic that passes; f2 has a different topic that passes.
        c1 = _make_candidate("Topic Old", overall_score=70)
        c2 = _make_candidate("Topic New", overall_score=80)

        f1.write_text(json.dumps([c1]), encoding="utf-8")
        f2.write_text(json.dumps([c2]), encoding="utf-8")

        # Mock sys.argv to run auto-locate (no arguments)
        with patch("sys.argv", ["run_decision.py", "--no-save"]):
            with patch("sys.exit") as mock_exit:
                run_decision.main()
                mock_exit.assert_called_once_with(0) # Approved exit code is 0

        # Verify new files were created in decision dir?
        # We passed --no-save in argv so no file should be written, but we can verify
        # what topic was selected by running without --no-save as well.
        with patch("sys.argv", ["run_decision.py"]):
            with patch("sys.exit") as mock_exit:
                run_decision.main()
                mock_exit.assert_called_once_with(0)

        decision_files = list(self.decision_dir.glob("decision_*.json"))
        self.assertEqual(len(decision_files), 1)
        data = json.loads(decision_files[0].read_text(encoding="utf-8"))
        # Must have loaded the newer file (f2 -> Topic New)
        self.assertEqual(data["selected_topic"], "Topic New")

    def test_custom_input_param_works(self):
        # Create a file outside the auto-locate pattern
        custom_file = Path(self.tmp_dir.name) / "custom_res.json"
        c = _make_candidate("Custom Input Topic", overall_score=85)
        custom_file.write_text(json.dumps([c]), encoding="utf-8")

        with patch("sys.argv", ["run_decision.py", "--input", str(custom_file)]):
            with patch("sys.exit") as mock_exit:
                run_decision.main()
                mock_exit.assert_called_once_with(0)

        decision_files = list(self.decision_dir.glob("decision_*.json"))
        self.assertEqual(len(decision_files), 1)
        data = json.loads(decision_files[0].read_text(encoding="utf-8"))
        self.assertEqual(data["selected_topic"], "Custom Input Topic")

    def test_custom_min_score_param_works(self):
        f = self.research_dir / "research_results_20260813_120000.json"
        c = _make_candidate("Topic with 65", overall_score=65)
        f.write_text(json.dumps([c]), encoding="utf-8")

        # Under default threshold (60), it should be approved (exit 0)
        with patch("sys.argv", ["run_decision.py", "--no-save"]):
            with patch("sys.exit") as mock_exit:
                run_decision.main()
                mock_exit.assert_called_once_with(0)

        # Under elevated threshold (70), it should be rejected (exit 2)
        with patch("sys.argv", ["run_decision.py", "--min-score", "70", "--no-save"]):
            with patch("sys.exit") as mock_exit:
                run_decision.main()
                mock_exit.assert_called_once_with(2)

    def test_decision_succeeds_when_valid_candidate_beyond_first_3(self):
        """Verify decision engine evaluates beyond candidate 3 and selects valid candidate 4."""
        c1 = _make_candidate("Published Topic 1", overall_score=85)
        c2 = _make_candidate("Mock Topic 2", overall_score=80, data_source="mock")
        c3 = _make_candidate("Low Score Topic 3", overall_score=50)
        c4 = _make_candidate("Valid Deep Candidate 4", overall_score=72)
        c5 = _make_candidate("Valid Deep Candidate 5", overall_score=68)

        # Mock publishing history to simulate c1 already published
        published_set = {"published topic 1"}
        with patch("src.decision.validator._load_published_topics", return_value=published_set):
            valid, rejected = validate_candidates([c1, c2, c3, c4, c5], min_score=60)
            self.assertEqual(len(valid), 2)
            self.assertEqual([v["topic"] for v in valid], ["Valid Deep Candidate 4", "Valid Deep Candidate 5"])

            decision = run_decision_pipeline([c1, c2, c3, c4, c5], min_score=60, save=False)
            self.assertTrue(decision["approved_for_generation"])
            self.assertEqual(decision["selected_topic"], "Valid Deep Candidate 4")

    def test_published_topic_rejection(self):
        """Verify published topics are strictly rejected by safety gate."""
        c_pub = _make_candidate("Already Published Topic", overall_score=90)
        published_set = {"already published topic"}
        ok, reasons = validate_candidate(c_pub, published_topics=published_set)
        self.assertFalse(ok)
        self.assertTrue(any("already published" in r for r in reasons))

    def test_production_safety_gates_uncompromised(self):
        """Verify mock data, low confidence, and score < 60 remain strictly rejected."""
        c_mock = _make_candidate("Mock Data", data_source="mock")
        c_low_conf = _make_candidate("Low Confidence", confidence="low")
        c_low_score = _make_candidate("Low Score", overall_score=55)

        self.assertFalse(validate_candidate(c_mock)[0])
        self.assertFalse(validate_candidate(c_low_conf)[0])
        self.assertFalse(validate_candidate(c_low_score)[0])

    def test_cli_on_sunday_exits_2_when_assets_missing(self):
        """On Sunday when no approved assets exist, CLI exits with code 2."""
        from src.decision.weekday_deity import KOLKATA_TZ
        from datetime import datetime
        sunday_dt = datetime(2026, 11, 22, 12, 0, tzinfo=KOLKATA_TZ)
        f = self.research_dir / "research_results_20260813_120000.json"
        c = _make_candidate("Sunday Topic", overall_score=85)
        f.write_text(json.dumps([c]), encoding="utf-8")

        with patch("src.assets.approval_registry.TrustedAssetApprovalRegistry.has_approved_assets_for_deity", return_value=False), \
             patch("src.decision.weekday_deity.get_current_kolkata_datetime", return_value=sunday_dt), \
             patch("src.decision.report.get_current_kolkata_datetime", return_value=sunday_dt), \
             patch("sys.argv", ["run_decision.py", "--no-save"]), \
             patch("sys.exit") as mock_exit:
            run_decision.main()
            mock_exit.assert_called_once_with(2)

    def test_controlled_exception_prefers_asset_backed_deity(self):
        """Controlled exception filters to deities with approved assets when available."""
        from src.decision.weekday_deity import KOLKATA_TZ
        from datetime import datetime
        wed_dt = datetime(2026, 12, 2, 12, 0, tzinfo=KOLKATA_TZ)
        # On Wednesday (ganesha, krishna), provide neither; provide surya (0 assets, high score)
        # and lord_shiva (has approved assets, slightly lower score).
        c_surya = _make_candidate("Lord Surya Chariot Mystery", overall_score=95, deity="surya")
        c_shiva = _make_candidate("Lord Shiva Kedarnath Mystery", overall_score=80, deity="lord_shiva")
        with patch("src.decision.weekday_deity.get_current_kolkata_datetime", return_value=wed_dt), \
             patch("src.decision.report.get_current_kolkata_datetime", return_value=wed_dt), \
             patch("src.assets.approval_registry.TrustedAssetApprovalRegistry.has_approved_assets_for_deity", side_effect=lambda d: d in ("ganesha", "krishna", "lord_shiva")):
            decision = run_decision_pipeline([c_surya, c_shiva], min_score=60, save=False, language_code="te-IN")
            self.assertTrue(decision["approved_for_generation"])
            self.assertTrue(decision["weekday_deity_context"]["controlled_exception_applied"])
            self.assertEqual(decision["selected_topic"], "Lord Shiva Kedarnath Mystery")


if __name__ == "__main__":
    unittest.main()
