#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Immutable Human Override Receipt (yr.blind_quarantine.override.v1)
Spec: YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3_20261208
Python 3.11+ stdlib only.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Tuple

from .common import emit_blind_json, sha256_bytes

OVERRIDE_SCHEMA_ID = "yr.blind_quarantine.override.v1"


def _canonical_override_body_hash(override_obj: Dict[str, Any]) -> str:
    body = {k: v for k, v in override_obj.items() if k != "override_receipt_sha256"}
    return sha256_bytes(emit_blind_json(body).encode("utf-8"))


def create_override_receipt(
    parent_receipt_path: Path,
    *,
    operator_id: str,
    reason_one_line: str,
    out_path: Path,
) -> Dict[str, Any]:
    """
    Generate an immutable yr.blind_quarantine.override.v1 receipt chained via SHA-256
    to the parent blind receipt.
    """
    if not operator_id or not operator_id.strip():
        raise ValueError("operator_id must be non-empty")
    if not reason_one_line or not reason_one_line.strip() or "\n" in reason_one_line or "\r" in reason_one_line:
        raise ValueError("reason_one_line must be a non-empty single line")
    if out_path.exists():
        raise FileExistsError(f"Override receipt is immutable and already exists: {out_path}")

    parent_bytes = parent_receipt_path.read_bytes()
    parent_sha256 = sha256_bytes(parent_bytes)
    parent = json.loads(parent_bytes.decode("utf-8"))

    override_obj: Dict[str, Any] = {
        "schema_id": OVERRIDE_SCHEMA_ID,
        "immutable": True,
        "job_id": parent["job_id"],
        "parent_receipt_sha256": parent_sha256,
        "original_exit_code": int(parent["exit_code"]),
        "override_security_violation_flags": list(parent.get("flags", [])),
        "operator_id": operator_id.strip(),
        "approved_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reason_one_line": reason_one_line.strip(),
        "human_gate": "APPROVED",
    }
    override_obj["override_receipt_sha256"] = _canonical_override_body_hash(override_obj)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    # M7 fix: atomic exclusive create (O_CREAT|O_EXCL) eliminates TOCTOU race on immutability
    with out_path.open("x", encoding="utf-8") as f:
        f.write(emit_blind_json(override_obj))
    return override_obj


def verify_override_chain(
    parent_receipt_path: Path,
    override_receipt_path: Path,
) -> Tuple[bool, str]:
    """Cryptographically verify the parent->override SHA-256 chain and immutability fields."""
    if not parent_receipt_path.is_file() or not override_receipt_path.is_file():
        return False, "MISSING_RECEIPT_FILE"
    try:
        parent_bytes = parent_receipt_path.read_bytes()
        parent = json.loads(parent_bytes.decode("utf-8"))
        override = json.loads(override_receipt_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, f"PARSE_ERROR:{type(exc).__name__}"

    if override.get("schema_id") != OVERRIDE_SCHEMA_ID:
        return False, "INVALID_SCHEMA_ID"
    if override.get("human_gate") != "APPROVED":
        return False, "HUMAN_GATE_NOT_APPROVED"
    if override.get("job_id") != parent.get("job_id"):
        return False, "JOB_ID_MISMATCH"
    if int(override.get("original_exit_code", -1)) != int(parent.get("exit_code", -2)):
        return False, "EXIT_CODE_MISMATCH"
    expected_parent_sha = sha256_bytes(parent_bytes)
    if override.get("parent_receipt_sha256") != expected_parent_sha:
        return False, "PARENT_RECEIPT_SHA256_MISMATCH"
    expected_self_sha = _canonical_override_body_hash(override)
    if override.get("override_receipt_sha256") != expected_self_sha:
        return False, "OVERRIDE_SELF_SHA256_TAMPERED"
    return True, "VERIFIED"
