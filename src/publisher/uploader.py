# src/publisher/uploader.py
# Phase 2K — YouTube Publisher: Upload Orchestrator
#
# Wraps the existing youtube_uploader.upload_to_youtube() and adds:
#   - Thumbnail upload (videos.setThumbnail)
#   - Publishing manifest written to data/publishing/
#   - Default publishing privacy (configurable via REQUIRED_PRIVACY)
#   - No credential logging at any point
#
# IMPORTANT: This module NEVER stores, prints, or logs OAuth credentials,
# access tokens, refresh tokens, or client secrets.

from __future__ import annotations

import json
import os
import sys

# Windows-safe: reconfigure stdout/stderr to UTF-8 so that youtube_uploader's
# emoji print() calls don't crash on CP1252 consoles.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Production uploads default to private; an explicitly configured privacy
# status may still be selected through YOUTUBE_PRIVACY_STATUS.
REQUIRED_PRIVACY = "private"


class PublishError(RuntimeError):
    """Raised when a YouTube upload or thumbnail set operation fails."""


# ────────────────────────────────────────────────────────────────��[...]
# Thumbnail upload
# ────────────────────────────────────────────────────────────────��[...]

def upload_thumbnail(creds: Any, video_id: str, thumbnail_file: str | Path) -> bool:
    """
    Set the custom thumbnail for an already-uploaded video.

    Returns True on success, False if thumbnail is unavailable (non-fatal).
    Raises PublishError on API failure.

    Never logs credential values.
    """
    if os.environ.get("RENDER_ONLY", "").strip().lower() in ("true", "1", "yes"):
        raise PublishError("CRITICAL SAFETY VIOLATION: upload_thumbnail() invoked in RENDER_ONLY mode! Upload is blocked.")

    from .safety import validate_production_environment
    is_env_ok, env_err = validate_production_environment(allow_dry_run=False)
    if not is_env_ok:
        raise PublishError(f"CRITICAL SAFETY VIOLATION: upload_thumbnail() denied by production safety gate: {env_err}")

    tf = Path(thumbnail_file)
    if not tf.exists() or tf.stat().st_size == 0:
        print(
            f"  [WARNING] Thumbnail file missing or empty: {tf} — skipping.",
            file=sys.stderr,
        )
        return False

    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        youtube  = build("youtube", "v3", credentials=creds)
        mimetype = "image/png" if tf.suffix.lower() == ".png" else "image/jpeg"
        media    = MediaFileUpload(str(tf), mimetype=mimetype)

        youtube.thumbnails().set(
            videoId=video_id,
            media_body=media,
        ).execute()

        print(f"  Thumbnail uploaded: {tf.name}")
        return True

    except Exception as exc:
        raise PublishError(f"Thumbnail upload failed: {exc}") from exc


# ────────────────────────────────────────────────────────────────��[...]
# Main publisher
# ────────────────────────────────────────────────────────────────��[...]

def publish_video(
    creds: Any,
    video_file: str | Path,
    title: str,
    description: str,
    tags: list[str],
    category_id: str,
    thumbnail_file: str | Path | None,
    qa: dict,
    output_dir: str | Path = "data/publishing",
) -> dict:
    """
    Upload the video to YouTube (default privacy is set by REQUIRED_PRIVACY), optionally set the thumbnail,
    and write a publishing manifest.

    Parameters
    ----------
    creds:
        Google OAuth credentials object (never logged).
    video_file:
        Path to the validated MP4 file.
    title, description, tags, category_id:
        YouTube metadata.
    thumbnail_file:
        Path to the thumbnail image (PNG/JPEG).  May be None or missing.
    qa:
        The complete Final QA result dict (for provenance in manifest).
    output_dir:
        Where to write publish_YYYYMMDD_HHMMSS.json.

    Returns
    -------
    dict — the publishing manifest (without credential values).
    """
    if os.environ.get("RENDER_ONLY", "").strip().lower() in ("true", "1", "yes"):
        raise PublishError("CRITICAL SAFETY VIOLATION: publish_video() invoked in RENDER_ONLY mode! Live YouTube upload is forbidden.")

    from .safety import validate_production_environment
    is_env_ok, env_err = validate_production_environment(allow_dry_run=False)
    if not is_env_ok:
        raise PublishError(f"CRITICAL SAFETY VIOLATION: publish_video() denied by production safety gate: {env_err}")

    import youtube_uploader as _yt_uploader

    from .safety import verify_video_with_ffprobe, PublisherSafetyError

    if creds is None:
        raise PublishError("Publishing blocked: Missing OAuth credentials.")

    vp = Path(video_file)
    ct = qa.get("content_type", "short")
    lang = (qa.get("language_code") or qa.get("language") or "te-IN").strip()
    if lang != "te-IN":
        raise PublishError(f"Publishing blocked: Only Telugu ('te-IN') publishing is permitted. Attempted: '{lang}'")

    try:
        verify_video_with_ffprobe(vp, content_type=ct)
    except PublisherSafetyError as exc:
        raise PublishError(f"Pre-upload ffprobe validation failed for {vp.name}: {exc}") from exc

    # Pre-upload quota recheck immediately before upload
    from .quota import check_publishing_quota, record_successful_publish
    is_temp_run = "tmp" in str(output_dir).lower() or "temp" in str(output_dir).lower() or "tmp" in str(vp).lower() or "temp" in str(vp).lower()
    history_file = Path("data/publishing_history.json") if not is_temp_run else Path(output_dir) / "publishing_history.json"
    ok_quota, quota_err = check_publishing_quota(
        content_type=ct,
        language_code=lang,
        history_file=history_file,
    )
    if not ok_quota:
        raise PublishError(f"Pre-upload quota rejection: {quota_err}")

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    upload_privacy = os.environ.get("YOUTUBE_PRIVACY_STATUS", REQUIRED_PRIVACY).strip().lower()
    if upload_privacy not in ("public", "unlisted", "private"):
        upload_privacy = REQUIRED_PRIVACY

    # ── Step 1: Upload video ────────────────────────────────────────────────
    # Privacy is set by upload_privacy (defaults to REQUIRED_PRIVACY = 'private').
    print(f"  Uploading to YouTube [{upload_privacy.upper()}]...")
    print(f"  File:  {vp.name} ({vp.stat().st_size / 1024 / 1024:.2f} MB)")
    print(f"  Title: {title[:80]}")

    try:
        video_id = _yt_uploader.upload_to_youtube(
            creds                  = creds,
            video_path             = vp,
            title                  = title,
            description            = description,
            tags                   = tags,
            privacy_status         = upload_privacy,
            category_id            = category_id,
            default_language       = "te",
            default_audio_language = "te",
        )
    except Exception as exc:
        detail = str(exc)
        resp = getattr(exc, "resp", None)
        status = getattr(resp, "status", None) if resp is not None else None
        raw_content = getattr(exc, "content", None)
        reason = ""
        if raw_content:
            try:
                err_json = json.loads(raw_content.decode("utf-8", errors="replace") if isinstance(raw_content, (bytes, bytearray)) else str(raw_content))
                errors_list = err_json.get("error", {}).get("errors", [])
                if errors_list and isinstance(errors_list, list):
                    reason = errors_list[0].get("reason", "")
            except Exception:
                pass
        prefix = f"YouTube video upload failed"
        if status or reason:
            meta_parts = [p for p in (f"status={status}" if status else "", f"reason={reason}" if reason else "") if p]
            prefix = f"YouTube video upload failed ({', '.join(meta_parts)})"
        raise PublishError(f"{prefix}: {detail}") from exc

    if not video_id:
        raise PublishError("YouTube API returned empty video ID")

    youtube_url = f"https://www.youtube.com/watch?v={video_id}"
    print(f"  Video ID : {video_id}")
    print(f"  URL      : {youtube_url}")

    # ── Step 2: Upload thumbnail ────────────────────────────────────────────
    thumbnail_uploaded = False
    thumbnail_error    = ""
    if thumbnail_file:
        try:
            thumbnail_uploaded = upload_thumbnail(creds, video_id, thumbnail_file)
        except PublishError as exc:
            # Thumbnail failure is non-fatal — video is already uploaded
            thumbnail_error = str(exc)
            print(f"  [WARNING] {thumbnail_error}", file=sys.stderr)

    # ── Step 3: Build manifest ──────────────────────────────────────────────
    # IMPORTANT: NO credential values are included in the manifest.
    arts = qa.get("artifacts", {})
    ct = qa.get("content_type", "short")
    manifest = {
        "video_id":           video_id,
        "youtube_url":        youtube_url,
        "selected_topic":     qa.get("selected_topic", ""),
        "privacy_status":     upload_privacy,
        "upload_timestamp":   ts,
        "thumbnail_uploaded": thumbnail_uploaded,
        "thumbnail_error":    thumbnail_error,
        "success":            True,
        "approval_metadata":  qa.get("approval_metadata", {}),
        # ── Content format metadata ────────────────────────────────────────────
        "content_type":       ct,
        "experiment_tag":     qa.get("experiment_tag", ""),
        "aspect_ratio":       qa.get("aspect_ratio", ""),
        "resolution":         qa.get("resolution", ""),
        "duration_seconds":   qa.get("video_validation", {}).get("duration_seconds"),
        "source_artifacts": {
            "decision":       arts.get("decision",       ""),
            "content_brief":  arts.get("content_brief",  ""),
            "script":         arts.get("script",         ""),
            "audio":          arts.get("audio",          ""),
            "visual":         arts.get("visual",         ""),
            "video":          arts.get("video",          ""),
            "thumbnail":      arts.get("thumbnail",      ""),
        },
        "video_file":         str(vp),
        "thumbnail_file":     str(thumbnail_file) if thumbnail_file else "",
        "title":              title,
        "tags":               tags,
        "category_id":        category_id,
        # Deliberately excluded: credentials, tokens, client secrets
    }

    # ── Step 4: Save manifest ───────────────────────────────────────────────
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / f"publish_{ts}.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"  Manifest : {manifest_path}")

    # ── Step 5: Append to persistent history file (production runs only) ───
    if not is_temp_run:
        try:
            record_successful_publish(
                video_id         = video_id,
                title            = title,
                content_type     = ct,
                language_code    = lang,
                topic            = qa.get("selected_topic", ""),
                aspect_ratio     = qa.get("aspect_ratio", ""),
                resolution       = qa.get("resolution", ""),
                duration_seconds = qa.get("video_validation", {}).get("duration_seconds"),
                video_file_name  = vp.name,
                experiment_tag   = qa.get("experiment_tag", ""),
                history_file     = history_file,
            )
        except Exception as exc:
            print(f"  [WARNING] Failed to record to persistent history: {exc}", file=sys.stderr)

    manifest["_manifest_path"] = str(manifest_path)
    return manifest
