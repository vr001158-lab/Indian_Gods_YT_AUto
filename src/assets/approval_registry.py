# src/assets/approval_registry.py
# Explicit Trusted Asset-Level Approval Registry
#
# Mandatory Security Invariants:
#   1. Files under deity folders must default to UNVERIFIED.
#   2. Landscape assets must default to UNVERIFIED.
#   3. Processed videos must default to UNVERIFIED.
#   4. Filenames must never establish approval.
#   5. Folder names must never establish approval.
#   6. Generated or loaded manifests must never establish approval by themselves.
#   7. Inferred deity identity must never establish approval.
#   8. Missing, ambiguous, or malformed approval metadata must fail closed.
#   9. Images and videos must follow the same approval policy.
#   10. An asset approved for one deity must never be accepted for another deity.
#   11. No filename-stem-only matching. Exact normalized repository-relative paths only.
#   12. Path traversal (e.g., '..') and ambiguous duplicate paths are strictly rejected.

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional


@dataclass(frozen=True)
class TrustedAssetApprovalRecord:
    """
    Explicit, auditable record establishing approval for a specific repository asset.
    Binds exact repository path, canonical deity, approval status, reviewer identity, provenance, and SHA256.
    """
    record_id: str                      # Unique approval identifier, e.g. "APPR-VISHNU-KURMA-001"
    exact_rel_path: str                 # Exact normalized relative path from repo root
    canonical_deity: str                # Canonical deity identity (e.g. "lord_vishnu")
    approval_status: str                # Must be strictly "APPROVED"
    provenance: str                     # Auditable provenance source description
    reviewer: Optional[str] = None      # Verifiable human reviewer identity (e.g. "REV-HUMAN-01")
    review_timestamp: Optional[str] = None  # Verifiable human review timestamp (ISO format)
    co_depicted_deities: tuple[str, ...] = ()  # Co-depicted deities for composite artwork
    allow_solo: bool = True             # False for dual/composite artwork barred from solo scenes
    avatar: Optional[str] = None        # Specific avatar if avatar-specific (e.g. "kurma")
    narrative_event: Optional[str] = None
    scene_description: Optional[str] = None
    aspect_ratio: Optional[str] = None  # "9:16" or "16:9"
    content_type: Optional[str] = None  # "image" or "video"
    sha256: Optional[str] = None        # Cryptographic SHA256 digest of the asset

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["co_depicted_deities"] = list(self.co_depicted_deities)
        return d


def is_retrospective_reviewer(reviewer: Optional[str]) -> bool:
    """
    Returns True if reviewer identity is synthetic or retrospective.
    Retrospective reviewer identities (such as REV-OPERATOR-RETROSPECTIVE-*)
    do not establish trusted human approval and are strictly rejected.
    """
    if not reviewer or not isinstance(reviewer, str):
        return False
    r = reviewer.strip().upper()
    return r.startswith("REV-OPERATOR-RETROSPECTIVE-") or "RETROSPECTIVE" in r


def compute_file_sha256(file_path: str | Path) -> str:
    """Computes SHA-256 hexadecimal digest for a file on disk. Fails closed (empty string) if inaccessible."""
    try:
        p = Path(file_path)
        if not p.is_file():
            return ""
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest().lower()
    except Exception:
        return ""


def normalize_repo_path(raw_path: str | Path) -> str:
    """
    Normalizes a repository asset path to a canonical, relative, forward-slash path.
    Fails closed (returns empty string) on:
      - Empty or non-string/non-path input
      - Path traversal attempts (containing '..' or dangerous sequences)
      - Quarantined paths (containing 'quarantine' segment)
      - Ambiguous paths outside recognized visual roots
    """
    if not raw_path:
        return ""

    p_str = str(raw_path).replace("\\", "/").strip()
    if not p_str:
        return ""

    # Reject path traversal attempts immediately
    parts = p_str.split("/")
    if ".." in parts:
        return ""

    # Reject quarantined paths immediately - quarantined assets can NEVER be approved or normalized
    if "quarantine" in [part.lower() for part in parts]:
        return ""

    # Strip surrounding quotes or whitespace
    p_str = p_str.strip("'\" \t\r\n")

    # Match known visual repository roots:
    for root in (
        "assets/gods_landscape_long_video",
        "assets/gods_processed",
        "assets/gods",
        "assets/incoming",
        "data/render_only",
        "data/visuals",
        "data/thumbnails",
    ):
        idx = p_str.lower().find(root)
        if idx != -1:
            rel = p_str[idx:].strip("/")
            rel_parts = rel.split("/")
            if ".." not in rel_parts:
                return rel

    # If already a clean relative path starting with assets/ or data/
    if p_str.startswith("assets/") or p_str.startswith("data/"):
        rel_parts = p_str.split("/")
        if ".." not in rel_parts:
            return p_str.strip("/")

    return ""


# ──────────────────────────────────────────────────────────────────────────────
# Built-in Catalog of Verified Narrative & Curated Representative Assets
# ──────────────────────────────────────────────────────────────────────────────

_BUILTIN_TRUSTED_APPROVAL_RECORDS: list[dict[str, Any]] = []



APPROVED_REGISTRY_PATH = "data/assets/approved_asset_registry.json"
DEFAULT_SOURCE_DECISIONS_PATH = "data/review/human_review_decisions.json"


class TrustedAssetApprovalRegistry:
    """
    Centralized, fail-closed authority for all visual asset approvals.
    Uses exact normalized repository paths and enforces human approval provenance
    cross-validated against authentic source review decisions.
    """

    def __init__(
        self,
        load_active_store: bool = True,
        source_decisions_path: str | Path | None = DEFAULT_SOURCE_DECISIONS_PATH,
        source_decisions: Optional[dict[str, Any]] = None,
        verify_source_evidence: bool = True,
    ):
        self._records_by_path: dict[str, TrustedAssetApprovalRecord] = {}
        self._source_decisions: dict[str, dict[str, Any]] = {}
        self.verify_source_evidence: bool = verify_source_evidence
        self.source_decisions_path: Optional[Path] = (
            Path(source_decisions_path) if source_decisions_path else None
        )

        self._load_builtins()
        if load_active_store:
            self._load_approved_store()

        if source_decisions is not None:
            self.set_source_decisions(source_decisions)
        elif self.source_decisions_path and self.source_decisions_path.exists():
            self._load_source_decisions(self.source_decisions_path)

    def _load_builtins(self) -> None:
        for item in _BUILTIN_TRUSTED_APPROVAL_RECORDS:
            rec = TrustedAssetApprovalRecord(**item)
            self.register_record(rec)

    def _load_approved_store(self, path: str | Path = APPROVED_REGISTRY_PATH) -> None:
        p = Path(path)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                records = data.get("records", []) if isinstance(data, dict) else data
                for item in records:
                    if "co_depicted_deities" in item and isinstance(item["co_depicted_deities"], list):
                        item["co_depicted_deities"] = tuple(item["co_depicted_deities"])
                    rec = TrustedAssetApprovalRecord(**item)
                    norm = normalize_repo_path(rec.exact_rel_path)
                    if norm:
                        self._records_by_path[norm.lower()] = rec
            except Exception as e:
                raise ValueError(f"Failed to load approved asset registry from {p}: {e}")

    def _load_source_decisions(self, path: str | Path = DEFAULT_SOURCE_DECISIONS_PATH) -> None:
        p = Path(path)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                self.set_source_decisions(data)
            except Exception:
                self._source_decisions = {}
        else:
            self._source_decisions = {}

    def set_source_decisions(self, decisions: dict[str, Any]) -> None:
        """Sets the active human review source decisions mapping for cross-validation."""
        raw_map = decisions.get("decisions", decisions) if isinstance(decisions, dict) else {}
        self._source_decisions = {}
        for k, v in raw_map.items():
            norm = normalize_repo_path(k)
            if norm and isinstance(v, dict):
                self._source_decisions[norm.lower()] = v

    def register_source_decision(
        self,
        asset_path: str | Path,
        decision: dict[str, Any],
    ) -> None:
        """Registers a source review decision dict for a given asset path."""
        norm = normalize_repo_path(asset_path)
        if not norm:
            raise ValueError(f"Invalid or unsafe asset path: {asset_path}")
        if not isinstance(decision, dict):
            raise ValueError(f"Source decision must be a dict, got {type(decision)}")
        self._source_decisions[norm.lower()] = decision

    def get_builtin_records(self) -> list[TrustedAssetApprovalRecord]:
        """Returns the immutable baseline built-in records."""
        return [TrustedAssetApprovalRecord(**item) for item in _BUILTIN_TRUSTED_APPROVAL_RECORDS]

    def register_record(
        self,
        record: TrustedAssetApprovalRecord,
        source_decision: Optional[dict[str, Any]] = None,
    ) -> None:
        """Registers a trusted approval record. Validates all required fields."""
        if not record.record_id or not record.record_id.strip():
            raise ValueError("Approval record missing record_id")
        norm = normalize_repo_path(record.exact_rel_path)
        if not norm:
            raise ValueError(f"Invalid or unsafe asset path: {record.exact_rel_path}")
        if not record.canonical_deity or not record.canonical_deity.strip():
            raise ValueError(f"Approval record {record.record_id} missing canonical_deity")
        if record.approval_status != "APPROVED":
            raise ValueError(f"Approval record {record.record_id} status must be APPROVED, got: {record.approval_status}")
        if not record.provenance or not record.provenance.strip():
            raise ValueError(f"Approval record {record.record_id} missing provenance")
        if not record.reviewer or not str(record.reviewer).strip():
            raise ValueError(f"Approval record {record.record_id} missing verifiable human reviewer identity")
        if is_retrospective_reviewer(record.reviewer):
            raise ValueError(
                f"Approval record {record.record_id} has invalid synthetic retrospective reviewer '{record.reviewer}'. "
                "Retrospective operator attestation does not establish trusted approval."
            )
        if not record.review_timestamp or not str(record.review_timestamp).strip():
            raise ValueError(f"Approval record {record.record_id} missing verifiable review timestamp")

        self._records_by_path[norm.lower()] = record
        if source_decision is not None:
            self.register_source_decision(norm, source_decision)

    def clear(self) -> None:
        """Clears all records (primarily for testing)."""
        self._records_by_path.clear()
        self._source_decisions.clear()

    def reset_to_builtins(self, load_active_store: bool = True) -> None:
        """Resets the registry to trusted records."""
        self._records_by_path.clear()
        self._source_decisions.clear()
        self._load_builtins()
        if load_active_store:
            self._load_approved_store()
        if self.source_decisions_path and self.source_decisions_path.exists():
            self._load_source_decisions(self.source_decisions_path)

    def get_approval_record(self, asset_path: str | Path) -> Optional[TrustedAssetApprovalRecord]:
        """Looks up the exact approval record by normalized repository path."""
        norm = normalize_repo_path(asset_path)
        if not norm:
            return None
        return self._records_by_path.get(norm.lower())

    def is_asset_approved(
        self,
        asset_path: str | Path,
        deity: str,
        avatar: Optional[str] = None,
        allow_dual_composite: bool = False,
    ) -> tuple[bool, str, Optional[TrustedAssetApprovalRecord]]:
        """
        Validates whether asset_path has an explicit trusted approval record matching deity and avatar,
        cross-validated against authentic human review source decisions.
        Fails closed on:
          - Unregistered path (default UNVERIFIED)
          - Non-APPROVED registry status
          - Missing, empty, or synthetic retrospective reviewer identity (Rule 2 & 5)
          - Missing or invalid review timestamp
          - Missing source decision evidence (Rule 7 & 8)
          - Source decision status not APPROVED, e.g. PROPOSED_FOR_APPROVAL (Rule 1 & 4)
          - Source decision missing or synthetic reviewer (Rule 2 & 5)
          - Registry/source contradictions in reviewer, deity, path, or SHA256 (Rule 6)
          - Missing SHA256 or cryptographic SHA256 mismatch against disk (Rule 3)
          - Deity mismatch (cross-deity substitution forbidden)
          - Avatar mismatch (when avatar is requested)
          - Dual-deity composite used for solo deity scenes without allow_dual_composite=True
          - Path traversal or malformed path
        """
        norm = normalize_repo_path(asset_path)
        if not norm:
            return False, f"Asset '{asset_path}' is unapproved; lacks an explicit trusted asset approval record in repository catalog", None

        rec = self._records_by_path.get(norm.lower())
        if not rec:
            return False, f"Asset '{norm}' is unapproved; lacks an explicit trusted asset approval record in repository catalog", None

        if rec.approval_status != "APPROVED":
            return False, f"Asset '{norm}' has approval status '{rec.approval_status}', not 'APPROVED'", rec

        # Reviewer validation on registry record (Rule 2 & 5)
        if not rec.reviewer or not str(rec.reviewer).strip():
            return False, f"Asset '{norm}' approval record lacks verifiable human reviewer identity", rec

        if is_retrospective_reviewer(rec.reviewer):
            return False, f"Asset '{norm}' has invalid synthetic retrospective reviewer '{rec.reviewer}'; retrospective attestation does not establish trusted approval", rec

        if not rec.review_timestamp or not str(rec.review_timestamp).strip():
            return False, f"Asset '{norm}' approval record lacks review timestamp", rec

        # Cross-validation against Source Decision (Rules 1, 2, 3, 4, 6, 7, 8)
        if self.verify_source_evidence:
            source_dec = self._source_decisions.get(norm.lower())
            if not source_dec:
                return False, f"Asset '{norm}' lacks verified source review decision evidence (source evidence missing)", rec

            # Rule 1 & 4: Source decision must be strictly "APPROVED"
            src_decision_status = str(source_dec.get("decision", "")).strip()
            if src_decision_status == "PROPOSED_FOR_APPROVAL":
                return False, f"Asset '{norm}' source decision is 'PROPOSED_FOR_APPROVAL' (pending review); cannot grant trusted approval", rec
            if src_decision_status != "APPROVED":
                return False, f"Asset '{norm}' source decision is '{src_decision_status}', not 'APPROVED'", rec

            # Rule 2 & 5: Source decision reviewer must be non-empty and non-retrospective
            src_reviewer = str(source_dec.get("reviewer", "")).strip()
            if not src_reviewer:
                return False, f"Asset '{norm}' source decision lacks explicit human reviewer identity", rec
            if is_retrospective_reviewer(src_reviewer):
                return False, f"Asset '{norm}' source decision has invalid synthetic retrospective reviewer '{src_reviewer}'", rec

            # Rule 6: Registry and source must not contradict each other
            if rec.reviewer and src_reviewer != rec.reviewer.strip():
                return False, f"Asset '{norm}' registry reviewer '{rec.reviewer}' contradicts source decision reviewer '{src_reviewer}'", rec

            src_deity = str(source_dec.get("candidate_deity", "")).strip().lower()
            if src_deity and rec.canonical_deity.strip().lower() != src_deity:
                return False, f"Asset '{norm}' registry deity '{rec.canonical_deity}' contradicts source candidate deity '{src_deity}'", rec

            # Rule 3: Exact asset path and SHA256 binding
            src_path = source_dec.get("asset_path")
            if src_path:
                norm_src = normalize_repo_path(src_path)
                if norm_src and norm_src.lower() != norm.lower():
                    return False, f"Asset path '{norm}' contradicts source decision path '{norm_src}'", rec

            src_sha256 = str(source_dec.get("sha256", "")).strip().lower()
            rec_sha256 = str(rec.sha256 or "").strip().lower()

            if not src_sha256 and not rec_sha256:
                return False, f"Asset '{norm}' approval lacks required cryptographic SHA256 binding", rec

            if src_sha256 and rec_sha256 and src_sha256 != rec_sha256:
                return False, f"Asset '{norm}' registry sha256 '{rec_sha256}' contradicts source sha256 '{src_sha256}'", rec

            expected_sha = src_sha256 or rec_sha256
            if expected_sha:
                # If file is present on disk, verify cryptographic hash
                p_disk = Path(norm)
                if not p_disk.is_file():
                    p_disk = Path.cwd() / norm
                if p_disk.is_file():
                    actual_sha = compute_file_sha256(p_disk)
                    if actual_sha and actual_sha != expected_sha:
                        return False, f"Asset '{norm}' cryptographic SHA256 mismatch (expected '{expected_sha}', got '{actual_sha}')", rec

        # Dual-deity solo compatibility check
        if not rec.allow_solo and not allow_dual_composite:
            return (
                False,
                f"Asset '{norm}' is a dual-deity composite depicting {rec.co_depicted_deities}; prohibited for solo '{deity}' scenes (DUAL_DEITY_RESTRICTION)",
                rec,
            )

        # Deity verification
        target_deity = deity.strip().lower() if deity else ""
        rec_deity = rec.canonical_deity.strip().lower()
        if target_deity:
            from src.thumbnail.asset_index import AVATAR_TO_PARENT_DEITY
            valid_deities = {rec_deity}
            if rec.avatar:
                parent = AVATAR_TO_PARENT_DEITY.get(rec.avatar.lower())
                if parent:
                    valid_deities.add(parent.lower())
            if target_deity == "lord_vishnu" and rec_deity in ("narasimha", "krishna", "ram", "lord_vishnu"):
                valid_deities.add("lord_vishnu")
            if target_deity not in valid_deities and rec_deity != target_deity:
                return (
                    False,
                    f"Asset approved for deity '{rec.canonical_deity}', cannot be used for '{deity}' (DEITY_MISMATCH)",
                    rec,
                )

        # Avatar verification
        if avatar:
            req_av = avatar.strip().lower()
            rec_av = (rec.avatar or rec.canonical_deity).strip().lower()
            RAMA_ALIASES = {"ram", "rama"}
            VAMANA_ALIASES = {"vamana", "vamana_trivikrama", "trivikrama"}
            av_match = (
                (req_av == rec_av)
                or (req_av in RAMA_ALIASES and rec_av in RAMA_ALIASES)
                or (req_av in VAMANA_ALIASES and rec_av in VAMANA_ALIASES)
            )
            if not av_match:
                return False, f"Asset depicts avatar '{rec_av}', does not match requested avatar '{avatar}' (AVATAR_MISMATCH)", rec
        elif rec.avatar and rec.avatar.strip().lower() not in (rec_deity, ""):
            # Asset is specific to an avatar (e.g. kurma, vamana), but caller requested generic deity
            return False, f"Asset is avatar-specific ('{rec.avatar}'), cannot be used for generic deity request without explicit avatar", rec

        return True, "Explicit trusted asset approval verified", rec

    def has_approved_assets_for_deity(self, deity: str) -> bool:
        """Returns True if there is at least one fully approved asset for the given canonical deity."""
        if not deity:
            return False
        d_lower = deity.strip().lower()
        for rec in list(self._records_by_path.values()):
            if rec.canonical_deity.strip().lower() == d_lower:
                approved, _, _ = self.is_asset_approved(rec.exact_rel_path, deity=deity)
                if approved:
                    return True
        return False

    def get_approved_asset_count_for_deity(self, deity: str) -> int:
        """Returns the number of fully approved assets for the given canonical deity."""
        if not deity:
            return 0
        d_lower = deity.strip().lower()
        count = 0
        for rec in list(self._records_by_path.values()):
            if rec.canonical_deity.strip().lower() == d_lower:
                approved, _, _ = self.is_asset_approved(rec.exact_rel_path, deity=deity)
                if approved:
                    count += 1
        return count


# Global registry singleton
_GLOBAL_REGISTRY: Optional[TrustedAssetApprovalRegistry] = None


def get_trusted_registry() -> TrustedAssetApprovalRegistry:
    """Returns the process-wide trusted approval registry singleton."""
    global _GLOBAL_REGISTRY
    if _GLOBAL_REGISTRY is None:
        _GLOBAL_REGISTRY = TrustedAssetApprovalRegistry()
    return _GLOBAL_REGISTRY
