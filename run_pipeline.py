"""
run_pipeline.py — Divine Dharshanam Daily Pipeline Orchestrator CLI (Phase 2I)
Runs the entire creation cycle: Research -> Decision -> Content -> Script -> Voice -> Visuals -> Video -> Thumbnail.

Usage:
  python run_pipeline.py                                # run full pipeline
  python run_pipeline.py --dry-run                      # run pipeline in offline dry-run mode
  python run_pipeline.py --resume <pipeline_id>         # resume a failed pipeline run
  python run_pipeline.py --resume <id> --dry-run        # resume a failed run in dry-run mode
"""

import sys
import os
import io
from pathlib import Path

# Force UTF-8 stdout/stderr on Windows
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

sys.path.insert(0, os.getcwd())

from src.pipeline.state import PipelineState
from src.pipeline.orchestrator import PipelineRunner
from src.pipeline.logger import PipelineLogger


def main():
    resume_id = None
    dry_run = False
    render_only = False
    content_type = "short"
    format_type = "narrated"
    experiment_tag = None
    language_code = os.environ.get("LANGUAGE_CODE", "te-IN")

    # ── CLI parsing ───────────────────────────────────────────────────────────
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--resume" and i + 1 < len(args):
            resume_id = args[i + 1]
            i += 2
        elif args[i] == "--dry-run":
            dry_run = True
            i += 1
        elif args[i] == "--render-only":
            render_only = True
            i += 1
        elif args[i] in ("--language", "-l") and i + 1 < len(args):
            language_code = args[i + 1].strip()
            if language_code != "te-IN":
                print(f"❌ Invalid language: '{language_code}'. Production pipeline supports Telugu ('te-IN') only.", file=sys.stderr)
                sys.exit(1)
            i += 2
        elif args[i] == "--content-type" and i + 1 < len(args):
            content_type = args[i + 1].lower().strip()
            if content_type not in ("short", "long"):
                print(f"❌ Invalid content-type: '{args[i+1]}'. Must be 'short' or 'long'", file=sys.stderr)
                sys.exit(1)
            i += 2
        elif args[i] == "--format" and i + 1 < len(args):
            format_type = args[i + 1].lower().strip()
            if format_type not in ("narrated", "old"):
                print(f"❌ Invalid format: '{args[i+1]}'. Must be 'narrated' or 'old'", file=sys.stderr)
                sys.exit(1)
            i += 2
        elif args[i] == "--experiment-tag" and i + 1 < len(args):
            experiment_tag = args[i + 1].strip()
            i += 2
        else:
            print(f"❌ Unknown argument: {args[i]}", file=sys.stderr)
            print("Usage: python run_pipeline.py [--language te-IN] [--content-type short|long] [--format narrated|old] [--experiment-tag TAG] [--resume PIPELINE_ID] [--dry-run] [--render-only]", file=sys.stderr)
            sys.exit(1)

    if dry_run and render_only:
        print("❌ Cannot combine --dry-run (mock providers) with --render-only (real media providers). Choose one.", file=sys.stderr)
        sys.exit(1)

    if render_only:
        if language_code != "te-IN":
            print(f"❌ Render-only mode strictly requires Telugu ('te-IN'). Received: '{language_code}'", file=sys.stderr)
            sys.exit(1)
        if content_type != "short":
            print(f"❌ Render-only mode strictly requires content_type='short'. Received: '{content_type}'", file=sys.stderr)
            sys.exit(1)
        if format_type != "narrated":
            print(f"❌ Render-only mode strictly requires format='narrated'. Received: '{format_type}'", file=sys.stderr)
            sys.exit(1)
        # Enforce fail-closed safety flags in the environment
        os.environ["RENDER_ONLY"] = "true"
        os.environ["YOUTUBE_PUBLISH_AUTHORIZED"] = "false"
        os.environ["YOUTUBE_PUBLISH"] = "false"

    if language_code != "te-IN":
        print(f"❌ Production pipeline supports Telugu ('te-IN') only. Received: '{language_code}'", file=sys.stderr)
        sys.exit(1)

    # ── Initialize State ──────────────────────────────────────────────────────
    try:
        if resume_id:
            PipelineLogger.info(f"Loading state file for resumption of: {resume_id}...")
            state = PipelineState.load(resume_id)
            format_type = getattr(state, "format", format_type)
            language_code = getattr(state, "language_code", language_code)
            render_only = getattr(state, "render_only", render_only)
            if experiment_tag:
                state.experiment_tag = experiment_tag
            PipelineLogger.info(f"Resuming from current stage: {state.current_stage}")
        else:
            state = PipelineState(
                format=format_type,
                experiment_tag=experiment_tag,
                language_code=language_code,
                render_only=render_only,
            )
            mode_str = "RENDER_ONLY" if render_only else ("DRY_RUN" if dry_run else "PRODUCTION")
            PipelineLogger.info(f"Initialized new pipeline run: {state.pipeline_id} ({language_code}, {content_type.upper()}, {format_type.upper()}, {mode_str})")
    except FileNotFoundError as e:
        PipelineLogger.error(str(e))
        sys.exit(1)

    # ── Execute Orchestrator ──────────────────────────────────────────────────
    publish_requested = (
        (not render_only)
        and (not dry_run)
        and os.environ.get("YOUTUBE_PUBLISH", "").strip().lower() in ("true", "1", "yes")
    )
    try:
        runner = PipelineRunner(
            state=state,
            dry_run=dry_run,
            content_type=content_type,
            format=format_type,
            experiment_tag=experiment_tag,
            language_code=language_code,
            render_only=render_only,
        )
        runner.execute_pipeline()
        if publish_requested:
            PipelineLogger.success("PIPELINE_OUTCOME=PUBLISHED")
        elif render_only:
            PipelineLogger.success("PIPELINE_OUTCOME=RENDERED_ONLY")
        elif dry_run:
            PipelineLogger.success("PIPELINE_OUTCOME=DRY_RUN_VALIDATED")
        else:
            PipelineLogger.success("PIPELINE_OUTCOME=COMPLETED_NO_PUBLISH")
    except ValueError as e:
        if "no research candidate passed production safety gates" in str(e):
            if publish_requested:
                PipelineLogger.error(f"PIPELINE_OUTCOME=FAILED | Publishing was requested, but pipeline halted before upload: {e}")
                sys.exit(1)
            PipelineLogger.info(f"PIPELINE_OUTCOME=SKIPPED_FAIL_CLOSED | Safe fail-closed completion (no publish requested): {e}")
            sys.exit(0)
        PipelineLogger.error(f"PIPELINE_OUTCOME=FAILED | Pipeline run stopped with error: {e}")
        sys.exit(1)
    except Exception as e:
        PipelineLogger.error(f"PIPELINE_OUTCOME=FAILED | Pipeline run stopped with error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
