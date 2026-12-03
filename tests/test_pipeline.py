"""
tests/test_pipeline.py
Unit tests for Phase 2I — Production Pipeline Orchestrator.
Tests state creation, transitions, persistence, resuming, subprocess mocks, dry runs, and failure handling.
Runs completely offline without external network or API dependencies.
"""

import sys
import os
import json
import tempfile
import unittest
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.getcwd())

from src.pipeline.state import PipelineState, STAGES
from src.pipeline.orchestrator import PipelineRunner
from src.pipeline.logger import PipelineLogger
import run_pipeline


# ─────────────────────────────────────────────────────────────────────────────
class TestPipelineState(unittest.TestCase):
    """Tests PipelineState management, stage transitions, and persistence (Tests 1-12)."""

    def test_1_state_initialized_with_id(self):
        state = PipelineState("test_pipeline_run")
        self.assertEqual(state.pipeline_id, "test_pipeline_run")

    def test_2_state_default_current_stage(self):
        state = PipelineState()
        self.assertEqual(state.current_stage, "RESEARCH")

    def test_3_state_default_completed_list(self):
        state = PipelineState()
        self.assertEqual(state.completed_stages, [])

    def test_4_state_default_failed_stage_none(self):
        state = PipelineState()
        self.assertIsNone(state.failed_stage)

    def test_5_state_update_stage_progress(self):
        state = PipelineState()
        state.update_stage("RESEARCH", "IN_PROGRESS")
        self.assertEqual(state.current_stage, "RESEARCH")
        self.assertIsNone(state.failed_stage)

    def test_6_state_update_stage_completed(self):
        state = PipelineState()
        state.update_stage("RESEARCH", "COMPLETED")
        # Moves to DECISION stage
        self.assertEqual(state.current_stage, "DECISION")
        self.assertIn("RESEARCH", state.completed_stages)

    def test_7_state_update_stage_completed_final(self):
        state = PipelineState()
        state.completed_stages = STAGES[:-1]
        state.update_stage(STAGES[-1], "COMPLETED")
        self.assertEqual(state.current_stage, "UPLOAD_READY")

    def test_8_state_update_stage_failure(self):
        state = PipelineState()
        state.update_stage("CONTENT", "FAILED")
        self.assertEqual(state.failed_stage, "CONTENT")
        self.assertEqual(state.current_stage, "CONTENT")

    def test_9_state_outputs(self):
        state = PipelineState()
        state.set_output("test_key", "C:\\path\\to\\file.json")
        self.assertEqual(state.get_output("test_key"), "C:/path/to/file.json")

    def test_10_state_save_writes_json(self):
        state = PipelineState("save_test")
        state.set_output("key", "val")
        
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            out_file = state.save(tmp_path)
            self.assertTrue(out_file.exists())
            
            data = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(data["pipeline_id"], "save_test")
            self.assertEqual(data["outputs"]["key"], "val")

    def test_11_state_load_parses(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            state = PipelineState("load_test")
            state.update_stage("RESEARCH", "COMPLETED")
            state.save(tmp_path)
            
            loaded = PipelineState.load("load_test", state_dir=tmp_path)
            self.assertEqual(loaded.pipeline_id, "load_test")
            self.assertEqual(loaded.current_stage, "DECISION")
            self.assertIn("RESEARCH", loaded.completed_stages)

    def test_12_state_load_not_found(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            with self.assertRaises(FileNotFoundError):
                PipelineState.load("non_existent_id", state_dir=Path(tmp_dir))


# ─────────────────────────────────────────────────────────────────────────────
class TestPipelineOrchestrator(unittest.TestCase):
    """Tests PipelineRunner actions, dry run, fail-safes, and mock end-to-end runs (Tests 13-21)."""

    def setUp(self):
        self.env_patcher = patch.dict(os.environ, {
            "YOUTUBE_PUBLISH": "false",
            "YOUTUBE_PUBLISH_AUTHORIZED": "false",
            "DRY_RUN": "true",
            "RENDER_ONLY": "true",
        })
        self.env_patcher.start()

    def tearDown(self):
        self.env_patcher.stop()

    def test_13_runner_stores_dry_run(self):
        runner = PipelineRunner(dry_run=True)
        self.assertTrue(runner.dry_run)

    def test_14_missing_input_rejections(self):
        state = PipelineState()
        # Skipped RESEARCH stage output setting
        runner = PipelineRunner(state)
        
        with self.assertRaises(ValueError):
            runner.run_decision()

    def test_15_non_existent_input_file_rejections(self):
        state = PipelineState()
        state.set_output("research_output", "non_existent_file_path.json")
        runner = PipelineRunner(state)
        
        with self.assertRaises(ValueError):
            runner.run_decision()

    def test_15b_directory_as_input_rejections(self):
        state = PipelineState()
        state.set_output("research_output", ".")
        runner = PipelineRunner(state)
        
        with self.assertRaises(ValueError):
            runner.run_decision()

    def test_16_stage_failure_updates_state(self):
        state = PipelineState()
        runner = PipelineRunner(state)
        
        with patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, "cmd", stderr="Mock error")):
            with tempfile.TemporaryDirectory() as tmp_dir:
                with patch("src.pipeline.state.STATE_DIR", Path(tmp_dir)):
                    with self.assertRaises(RuntimeError):
                        runner.run_research()
                    
                    self.assertEqual(state.failed_stage, "RESEARCH")

    def test_17_stage_failure_persists_state(self):
        state = PipelineState("persist_fail_run")
        runner = PipelineRunner(state)
        
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            with patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, "cmd", stderr="Mock error")):
                with self.assertRaises(RuntimeError):
                    runner._execute_cmd(["cmd"], "RESEARCH")
                
                # State should be written to state directory
                state.save(tmp_path)
                loaded = PipelineState.load("persist_fail_run", state_dir=tmp_path)
                self.assertEqual(loaded.failed_stage, "RESEARCH")

    def test_18_decision_safety_gate_failure(self):
        state = PipelineState()
        runner = PipelineRunner(state)
        
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            
            # Setup a decision JSON that is unapproved
            decision_file = tmp_path / "decision_fail.json"
            decision_file.write_text(json.dumps({
                "approved_for_generation": False,
                "reason": "Overall opportunity score is below threshold"
            }), encoding="utf-8")
            
            research_dummy = tmp_path / "research.json"
            research_dummy.write_text("{}", encoding="utf-8")
            state.set_output("research_output", research_dummy)
            state.set_output("decision_output", decision_file)
            
            # Patch find_latest_file to return our unapproved decision JSON
            with patch.object(runner, "_find_latest_file", return_value=decision_file):
                with patch.object(runner, "_execute_cmd"):
                    # Triggering run_decision must raise ValueError on unapproved status
                    with self.assertRaises(ValueError):
                        runner.run_decision()

    def test_19_dry_run_modes(self):
        state = PipelineState()
        runner = PipelineRunner(state, dry_run=True)
        self.assertTrue(runner.dry_run)

    @patch.dict(os.environ, {"RENDER_ONLY": "true", "YOUTUBE_PUBLISH": "false", "YOUTUBE_PUBLISH_AUTHORIZED": "false"})
    def test_20_resume_loading_skips(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            qa_file = tmp_path / "qa.json"
            qa_file.write_text("{}", encoding="utf-8")

            state = PipelineState("resume_skip_run")
            state.completed_stages = ["RESEARCH", "DECISION"]
            state.current_stage = "CONTENT"
            state.set_output("qa_output", qa_file)

            # Verify execution starts from CONTENT stage
            with patch.object(PipelineRunner, "run_content") as mock_content:
                with patch.object(PipelineRunner, "run_script") as mock_script:
                    with patch.object(PipelineRunner, "run_voice") as mock_voice:
                        with patch.object(PipelineRunner, "run_visual") as mock_visual:
                            with patch.object(PipelineRunner, "run_video") as mock_video:
                                with patch.object(PipelineRunner, "run_thumbnail") as mock_thumbnail:
                                    with patch.object(PipelineRunner, "run_qa") as mock_qa:
                                        with patch.object(PipelineRunner, "run_publisher", return_value=qa_file) as mock_pub:
                                            runner = PipelineRunner(state, dry_run=True)
                                            runner.execute_pipeline()
                                            
                                            # Content and subsequent should be called, but not research/decision
                                            mock_content.assert_called_once()
                                            mock_script.assert_called_once()

    @patch.dict(os.environ, {"RENDER_ONLY": "true", "YOUTUBE_PUBLISH": "false", "YOUTUBE_PUBLISH_AUTHORIZED": "false"})
    def test_21_successful_full_pipeline_mock_execution(self):
        state = PipelineState("full_mock_run")
        
        # Setup files on disk to prevent path validation failures
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            
            research_f = tmp_path / "research_results.json"
            decision_f = tmp_path / "decision.json"
            brief_f = tmp_path / "brief.json"
            script_f = tmp_path / "script.json"
            audio_f = tmp_path / "audio.json"
            visual_f = tmp_path / "visual.json"
            video_map_f = tmp_path / "video_map.json"
            mp4_f = tmp_path / "video.mp4"
            thumb_f = tmp_path / "thumb.json"
            qa_f = tmp_path / "qa.json"
            pub_f = tmp_path / "publish.json"
            
            research_f.write_text("{}", encoding="utf-8")
            decision_f.write_text(json.dumps({"approved_for_generation": True, "selected_topic": "topic", "data_source": "youtube_api", "confidence": "high"}), encoding="utf-8")
            brief_f.write_text("{}", encoding="utf-8")
            script_f.write_text("{}", encoding="utf-8")
            audio_f.write_text("{}", encoding="utf-8")
            visual_f.write_text("{}", encoding="utf-8")
            mp4_f.write_bytes(b"\x00\x00\x00\x20ftypisom" + b"\x00" * 100)
            video_map_f.write_text(json.dumps({"video_file": str(mp4_f)}), encoding="utf-8")
            thumb_f.write_text("{}", encoding="utf-8")
            qa_f.write_text("{}", encoding="utf-8")
            pub_f.write_text("{}", encoding="utf-8")
            
            state.set_output("research_output", research_f)
            state.set_output("decision_output", decision_f)
            state.set_output("content_brief_output", brief_f)
            state.set_output("script_output", script_f)
            state.set_output("audio_map_output", audio_f)
            state.set_output("visual_map_output", visual_f)
            state.set_output("video_map_output", video_map_f)
            state.set_output("video_output", mp4_f)
            state.set_output("thumbnail_output", thumb_f)
            state.set_output("qa_output", qa_f)
            state.set_output("publishing_output", pub_f)
            
            # Setup stage return values
            with patch.object(PipelineRunner, "run_research", return_value=research_f) as m_res:
                with patch.object(PipelineRunner, "run_decision", return_value=decision_f) as m_dec:
                    with patch.object(PipelineRunner, "run_content", return_value=brief_f) as m_con:
                        with patch.object(PipelineRunner, "run_script", return_value=script_f) as m_scr:
                            with patch.object(PipelineRunner, "run_voice", return_value=audio_f) as m_voi:
                                with patch.object(PipelineRunner, "run_visual", return_value=visual_f) as m_vis:
                                    with patch.object(PipelineRunner, "run_video", return_value=video_map_f) as m_vid:
                                        with patch.object(PipelineRunner, "run_thumbnail", return_value=thumb_f) as m_thu:
                                            with patch.object(PipelineRunner, "run_qa", return_value=qa_f) as m_qa:
                                                with patch.object(PipelineRunner, "run_publisher", return_value=pub_f) as m_pub:
                                                    runner = PipelineRunner(state, dry_run=True)
                                                    runner.execute_pipeline()
                                                    
                                                    # All stages should be invoked
                                                    m_res.assert_called_once()
                                                    m_dec.assert_called_once()
                                                    m_con.assert_called_once()
                                                    m_scr.assert_called_once()
                                                    m_voi.assert_called_once()
                                                    m_vis.assert_called_once()
                                                    m_vid.assert_called_once()
                                                    m_thu.assert_called_once()
                                                    m_qa.assert_called_once()
                                                    m_pub.assert_called_once()
                                                    
                                                    self.assertEqual(state.current_stage, "UPLOAD_READY")
                                                    self.assertIn("UPLOAD_READY", state.completed_stages)

    @patch.dict(os.environ, {"RENDER_ONLY": "false", "YOUTUBE_PUBLISH": "true", "YOUTUBE_PUBLISH_AUTHORIZED": "true"})
    def test_22_publish_requested_exits_1_on_decision_fail_closed(self):
        """When publishing is requested, fail-closed DECISION halt must exit 1."""
        with patch.object(
            PipelineRunner,
            "execute_pipeline",
            side_effect=ValueError("Stage DECISION execution failed: no research candidate passed production safety gates"),
        ), patch("sys.argv", ["run_pipeline.py", "--language", "te-IN", "--content-type", "short", "--format", "narrated"]):
            with self.assertRaises(SystemExit) as cm:
                run_pipeline.main()
            self.assertEqual(cm.exception.code, 1)

    @patch.dict(os.environ, {"RENDER_ONLY": "true", "YOUTUBE_PUBLISH": "false", "YOUTUBE_PUBLISH_AUTHORIZED": "false"})
    def test_23_render_only_exits_0_on_decision_fail_closed(self):
        """When render-only is active (publish not requested), safe DECISION skip exits 0."""
        with patch.object(
            PipelineRunner,
            "execute_pipeline",
            side_effect=ValueError("Stage DECISION execution failed: no research candidate passed production safety gates"),
        ), patch("sys.argv", ["run_pipeline.py", "--language", "te-IN", "--content-type", "short", "--format", "narrated", "--render-only"]):
            with self.assertRaises(SystemExit) as cm:
                run_pipeline.main()
            self.assertEqual(cm.exception.code, 0)

    @patch.dict(
        os.environ,
        {
            "RENDER_ONLY": "false",
            "YOUTUBE_PUBLISH": "true",
            "YOUTUBE_PUBLISH_AUTHORIZED": "true",
            "TOKEN_JSON": json.dumps({
                "client_id": "cid",
                "client_secret": "csec",
                "refresh_token": "rtok",
                "scopes": ["https://www.googleapis.com/auth/youtube.upload"],
            }),
        },
    )
    def test_24_uploader_http_error_reporting(self):
        """publish_video extracts HTTP status and API reason on YouTube upload error."""
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from src.publisher.uploader import publish_video, PublishError

        class FakeHttpError(Exception):
            def __init__(self):
                super().__init__("quota exceeded")
                self.resp = SimpleNamespace(status=403)
                self.content = json.dumps({"error": {"errors": [{"reason": "quotaExceeded"}]}}).encode("utf-8")

        with tempfile.TemporaryDirectory() as tmp_dir:
            vid = Path(tmp_dir) / "test.mp4"
            vid.write_bytes(b"fake_mp4")
            qa = {"content_type": "short", "language_code": "te-IN", "selected_topic": "Test"}
            with patch("src.publisher.safety.verify_video_with_ffprobe"), \
                 patch("src.publisher.quota.check_publishing_quota", return_value=(True, "ok")), \
                 patch("youtube_uploader.upload_to_youtube", side_effect=FakeHttpError()):
                with self.assertRaises(PublishError) as cm:
                    publish_video(
                        creds=MagicMock(),
                        video_file=vid,
                        title="Test",
                        description="Desc",
                        tags=["telugu"],
                        category_id="22",
                        thumbnail_file=None,
                        qa=qa,
                        output_dir=tmp_dir,
                    )
                self.assertIn("status=403", str(cm.exception))
                self.assertIn("reason=quotaExceeded", str(cm.exception))

    def test_25_telugu_script_starts_with_hook(self):
        """Telugu script synthesis opens directly with a curiosity hook, not a generic welcome."""
        from src.content.telugu_blueprints import synthesize_telugu_brief, synthesize_telugu_script_from_brief

        brief = synthesize_telugu_brief("Why Lord Shiva Wears a Snake Around His Neck")
        script = synthesize_telugu_script_from_brief(brief, content_type="short")
        s1_text = script["scene_scripts"][0]["voice_text"].strip()
        self.assertFalse(s1_text.startswith("దివ్య దర్శనానికి స్వాగతం"))
        self.assertIn("?", s1_text[:120])


if __name__ == "__main__":
    unittest.main()
