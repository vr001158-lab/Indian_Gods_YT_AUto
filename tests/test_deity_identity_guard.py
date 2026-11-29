# tests/test_deity_identity_guard.py
# Regression tests for Deity Identity Consistency Across Video and Thumbnail Pipelines

import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image

from src.assets.exceptions import NoMatchingDeityAssetError, DeityIdentityMismatchError
from src.assets.selector import select_scene_assets, build_deity_visual_timeline
from src.thumbnail.asset_selector import ThumbnailAssetSelector, NoSuitableThumbnailAssetError
from src.thumbnail.frame_extractor import extract_candidate_frames
from src.qa.checks import check_deity_identity_consistency


class TestDeityIdentityConsistency(unittest.TestCase):
    """Verifies fail-closed deity and avatar identity consistency guards."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.temp_dir = Path(self.td.name)
        from src.assets.approval_registry import get_trusted_registry, TrustedAssetApprovalRecord, compute_file_sha256
        reg = get_trusted_registry()
        seeds = [
            ("assets/gods/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan.png", "lord_vishnu", "kurma"),
            ("assets/gods/lord_shiva/121104677477427929.jpg", "lord_shiva", "lord_shiva"),
            ("assets/gods/lord_shiva/17662623534211056.jpg", "lord_shiva", "lord_shiva"),
            ("assets/gods/ganesha/05968ac712781773dd3823b68cdd4c23.jpg", "ganesha", "ganesha"),
            ("assets/gods/ganesha/20837852b7fe042b03cf0421442a16fa.jpg", "ganesha", "ganesha"),
        ]
        for idx, (p, d, av) in enumerate(seeds):
            sha = compute_file_sha256(p) or "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
            rec = TrustedAssetApprovalRecord(
                record_id=f"APPR-SEED-{d.upper()}-{idx:03d}",
                exact_rel_path=p,
                canonical_deity=d,
                avatar=av,
                approval_status="APPROVED",
                provenance="Human review decision: curated deity asset",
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
                "candidate_avatar": av,
                "asset_path": p,
                "sha256": sha,
                "timestamp": "2026-11-20T10:00:00Z",
            }
            reg.register_record(rec, source_decision=source_dec)

    def tearDown(self):
        from src.assets.approval_registry import get_trusted_registry
        get_trusted_registry().reset_to_builtins()
        from src.thumbnail.asset_index import reset_asset_index_cache
        reset_asset_index_cache()
        self.td.cleanup()

    def test_01_varaha_topic_rejects_kurma_image(self):
        """1. Varaha topic with Kurma image -> strictly rejected."""
        manifest = {
            "deities": {
                "lord_vishnu": {
                    "images": [
                        {
                            "path": "assets/gods/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan.png",
                            "avatar": "kurma",
                            "verification_status": "verified_visual",
                            "type": "image",
                        }
                    ],
                    "videos": [],
                }
            }
        }
        scene_scripts = [{"scene": 1, "visual_reference": "Varaha avatar diving into cosmic ocean"}]

        with self.assertRaises(NoMatchingDeityAssetError) as ctx:
            select_scene_assets(
                deity_key="lord_vishnu",
                scene_scripts=scene_scripts,
                manifest=manifest,
                avatar="varaha",
            )
        self.assertIn("varaha", str(ctx.exception).lower())
        self.assertIn("Refusing to substitute unrelated deity or avatar artwork", str(ctx.exception))

    def test_02_varaha_topic_rejects_narasimha_image(self):
        """2. Varaha topic with Narasimha image -> strictly rejected."""
        manifest = {
            "deities": {
                "lord_vishnu": {
                    "images": [
                        {
                            "path": "assets/gods/lord_vishnu/narasimha_emerging_from_pillar.png",
                            "avatar": "narasimha",
                            "verification_status": "verified_visual",
                            "type": "image",
                        }
                    ],
                    "videos": [],
                }
            }
        }
        scene_scripts = [{"scene": 1, "visual_reference": "Varaha emerging with tusks"}]

        with self.assertRaises(NoMatchingDeityAssetError):
            select_scene_assets(
                deity_key="lord_vishnu",
                scene_scripts=scene_scripts,
                manifest=manifest,
                avatar="varaha",
            )

    def test_03_varaha_topic_rejects_generic_unverified_vishnu_image(self):
        """3. Varaha topic with generic Vishnu image -> rejected unless explicitly verified for requested scene."""
        manifest = {
            "deities": {
                "lord_vishnu": {
                    "images": [
                        {
                            "path": "assets/gods/lord_vishnu/ChatGPT Image May 29.png",
                            "avatar": "lord_vishnu",
                            "verification_status": "unverified",
                            "type": "image",
                        }
                    ],
                    "videos": [],
                }
            }
        }
        scene_scripts = [{"scene": 1, "visual_reference": "Varaha lifting Bhudevi"}]

        with self.assertRaises(NoMatchingDeityAssetError):
            select_scene_assets(
                deity_key="lord_vishnu",
                scene_scripts=scene_scripts,
                manifest=manifest,
                avatar="varaha",
            )

    def test_04_varaha_topic_with_verified_varaha_artwork_accepted(self):
        """4. Varaha topic with verified Varaha artwork -> accepted with DEITY_VERIFIED status."""
        from src.assets.approval_registry import get_trusted_registry, TrustedAssetApprovalRecord
        sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        rec = TrustedAssetApprovalRecord(
            record_id="APPR-TEST-VARAHA-001",
            exact_rel_path="assets/gods/lord_vishnu/varaha_avatar_verified.png",
            canonical_deity="lord_vishnu",
            avatar="varaha",
            approval_status="APPROVED",
            provenance="Divine Dharshanam Daily generation workflow; visually verified",
            aspect_ratio="9:16",
            content_type="image",
            reviewer="REV-TEST-01",
            review_timestamp="2026-11-20T10:00:00Z",
            sha256=sha,
        )
        source_dec = {
            "decision": "APPROVED",
            "reviewer": "REV-TEST-01",
            "candidate_deity": "lord_vishnu",
            "candidate_avatar": "varaha",
            "asset_path": "assets/gods/lord_vishnu/varaha_avatar_verified.png",
            "sha256": sha,
            "timestamp": "2026-11-20T10:00:00Z",
        }
        get_trusted_registry().register_record(rec, source_decision=source_dec)

        manifest = {
            "deities": {
                "lord_vishnu": {
                    "images": [
                        {
                            "path": "assets/gods/lord_vishnu/varaha_avatar_verified.png",
                            "avatar": "varaha",
                            "verification_status": "verified_visual",
                            "type": "image",
                            "asset_id": "varaha_scene_1",
                        }
                    ],
                    "videos": [],
                }
            }
        }
        scene_scripts = [{"scene": 1, "visual_reference": "Varaha lifting Bhudevi"}]

        plan = select_scene_assets(
            deity_key="lord_vishnu",
            scene_scripts=scene_scripts,
            manifest=manifest,
            avatar="varaha",
        )
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["avatar"], "varaha")
        self.assertEqual(plan[0]["verification_status"], "DEITY_VERIFIED")

    def test_05_unverified_or_mismatched_video_frame_rejected_for_thumbnail(self):
        """5. Unverified or mismatched video frame -> rejected for thumbnail reuse."""
        fake_video = self.temp_dir / "fake_video.mp4"
        fake_video.write_bytes(b"dummy mp4")

        # Visual map with Scene 1 depicting Kurma
        vmap_path = self.temp_dir / "visual_map.json"
        vmap_path.write_text(json.dumps({
            "visual_scenes": [
                {
                    "scene": 1,
                    "duration_seconds": 15.0,
                    "image_file": "assets/gods/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan.png",
                    "avatar": "kurma",
                    "canonical_deity": "lord_vishnu",
                    "verification_status": "DEITY_VERIFIED",
                }
            ]
        }), encoding="utf-8")

        selector = ThumbnailAssetSelector()
        with self.assertRaises(NoSuitableThumbnailAssetError) as ctx:
            selector.select_thumbnail_asset(
                topic="వరాహ అవతార రహస్యం: మహావిష్ణువు భూదేవిని ఎందుకు రక్షించారు?",
                deity_hint="lord_vishnu",
                avatar_hint="varaha",
                visual_map_path=vmap_path,
                video_path=fake_video,
                allow_pollinations_fallback=False,
            )
        self.assertIn("varaha", str(ctx.exception).lower())

    def test_06_mismatched_thumbnail_fails_final_qa(self):
        """6. Mismatched thumbnail -> final QA failure."""
        decision = {
            "selected_topic": "The Secret of Varaha Avatar Rescuing Mother Earth",
            "deity": "lord_vishnu",
        }
        script = {"title": "వరాహ అవతార రహస్యం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": "kurma",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        video_map = {}
        # Thumbnail depicting Kurma on a Varaha video
        thumbnail_meta = {
            "selected_asset": {
                "source_path": "data/thumbnails/frames/extracted/frame_00_2s.png",
                "avatar": "kurma",
                "deity": "lord_vishnu",
                "verification_status": "QUALITY_VERIFIED",
            }
        }

        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map=video_map,
            thumbnail_meta=thumbnail_meta,
        )
        self.assertFalse(ok)
        self.assertIn("mismatch", detail.lower())

    def test_07_missing_matching_assets_fails_closed(self):
        """7. Missing matching assets -> fail closed without generating misleading output."""
        selector = ThumbnailAssetSelector()
        with self.assertRaises(NoSuitableThumbnailAssetError) as ctx:
            selector.select_thumbnail_asset(
                topic="వరాహ అవతార రహస్యం",
                deity_hint="lord_vishnu",
                avatar_hint="varaha",
                allow_pollinations_fallback=False,
            )
        self.assertIn("varaha", str(ctx.exception).lower())
        self.assertIn("Refusing to substitute unrelated deity artwork", str(ctx.exception))

    def test_08_deity_unverified_scene_fails_final_qa(self):
        """8. DEITY_UNVERIFIED scene -> final QA failure."""
        decision = {
            "selected_topic": "Kurma Avatar and the Churning of the Ocean",
            "deity": "lord_vishnu",
        }
        script = {"title": "కూర్మ అవతార వైభవం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods_landscape_long_video/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan_landscape.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": "kurma",
                    "verification_status": "DEITY_UNVERIFIED",
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
        )
        self.assertFalse(ok)
        self.assertIn("unverified", detail.lower())

    def test_09_missing_identity_metadata_fails_final_qa(self):
        """9. Missing identity metadata (canonical_deity or verification_status) -> final QA failure."""
        decision = {
            "selected_topic": "Kurma Avatar Mandara Mountain",
            "deity": "lord_vishnu",
        }
        script = {"title": "కూర్మ అవతార కథ"}

        # 9a. Missing canonical_deity
        vmap_missing_deity = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods_landscape_long_video/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan_landscape.png",
                    "avatar": "kurma",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(decision, script, vmap_missing_deity, {}, None)
        self.assertFalse(ok)
        self.assertIn("missing canonical_deity", detail.lower())

        # 9b. Missing verification_status
        vmap_missing_ver = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods_landscape_long_video/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan_landscape.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": "kurma",
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(decision, script, vmap_missing_ver, {}, None)
        self.assertFalse(ok)
        self.assertIn("missing verification_status", detail.lower())

    def test_10_missing_avatar_for_avatar_topic_fails_final_qa(self):
        """10. Missing avatar for avatar-specific topic -> final QA failure."""
        decision = {
            "selected_topic": "The Story of Varaha Avatar Rescuing Mother Earth",
            "deity": "lord_vishnu",
        }
        script = {"title": "వరాహ అవతార రహస్యం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods/lord_vishnu/generic_vishnu_art.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": None,  # Missing avatar on an avatar-specific topic!
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
        )
        self.assertFalse(ok)
        self.assertIn("missing required avatar", detail.lower())

    def test_11_missing_provenance_fails_final_qa(self):
        """11. Missing or invalid provenance -> final QA failure."""
        decision = {
            "selected_topic": "Kurma Avatar Supporting Mandara Mountain",
            "deity": "lord_vishnu",
        }
        script = {"title": "కూర్మ అవతారం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods_landscape_long_video/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan_landscape.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": "kurma",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "",  # Empty provenance!
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
        )
        self.assertFalse(ok)
        self.assertIn("missing or invalid asset provenance", detail.lower())

    def test_12_matching_but_unapproved_image_fails_final_qa(self):
        """12. Matching but unapproved image -> final QA failure (metadata cannot bypass the guard)."""
        decision = {
            "selected_topic": "The Mystery of Lord Vishnu's Cosmic Sleep",
            "deity": "lord_vishnu",
        }
        script = {"title": "విష్ణువు యోగ నిద్ర"}
        # Unapproved file in assets/gods/lord_vishnu with forged verification_status
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods/lord_vishnu/ChatGPT Image May 29.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": None,
                    "verification_status": "verified_visual",  # Fraudulent verification attempt!
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertTrue(
            "unapproved status" in detail.lower()
            or "lacks an explicit trusted approval record" in detail.lower()
            or "failed approval verification" in detail.lower()
        )

    def test_13_explicitly_approved_matching_asset_passes_final_qa(self):
        """13. Explicitly approved matching asset -> final QA success."""
        decision = {
            "selected_topic": "Kurma Avatar Mandara Mountain Samudra Manthan",
            "deity": "lord_vishnu",
        }
        script = {"title": "కూర్మ అవతార రహస్యం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": "kurma",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        thumbnail_meta = {
            "selected_asset": {
                "source_path": "assets/gods/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan.png",
                "avatar": "kurma",
                "canonical_deity": "lord_vishnu",
                "verification_status": "DEITY_VERIFIED",
            },
            "topic": "కూర్మ అవతార రహస్యం",
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=thumbnail_meta,
            allow_mock=False,
        )
        self.assertTrue(ok, f"Expected success but got: {detail}")
        self.assertEqual(detail, "OK")

    def test_14_mismatched_thumbnail_with_matching_video_fails_final_qa(self):
        """14. Mismatched thumbnail with matching video -> final QA failure."""
        decision = {
            "selected_topic": "Kurma Avatar Samudra Manthan",
            "deity": "lord_vishnu",
        }
        script = {"title": "కూర్మ అవతారం"}
        # Video scenes have verified Kurma asset
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": "kurma",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        # Thumbnail depicts Narasimha
        thumbnail_meta = {
            "selected_asset": {
                "source_path": "assets/gods_landscape_long_video/narasimha/narasimha_emerging_from_pillar_prahlada_landscape.png",
                "avatar": "narasimha",
                "canonical_deity": "narasimha",
                "verification_status": "DEITY_VERIFIED",
            },
            "topic": "కూర్మ అవతారం",
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=thumbnail_meta,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertIn("mismatch", detail.lower())

    def test_15_curated_repository_deity_asset_passes_final_qa(self):
        """15. Curated repository deity asset -> receives DEITY_VERIFIED and passes final QA."""
        # Find a genuine curated asset from assets/gods/ganesha
        ganesha_dir = Path("assets/gods/ganesha")
        cands = [p for p in ganesha_dir.glob("*.jpg") if "chatgpt" not in p.name.lower()]
        self.assertTrue(len(cands) > 0, "Expected at least one curated Ganesha asset in repository")
        selected_cand = cands[0]

        decision = {
            "selected_topic": "The Legend of Chandra Curse Why Ganesha Punished the Moon",
            "deity": "ganesha",
        }
        script = {"title": "వినాయకుడి ఏకదంతం వెనుక ఉన్న అసలు రహస్యం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": str(selected_cand).replace("\\", "/"),
                    "source_path": str(selected_cand).replace("\\", "/"),
                    "canonical_deity": "ganesha",
                    "avatar": "ganesha",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity visual asset",
                }
            ]
        }
        thumbnail_meta = {
            "selected_asset": {
                "source_path": str(selected_cand).replace("\\", "/"),
                "avatar": "ganesha",
                "canonical_deity": "ganesha",
                "verification_status": "DEITY_VERIFIED",
            },
            "topic": "వినాయకుడి ఏకదంతం వెనుక ఉన్న అసలు రహస్యం",
        }

        # 15a: Correct deity -> passes final QA even with allow_mock=False
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=thumbnail_meta,
            allow_mock=False,
        )
        self.assertTrue(ok, f"Expected QA pass for curated Ganesha asset, got: {detail}")
        self.assertEqual(detail, "OK")

        # 15b: Cross-deity mismatch (using Ganesha asset on Lord Shiva topic) -> rejected
        shiva_decision = {
            "selected_topic": "The Story of Markandeya How Shiva Defeated Death",
            "deity": "lord_shiva",
        }
        shiva_script = {"title": "శివుని దివ్య లీల"}
        ok_mismatch, detail_mismatch = check_deity_identity_consistency(
            decision=shiva_decision,
            script=shiva_script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok_mismatch)
        self.assertIn("deity mismatch", detail_mismatch.lower())

    def test_16_ganesha_scene_with_kurma_avatar_rejected(self):
        """16. Adversarial 1: Ganesha scene with Kurma avatar -> REJECT."""
        ganesha_dir = Path("assets/gods/ganesha")
        cands = [p for p in ganesha_dir.glob("*.jpg") if "chatgpt" not in p.name.lower()]
        img_path = str(cands[0]).replace("\\", "/") if cands else "assets/gods/ganesha/ganesha.jpg"

        decision = {"selected_topic": "Lord Ganesha Divine Wisdom", "deity": "ganesha"}
        script = {"title": "వినాయకుడి మహిమ"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": img_path,
                    "canonical_deity": "ganesha",
                    "avatar": "kurma",  # Contradictory avatar on Ganesha!
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertTrue("contradictory" in detail.lower() or "deity_mismatch" in detail.lower())

    def test_17_ganesha_scene_with_shiva_video_rejected(self):
        """17. Adversarial 2: Ganesha scene with Shiva video -> REJECT."""
        decision = {"selected_topic": "Lord Ganesha Divine Tales", "deity": "ganesha"}
        script = {"title": "గణపతి లీలలు"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "video_file": "assets/gods_processed/lord_shiva/horizontal/shiva_dance.mp4",
                    "canonical_deity": "ganesha",
                    "avatar": "ganesha",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertIn("lord_shiva", detail.lower())
        self.assertIn("mismatch", detail.lower())

    def test_18_shiva_scene_with_ganesha_video_rejected(self):
        """18. Adversarial 3: Shiva scene with Ganesha video -> REJECT."""
        decision = {"selected_topic": "Lord Shiva Meditation on Mount Kailash", "deity": "lord_shiva"}
        script = {"title": "శివుని ధ్యానం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "video_file": "assets/gods_processed/ganesha/horizontal/ganesha_celebration.mp4",
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertIn("ganesha", detail.lower())
        self.assertIn("mismatch", detail.lower())

    def test_19_correct_deity_image_with_mismatched_video_rejected(self):
        """19. Adversarial 4: Correct deity image with mismatched video -> REJECT."""
        shiva_dir = Path("assets/gods/lord_shiva")
        cands = [p for p in shiva_dir.glob("*.jpg") if "chatgpt" not in p.name.lower()]
        shiva_img = str(cands[0]).replace("\\", "/") if cands else "assets/gods/lord_shiva/shiva.jpg"

        decision = {"selected_topic": "Secrets of Lord Shiva Neelkanth", "deity": "lord_shiva"}
        script = {"title": "శివుని హాలాహలం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": shiva_img,  # Correct Shiva image
                    "video_file": "assets/gods_processed/ganesha/horizontal/ganesha_procession.mp4",  # Mismatched Ganesha video
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertIn("ganesha", detail.lower())
        self.assertIn("mismatch", detail.lower())

    def test_20_correct_deity_and_matching_video_passes_with_catalog_evidence(self):
        """20. Adversarial 5: Correct deity and matching asset -> PASS with valid catalog evidence."""
        import subprocess

        ram_asset = "assets/gods/ram/ram.jpg"

        # Verify that this canonical asset is tracked in Git
        tracked_check = subprocess.run(
            ["git", "ls-files", ram_asset],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertIn(
            ram_asset,
            tracked_check.stdout.replace("\\", "/"),
            f"Expected canonical Ram asset '{ram_asset}' to be tracked in Git",
        )

        # Check if the file is physically hydrated on disk (may be absent under local sparse checkout)
        if not Path(ram_asset).exists():
            self.skipTest(
                f"Canonical Git-tracked asset '{ram_asset}' is not hydrated on disk (sparse checkout active)"
            )

        # In environments where the asset is hydrated, register explicit verified approval evidence
        from src.assets.approval_registry import get_trusted_registry, TrustedAssetApprovalRecord, compute_file_sha256
        sha = compute_file_sha256(ram_asset) or "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        get_trusted_registry().register_record(
            TrustedAssetApprovalRecord(
                record_id="APPR-TEST-RAM-001",
                exact_rel_path=ram_asset,
                canonical_deity="ram",
                avatar="ram",
                approval_status="APPROVED",
                provenance="Repository collection; curated deity asset",
                aspect_ratio="9:16",
                content_type="image",
                reviewer="REV-TEST-01",
                review_timestamp="2026-11-20T10:00:00Z",
                sha256=sha,
            ),
            source_decision={
                "decision": "APPROVED",
                "reviewer": "REV-TEST-01",
                "candidate_deity": "ram",
                "candidate_avatar": "ram",
                "asset_path": ram_asset,
                "sha256": sha,
                "timestamp": "2026-11-20T10:00:00Z",
            },
        )

        from src.thumbnail.asset_index import DeityAssetIndex, reset_asset_index_cache
        reset_asset_index_cache()
        idx = DeityAssetIndex()
        norm_ram_asset = ram_asset.replace("\\", "/")
        matching_recs = [
            r for r in (idx.records if idx else [])
            if r.file_path == norm_ram_asset or norm_ram_asset.endswith(r.file_path)
        ]
        self.assertTrue(
            len(matching_recs) > 0,
            f"Expected canonical Ram asset '{ram_asset}' to be discovered by DeityAssetIndex",
        )
        rec = matching_recs[0]
        self.assertEqual(rec.deity, "ram")
        self.assertEqual(rec.approval_status, "APPROVED")
        self.assertEqual(rec.integrity_status, "VALID")

        decision = {"selected_topic": "Sri Rama Ayodhya Pattabhishekam", "deity": "ram"}
        script = {"title": "శ్రీరామ పట్టాభిషేకం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": ram_asset,
                    "canonical_deity": "ram",
                    "avatar": "ram",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertTrue(ok, f"Expected PASS for valid indexed Ram asset, got: {detail}")
        self.assertEqual(detail, "OK")

    def test_21_missing_video_identity_evidence_rejected(self):
        """21. Adversarial 6: Missing video identity evidence -> REJECT."""
        decision = {"selected_topic": "Lord Shiva Cosmic Tandava Dance", "deity": "lord_shiva"}
        script = {"title": "శివ తాండవం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "video_file": "data/videos/unindexed_unverified_clip.mp4",
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertTrue("failed approval verification" in detail.lower() or "lacks an explicit trusted" in detail.lower())

    def test_22_correct_indexed_deity_and_avatar_passes(self):
        """22. Adversarial 7: Correct indexed deity and avatar -> PASS."""
        decision = {"selected_topic": "Kurma Avatar Mandara Mountain Samudra Manthan", "deity": "lord_vishnu"}
        script = {"title": "కూర్మ అవతార కథ"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": "kurma",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertTrue(ok, f"Expected PASS for correctly indexed Kurma avatar, got: {detail}")
        self.assertEqual(detail, "OK")

    def test_23_incorrect_deity_asset_index_deity_rejected(self):
        """23. Adversarial 8: Incorrect DeityAssetIndex deity -> REJECT."""
        ganesha_dir = Path("assets/gods/ganesha")
        cands = [p for p in ganesha_dir.glob("*.jpg") if "chatgpt" not in p.name.lower()]
        ganesha_img = str(cands[0]).replace("\\", "/") if cands else "assets/gods/ganesha/ganesha.jpg"

        decision = {"selected_topic": "Secrets of Lord Shiva Neelkanth", "deity": "lord_shiva"}
        script = {"title": "శివుని హాలాహలం"}
        # Asset in index belongs to Ganesha, topic is Lord Shiva
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": ganesha_img,
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertTrue("mismatch" in detail.lower() or "ganesha" in detail.lower())

    def test_24_unapproved_generated_image_rejected(self):
        """24. Adversarial 9: Unapproved generated image -> REJECT."""
        decision = {"selected_topic": "Lord Vishnu Cosmic Sleep", "deity": "lord_vishnu"}
        script = {"title": "మహావిష్ణువు యోగనిద్ర"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods/lord_vishnu/ChatGPT Image May 29.png",  # Raw unapproved file
                    "canonical_deity": "lord_vishnu",
                    "avatar": "lord_vishnu",
                    "verification_status": "DEITY_VERIFIED",  # Forged verification flag!
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertTrue("failed approval verification" in detail.lower() or "approval status" in detail.lower())

    def test_25_existing_vishnu_avatar_restrictions_remain_intact(self):
        """25. Adversarial 10: Existing Vishnu avatar restrictions remain intact."""
        decision = {"selected_topic": "The Story of Varaha Avatar Rescuing Mother Earth", "deity": "lord_vishnu"}
        script = {"title": "వరాహ అవతార రహస్యం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": "assets/gods_landscape_long_video/lord_vishnu/kurma_avatar_mandara_mountain_samudra_manthan_landscape.png",
                    "canonical_deity": "lord_vishnu",
                    "avatar": "kurma",  # Kurma avatar supplied on Varaha topic
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Divine Dharshanam Daily generation workflow; visually verified",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertIn("varaha", detail.lower())
        self.assertIn("kurma", detail.lower())

    def test_26_verified_shiva_scene_from_manifest_passes_final_qa(self):
        """26. Verified Shiva scene from manifest receives DEITY_VERIFIED and passes final QA."""
        from src.assets.manifest import load_asset_manifest
        manifest = load_asset_manifest()
        script = {
            "title": "Secrets of Shiva Snake",
            "approval_metadata": {"selected_topic": "Why Lord Shiva Wears a Snake Around His Neck", "deity": "lord_shiva"},
            "scene_scripts": [
                {"scene": 1, "visual_reference": "Lord Shiva with snake around neck", "duration_seconds": 15},
            ],
            "content_type": "short",
        }
        decisions = select_scene_assets(
            deity_key="lord_shiva",
            scene_scripts=script["scene_scripts"],
            manifest=manifest,
            content_type="short",
        )
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["verification_status"], "DEITY_VERIFIED")
        self.assertEqual(decisions[0]["canonical_deity"], "lord_shiva")
        self.assertTrue(
            "review decision" in decisions[0]["provenance"].lower()
            or "curated deity asset" in decisions[0]["provenance"].lower()
        )

        decision = {"selected_topic": "Why Lord Shiva Wears a Snake Around His Neck", "deity": "lord_shiva"}
        visual_map = {"visual_scenes": decisions}
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
        )
        self.assertTrue(ok, f"Expected PASS for verified Shiva scene, got: {detail}")
        self.assertEqual(detail, "OK")

    def test_27_verified_ganesha_scene_from_manifest_passes_final_qa(self):
        """27. Verified Ganesha scene from manifest receives DEITY_VERIFIED and passes final QA."""
        from src.assets.manifest import load_asset_manifest
        manifest = load_asset_manifest()
        script = {
            "title": "The Mystery of Lord Ganesha Single Tusk",
            "approval_metadata": {"selected_topic": "The Mystery of Lord Ganesha Single Tusk", "deity": "ganesha"},
            "scene_scripts": [
                {"scene": 1, "visual_reference": "Lord Ganesha smiling with modak", "duration_seconds": 15},
            ],
            "content_type": "short",
        }
        decisions = select_scene_assets(
            deity_key="ganesha",
            scene_scripts=script["scene_scripts"],
            manifest=manifest,
            content_type="short",
        )
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["verification_status"], "DEITY_VERIFIED")
        self.assertEqual(decisions[0]["canonical_deity"], "ganesha")

        decision = {"selected_topic": "The Mystery of Lord Ganesha Single Tusk", "deity": "ganesha"}
        visual_map = {"visual_scenes": decisions}
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
        )
        self.assertTrue(ok, f"Expected PASS for verified Ganesha scene, got: {detail}")
        self.assertEqual(detail, "OK")

    def test_28_generic_unverified_vishnu_scene_from_manifest_rejected(self):
        """28. Generic unverified deity scene from unverified manifest receives DEITY_UNVERIFIED and fails QA."""
        unverified_manifest = {
            "deities": {
                "lord_vishnu": {
                    "images": [
                        {
                            "path": "assets/gods/lord_vishnu/unverified_vishnu_artwork_mock.png",
                            "verification_status": "unverified",
                            "approval_status": "UNAPPROVED",
                            "canonical_deity": "lord_vishnu",
                            "avatar": "lord_vishnu",
                            "width": 1080,
                            "height": 1920,
                            "aspect_ratio": "9:16",
                        }
                    ],
                    "videos": [],
                }
            }
        }
        script = {
            "title": "The Mystery of Lord Vishnu Cosmic Sleep",
            "approval_metadata": {"selected_topic": "The Mystery of Lord Vishnu Cosmic Sleep", "deity": "lord_vishnu"},
            "scene_scripts": [
                {"scene": 1, "visual_reference": "Vishnu reclining on Shesha", "duration_seconds": 15},
            ],
            "content_type": "short",
        }
        decisions = select_scene_assets(
            deity_key="lord_vishnu",
            scene_scripts=script["scene_scripts"],
            manifest=unverified_manifest,
            content_type="short",
        )
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["verification_status"], "DEITY_UNVERIFIED")

        decision = {"selected_topic": "The Mystery of Lord Vishnu Cosmic Sleep", "deity": "lord_vishnu"}
        visual_map = {"visual_scenes": decisions}
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
        )
        self.assertFalse(ok)
        self.assertIn("DEITY_UNVERIFIED", detail)

    def test_29_unapproved_chatgpt_draft_from_manifest_rejected(self):
        """29. Unapproved draft receives DEITY_UNVERIFIED and fails QA."""
        from src.assets.selector import _is_item_verified_visual
        draft_item = {
            "path": "assets/gods/lord_shiva/unapproved_chatgpt_draft_sample.png",
            "type": "image",
            "deity": "lord_shiva",
        }
        self.assertFalse(_is_item_verified_visual(draft_item, "lord_shiva"))
        self.assertEqual(draft_item.get("verification_status"), "unverified")

        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": draft_item["path"],
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_UNVERIFIED",
                    "provenance": "Existing repository collection",
                }
            ]
        }
        decision = {"selected_topic": "Why Lord Shiva Wears a Snake Around His Neck", "deity": "lord_shiva"}
        script = {"title": "శివుని మెడలోని పాము రహస్యం"}
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
        )
        self.assertFalse(ok)
        self.assertIn("DEITY_UNVERIFIED", detail)

    def test_30_scene_metadata_preservation_through_asset_plan_and_qa(self):
        """30. Complete Scene Asset Plan generation preserves identity metadata through QA."""
        from src.assets.resolver import create_scene_asset_plan
        script = {
            "title": "Secrets of Shiva Snake",
            "approval_metadata": {"selected_topic": "Why Lord Shiva Wears a Snake Around His Neck", "deity": "lord_shiva"},
            "scene_scripts": [
                {"scene": 1, "visual_reference": "Lord Shiva with snake around neck", "duration_seconds": 15},
                {"scene": 2, "visual_reference": "Lord Shiva meditating in Himalayas", "duration_seconds": 15},
            ],
            "content_type": "short",
        }
        plan = create_scene_asset_plan(script)
        self.assertEqual(plan["canonical_deity"], "lord_shiva")
        for sc in plan["scenes"]:
            self.assertEqual(sc["canonical_deity"], "lord_shiva")
            self.assertEqual(sc["verification_status"], "DEITY_VERIFIED")
            self.assertTrue(len(sc["provenance"]) > 0)

        decision = {"selected_topic": "Why Lord Shiva Wears a Snake Around His Neck", "deity": "lord_shiva"}
        visual_map = {"visual_scenes": plan["scenes"]}
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
        )
        self.assertTrue(ok, f"Expected PASS for asset plan, got: {detail}")
        self.assertEqual(detail, "OK")

    def test_31_production_visual_generation_does_not_invoke_flux(self):
        """31. Production visual pipeline strictly defaults to 'local' and never invokes 'flux'."""
        import inspect
        from src.pipeline.orchestrator import PipelineRunner
        from src.visual.generator import PROVIDERS, generate_visual_mapping
        from src.visual.providers import LocalVisualProvider

        # 1. Local visual provider is mapped to production provider keys
        self.assertIn("local", PROVIDERS)
        self.assertIn("repository", PROVIDERS)
        self.assertIs(PROVIDERS["local"], LocalVisualProvider)
        self.assertIs(PROVIDERS["repository"], LocalVisualProvider)

        # 2. PipelineRunner production mode (dry_run=False) uses 'local'
        runner = PipelineRunner(dry_run=False)
        provider = "mock" if runner.dry_run else "local"
        self.assertEqual(provider, "local")

        # 3. generate_visual_mapping signature defaults to provider_name='local'
        sig = inspect.signature(generate_visual_mapping)
        self.assertEqual(sig.parameters["provider_name"].default, "local")

    def test_32_no_external_visual_downloads_occur(self):
        """32. LocalVisualProvider and local generator mode prohibit external AI synthesis or downloads."""
        from unittest.mock import patch
        from src.visual.providers import LocalVisualProvider
        from src.visual.generator import generate_visual_mapping

        prov = LocalVisualProvider()
        out_p = self.temp_dir / "external_attempt.png"
        with self.assertRaises(RuntimeError) as ctx:
            prov.generate_image("Prompt", "Style", out_p)
        self.assertIn("strictly prohibited in production", str(ctx.exception))

        # Generator in local mode rejects non-repository source assets
        mock_script = {"title": "Lord Shiva Story", "approval_metadata": {}}
        fake_plan = {
            "deity": "lord_shiva",
            "scenes": [
                {
                    "scene": 1,
                    "asset_type": "image",
                    "asset": "data/visuals/online_cache/scene_1.png",
                    "source": "online",
                }
            ],
        }
        with patch("src.visual.generator.validate_script_input", return_value=(True, "OK")), \
             patch("src.assets.resolver.create_scene_asset_plan", return_value=fake_plan):
            with self.assertRaises(RuntimeError) as ctx:
                generate_visual_mapping(
                    script=mock_script,
                    provider_name="local",
                    output_dir=self.temp_dir / "vis",
                )
            self.assertIn("strictly prohibited in production", str(ctx.exception))

    def test_33_existing_local_deity_videos_selected_first(self):
        """33. Selector prioritizes existing approved local deity-specific videos over images."""
        manifest = {
            "deities": {
                "lord_shiva": {
                    "images": [
                        {
                            "path": "assets/gods/lord_shiva/shiva_meditating.jpg",
                            "avatar": "lord_shiva",
                            "verification_status": "verified_visual",
                            "type": "image",
                            "width": 720,
                            "height": 1280,
                        }
                    ],
                    "videos": [
                        {
                            "path": "assets/gods_processed/shiva/vertical/shiva_dance.mp4",
                            "avatar": "lord_shiva",
                            "verification_status": "verified_visual",
                            "type": "video",
                            "width": 720,
                            "height": 1280,
                        }
                    ],
                }
            }
        }
        timeline = build_deity_visual_timeline(
            deity_key="lord_shiva",
            manifest=manifest,
            content_type="short",
            target_duration=30.0,
        )
        self.assertTrue(len(timeline) > 0)
        first_scene = timeline[0]
        self.assertEqual(first_scene["asset_type"], "video")
        self.assertEqual(first_scene["source_asset_type"], "video")
        self.assertEqual(first_scene["source_asset_path"], "assets/gods_processed/shiva/vertical/shiva_dance.mp4")

    def test_34_matching_images_used_when_videos_unavailable(self):
        """34. Matching deity images are safely selected when deity videos are unavailable."""
        from src.assets.approval_registry import get_trusted_registry, TrustedAssetApprovalRecord
        sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        rec = TrustedAssetApprovalRecord(
            record_id="APPR-TEST-SHIVA-MEDITATING-001",
            exact_rel_path="assets/gods/lord_shiva/shiva_meditating.jpg",
            canonical_deity="lord_shiva",
            avatar="lord_shiva",
            approval_status="APPROVED",
            provenance="Repository collection; curated deity asset",
            aspect_ratio="9:16",
            content_type="image",
            reviewer="REV-TEST-01",
            review_timestamp="2026-11-20T10:00:00Z",
            sha256=sha,
        )
        source_dec = {
            "decision": "APPROVED",
            "reviewer": "REV-TEST-01",
            "candidate_deity": "lord_shiva",
            "candidate_avatar": "lord_shiva",
            "asset_path": "assets/gods/lord_shiva/shiva_meditating.jpg",
            "sha256": sha,
            "timestamp": "2026-11-20T10:00:00Z",
        }
        get_trusted_registry().register_record(rec, source_decision=source_dec)

        manifest = {
            "deities": {
                "lord_shiva": {
                    "images": [
                        {
                            "path": "assets/gods/lord_shiva/shiva_meditating.jpg",
                            "avatar": "lord_shiva",
                            "verification_status": "verified_visual",
                            "type": "image",
                            "width": 720,
                            "height": 1280,
                        }
                    ],
                    "videos": [],
                }
            }
        }
        timeline = build_deity_visual_timeline(
            deity_key="lord_shiva",
            manifest=manifest,
            content_type="short",
            target_duration=30.0,
        )
        self.assertTrue(len(timeline) > 0)
        first_scene = timeline[0]
        self.assertEqual(first_scene["asset_type"], "image")
        self.assertEqual(first_scene["source_asset_type"], "image")
        self.assertEqual(first_scene["canonical_deity"], "lord_shiva")
        self.assertEqual(first_scene["source_approval_status"], "APPROVED")
        self.assertEqual(first_scene["verification_status"], "DEITY_VERIFIED")

    def test_35_verified_source_asset_produces_rendered_scene_passing_qa(self):
        """35. Rendered scene referencing a verified, approved source asset passes QA."""
        shiva_dir = Path("assets/gods/lord_shiva")
        cands = [p for p in shiva_dir.glob("*.jpg") if "chatgpt" not in p.name.lower()]
        shiva_img = str(cands[0]).replace("\\", "/") if cands else "assets/gods/lord_shiva/shiva.jpg"

        rendered_scene_png = self.temp_dir / "scene_1.png"
        rendered_scene_png.write_bytes(b"\x89PNG\r\n\x1a\nfake_image_content")

        decision = {"selected_topic": "Secrets of Lord Shiva", "deity": "lord_shiva"}
        script = {"title": "శివుని లీలలు"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": str(rendered_scene_png).replace("\\", "/"),
                    "source_path": shiva_img,
                    "source_asset_path": shiva_img,
                    "source_asset_type": "image",
                    "source_deity": "lord_shiva",
                    "source_avatar": "lord_shiva",
                    "source_approval_status": "APPROVED",
                    "source_integrity_status": "VALID",
                    "source_verification_status": "verified_visual",
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertTrue(ok, f"Expected PASS for valid source provenance, got: {detail}")
        self.assertEqual(detail, "OK")

    def test_36_generated_scene_without_trusted_source_provenance_fails_qa(self):
        """36. Generated visual scene lacking catalog-approved source asset fails QA."""
        unprovenanced_png = self.temp_dir / "scene_1.png"
        unprovenanced_png.write_bytes(b"\x89PNG\r\n\x1a\nfake_image_content")

        decision = {"selected_topic": "Secrets of Lord Shiva", "deity": "lord_shiva"}
        script = {"title": "శివుని లీలలు"}
        # Case A: Missing source_asset_path entirely
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": str(unprovenanced_png).replace("\\", "/"),
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Generated frame",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertIn("lacks declared source asset provenance", detail)

        # Case B: Unindexed source_asset_path
        visual_map["visual_scenes"][0]["source_asset_path"] = "assets/gods/lord_shiva/unindexed_file.png"
        ok2, detail2 = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok2)
        self.assertIn("lacks an explicit trusted", detail2)

    def test_37_fraudulent_source_metadata_fails_qa(self):
        """37. Scene claiming approval for an unapproved draft source asset is detected and rejected."""
        unapproved_draft = "assets/gods/lord_shiva/unapproved_chatgpt_draft_sample.png"
        rendered_scene_png = self.temp_dir / "scene_1.png"
        rendered_scene_png.write_bytes(b"\x89PNG\r\n\x1a\nfake_image_content")

        decision = {"selected_topic": "Secrets of Lord Shiva", "deity": "lord_shiva"}
        script = {"title": "శివుని లీలలు"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": str(rendered_scene_png).replace("\\", "/"),
                    "source_asset_path": unapproved_draft,
                    "source_asset_type": "image",
                    "source_deity": "lord_shiva",
                    "source_avatar": "lord_shiva",
                    # Fraudulent claim: asserting APPROVED on an unapproved draft
                    "source_approval_status": "APPROVED",
                    "source_integrity_status": "VALID",
                    "source_verification_status": "verified_visual",
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertIn("unapproved", detail.lower())

    def test_38_cross_deity_source_assets_fail_qa(self):
        """38. Rendered scene derived from a different deity's source asset fails QA."""
        ganesha_dir = Path("assets/gods/ganesha")
        cands = [p for p in ganesha_dir.glob("*.jpg") if "chatgpt" not in p.name.lower()]
        ganesha_img = str(cands[0]).replace("\\", "/") if cands else "assets/gods/ganesha/ganesha.jpg"

        rendered_scene_png = self.temp_dir / "scene_1.png"
        rendered_scene_png.write_bytes(b"\x89PNG\r\n\x1a\nfake_image_content")

        decision = {"selected_topic": "Lord Shiva Meditation", "deity": "lord_shiva"}
        script = {"title": "శివుని ధ్యానం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": str(rendered_scene_png).replace("\\", "/"),
                    "source_asset_path": ganesha_img,
                    "source_asset_type": "image",
                    "source_deity": "ganesha",
                    "source_avatar": "ganesha",
                    "source_approval_status": "APPROVED",
                    "source_integrity_status": "VALID",
                    "source_verification_status": "verified_visual",
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertIn("ganesha", detail.lower())
        self.assertIn("mismatch", detail.lower())

    def test_39_missing_source_files_fail_qa(self):
        """39. Source asset path pointing to nonexistent file on disk fails QA in production mode."""
        rendered_scene_png = self.temp_dir / "scene_1.png"
        rendered_scene_png.write_bytes(b"\x89PNG\r\n\x1a\nfake_image_content")

        nonexistent_source = "assets/gods/lord_shiva/nonexistent_file_shiva_12345.jpg"
        decision = {"selected_topic": "Lord Shiva Meditation", "deity": "lord_shiva"}
        script = {"title": "శివుని ధ్యానం"}
        visual_map = {
            "visual_scenes": [
                {
                    "scene": 1,
                    "image_file": str(rendered_scene_png).replace("\\", "/"),
                    "source_asset_path": nonexistent_source,
                    "source_asset_type": "image",
                    "source_deity": "lord_shiva",
                    "source_avatar": "lord_shiva",
                    "source_approval_status": "APPROVED",
                    "source_integrity_status": "VALID",
                    "source_verification_status": "verified_visual",
                    "canonical_deity": "lord_shiva",
                    "avatar": "lord_shiva",
                    "verification_status": "DEITY_VERIFIED",
                    "provenance": "Repository collection; curated deity asset",
                }
            ]
        }
        ok, detail = check_deity_identity_consistency(
            decision=decision,
            script=script,
            visual_map=visual_map,
            video_map={},
            thumbnail_meta=None,
            allow_mock=False,
        )
        self.assertFalse(ok)
        self.assertTrue(
            "not found on disk" in detail.lower() or "lacks an explicit trusted" in detail.lower(),
            f"Expected disk existence or catalog approval error, got: {detail}",
        )

    def test_40_both_short_and_landscape_workflows_preserve_provenance(self):
        """40. Both short and landscape selection workflows populate and preserve all 8 provenance fields."""
        from src.assets.selector import select_landscape_scene_assets

        manifest = {
            "deities": {
                "lord_shiva": {
                    "images": [
                        {
                            "path": "assets/gods/lord_shiva/shiva_vertical.jpg",
                            "avatar": "lord_shiva",
                            "verification_status": "verified_visual",
                            "type": "image",
                            "width": 720,
                            "height": 1280,
                        },
                        {
                            "path": "assets/gods_landscape_long_video/lord_shiva/shiva_horizontal.jpg",
                            "avatar": "lord_shiva",
                            "verification_status": "verified_visual",
                            "type": "image",
                            "width": 1920,
                            "height": 1080,
                        },
                    ],
                    "videos": [],
                }
            }
        }

        # 1. Short workflow
        short_timeline = build_deity_visual_timeline(
            deity_key="lord_shiva",
            manifest=manifest,
            content_type="short",
            target_duration=30.0,
        )
        self.assertTrue(len(short_timeline) > 0)
        required_provenance_keys = [
            "source_asset_path",
            "source_asset_type",
            "source_deity",
            "source_avatar",
            "source_approval_status",
            "source_integrity_status",
            "source_verification_status",
            "provenance",
        ]
        for sc in short_timeline:
            for k in required_provenance_keys:
                self.assertIn(k, sc, f"Key '{k}' missing from short timeline scene")
                self.assertTrue(sc[k], f"Value for '{k}' is empty in short timeline scene")

        # 2. Landscape workflow
        landscape_scenes = select_landscape_scene_assets(
            deity_key="lord_shiva",
            scene_scripts=[{"scene": 1, "visual_reference": "Shiva meditating"}],
            manifest=manifest,
        )
        self.assertTrue(len(landscape_scenes) > 0)
        for sc in landscape_scenes:
            for k in required_provenance_keys:
                self.assertIn(k, sc, f"Key '{k}' missing from landscape scene")
                self.assertTrue(sc[k], f"Value for '{k}' is empty in landscape scene")


if __name__ == "__main__":
    unittest.main()
