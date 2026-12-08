#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Four-Box Atomic Daemon (Draft v0.3.3)
Directories (must reside on same filesystem for atomic os.replace):
  - 00_inbox/                    (untrusted ingress)
  - 10_quarantine/               (in-flight non-executing inspection)
  - 10_quarantine/stage2_pending (Stage 2 BanDog idle-queue staging; NEVER exposed to 20_clean)
  - 20_clean/                    (Exit 0 or Stage 2 M1-verified benign artifacts only)
  - 90_escalated/                (Exit 10/11/12/13 escalated artifacts)
  - receipts/                    (blind audit receipts keyed by opaque job_id)
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import signal
import stat
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .common import emit_blind_json, sha256_bytes
from .router import route_bytes
from .scheduler import IdlePolicy, SystemActivityMonitor

BENIGN_STAGE2_LABELS = frozenset({"formatting_only", "data_transform"})
TRANSIENT_INBOX_SUFFIXES = frozenset({".crdownload", ".part", ".tmp"})
MAX_STAGE2_CODE_CHARS = 65536


def _is_transient_inbox_entry(p: Path) -> bool:
    """SIEVE_INT_01 / SIEVE_EDGE_01: skip browser partial downloads & Office lock files."""
    name = p.name
    if name.startswith("~$"):
        return True
    if p.suffix.lower() in TRANSIENT_INBOX_SUFFIXES:
        return True
    return False


def _unique_dest_path(box_dir: Path, job_id: str) -> Path:
    """SIEVE_INT_05: never overwrite an existing file on destination collision."""
    cand = box_dir / f"{job_id}.bin"
    if not cand.exists():
        return cand
    for _ in range(16):
        alt = box_dir / f"{job_id}_{secrets.token_hex(3)}.bin"
        if not alt.exists():
            return alt
    return box_dir / f"{job_id}_{secrets.token_hex(6)}.bin"


def _write_receipt_atomic(receipt_path: Path, text: str) -> None:
    """M2 fix: write blind receipt atomically (temp + fsync + os.replace) before release."""
    tmp_path = receipt_path.with_suffix(".receipt.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    os.replace(tmp_path, receipt_path)


class FourBoxBlindDaemon:
    def __init__(
        self,
        root_dir: Path,
        *,
        enable_stage2_queue: bool = False,
        activity_monitor: Optional[SystemActivityMonitor] = None,
        stage2_classifier: Optional[Callable[[str, Callable[[], Tuple[bool, str]]], Dict[str, Any]]] = None,
        code_extractor: Optional[Callable[[bytes, Dict[str, Any]], Optional[str]]] = None,
        max_preempt_retries: int = 5,
        stability_wait_sec: float = 0.0,
    ) -> None:
        self.root_dir = root_dir.resolve()
        self.inbox_dir = self.root_dir / "00_inbox"
        self.quarantine_dir = self.root_dir / "10_quarantine"
        self.stage2_pending_dir = self.quarantine_dir / "stage2_pending"
        self.clean_dir = self.root_dir / "20_clean"
        self.escalated_dir = self.root_dir / "90_escalated"
        self.receipts_dir = self.root_dir / "receipts"

        self.enable_stage2_queue = enable_stage2_queue
        self.activity_monitor = activity_monitor or SystemActivityMonitor()
        self.stage2_classifier = stage2_classifier
        self.code_extractor = code_extractor
        self.max_preempt_retries = max(1, int(max_preempt_retries))
        self.stability_wait_sec = max(0.0, float(stability_wait_sec))
        self._last_stage2_completed_mono: Optional[float] = None
        self._inbox_stability_snapshots: Dict[str, Tuple[int, int]] = {}

        base_dirs = [
            self.inbox_dir,
            self.quarantine_dir,
            self.clean_dir,
            self.escalated_dir,
            self.receipts_dir,
        ]
        if self.enable_stage2_queue:
            base_dirs.append(self.stage2_pending_dir)

        for d in base_dirs:
            d.mkdir(parents=True, exist_ok=True)

        # Verify all 4 boxes (and stage2_pending when enabled) share the same filesystem mount
        mount_dirs = [self.inbox_dir, self.quarantine_dir, self.clean_dir, self.escalated_dir]
        if self.enable_stage2_queue:
            mount_dirs.append(self.stage2_pending_dir)
        devs = {d.stat().st_dev for d in mount_dirs}
        if len(devs) != 1:
            raise RuntimeError("Four-box directories must reside on the same filesystem mount")

    def process_one(
        self,
        inbox_file: Path,
        *,
        on_quarantine_hook: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        """
        Lane 1 (Immediate, Non-Blocking Stage 1):
        Atomically move a single file from 00_inbox -> 10_quarantine -> 20_clean | 90_escalated | 10_quarantine/stage2_pending.
        Guarantees zero intermediate exposure in 20_clean/.
        """
        declared_ext = inbox_file.suffix if not inbox_file.suffix.startswith(".bin_") else None
        now_utc = datetime.now(timezone.utc)
        job_id = f"job_{now_utc.strftime('%Y%m%dT%H%M%SZ')}_{secrets.token_hex(6)}"

        # M8 fix: reject symlinks / non-regular files via lstat without following target
        try:
            lst = os.lstat(inbox_file)
        except OSError as exc:
            raise exc
        if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode):
            try:
                os.unlink(inbox_file)
            except OSError:
                pass
            receipt = {
                "schema_id": "yr.blind_quarantine.receipt.v0.3.4",
                "job_id": job_id,
                "processed_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sha256": None,
                "size_bytes": 0,
                "gate": "daemon_ingress",
                "magic_type": "NON_REGULAR_OR_SYMLINK",
                "format_family": "HOSTILE_SYMLINK",
                "exit_code": 13,
                "exit_name": "REJECT_CRITICAL_HOSTILE",
                "flags": ["INBOX_SYMLINK_OR_NON_REGULAR_REJECTED"],
                "counts": {},
                "destination_box": "90_escalated",
            }
            receipt_text = emit_blind_json(receipt)
            receipt_path = self.receipts_dir / f"{job_id}.receipt.json"
            _write_receipt_atomic(receipt_path, receipt_text)
            return {
                "job_id": job_id,
                "exit_code": 13,
                "destination_box": "90_escalated",
                "destination_path": None,
                "receipt_path": str(receipt_path),
                "receipt_sha256": sha256_bytes(receipt_text.encode("utf-8")),
                "receipt": receipt,
            }

        q_path = self.quarantine_dir / f"{job_id}.quarantine"
        # Step 1: Atomic ingress -> quarantine
        os.replace(inbox_file, q_path)

        if on_quarantine_hook is not None:
            on_quarantine_hook(job_id)

        # Step 2: Non-executing blind inspection inside quarantine (H1 fix: fail-closed on any exception)
        try:
            raw_bytes = q_path.read_bytes()
            verdict = route_bytes(raw_bytes, declared_extension=declared_ext)
            exit_code = int(verdict["exit_code"])
        except Exception as exc:
            raw_bytes = b""
            exit_code = 12
            verdict = {
                "sha256": None,
                "size_bytes": 0,
                "gate": "daemon_fail_closed",
                "magic_type": "ERROR",
                "format_family": "STAGE1_EXCEPTION",
                "exit_code": 12,
                "exit_name": "REJECT_UNPARSEABLE_OR_LIMIT",
                "flags": [f"STAGE1_UNHANDLED_EXCEPTION:{type(exc).__name__}"],
                "counts": {},
            }

        # Step 3: Lane 1 routing vs Lane 2 idle-queue staging
        if (
            exit_code == 11
            and self.enable_stage2_queue
            and self.code_extractor is not None
            and self.code_extractor(raw_bytes, verdict) is not None
        ):
            pending_bin = self.stage2_pending_dir / f"{job_id}.quarantine"
            os.replace(q_path, pending_bin)
            pending_meta: Dict[str, Any] = {
                "schema_id": "yr.blind_quarantine.stage2_pending.v0.3.3",
                "job_id": job_id,
                "enqueued_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sha256": verdict["sha256"],
                "size_bytes": verdict["size_bytes"],
                "gate": verdict["gate"],
                "magic_type": verdict["magic_type"],
                "format_family": verdict["format_family"],
                "stage1_exit_code": exit_code,
                "stage1_exit_name": verdict["exit_name"],
                "stage1_flags": verdict["flags"],
                "stage1_counts": verdict["counts"],
                "preempt_count": 0,
                "last_preempt_reason": None,
            }
            meta_path = self.stage2_pending_dir / f"{job_id}.pending.json"
            meta_path.write_text(emit_blind_json(pending_meta), encoding="utf-8")
            return {
                "job_id": job_id,
                "exit_code": exit_code,
                "destination_box": "10_quarantine/stage2_pending",
                "destination_path": str(pending_bin),
                "pending_meta_path": str(meta_path),
                "receipt_path": None,
                "receipt_sha256": None,
                "receipt": None,
            }

        # M1 fix: re-verify file SHA-256 before releasing into 20_clean/
        if exit_code == 0:
            recheck_sha = sha256_bytes(q_path.read_bytes())
            if recheck_sha != verdict.get("sha256"):
                exit_code = 12
                verdict["exit_code"] = 12
                verdict["exit_name"] = "REJECT_UNPARSEABLE_OR_LIMIT"
                verdict["flags"] = list(verdict.get("flags", [])) + ["TOCTOU_HASH_CHANGED_BEFORE_RELEASE"]

        if exit_code == 0:
            dest_box = "20_clean"
            dest_path = _unique_dest_path(self.clean_dir, job_id)
        else:
            dest_box = "90_escalated"
            dest_path = _unique_dest_path(self.escalated_dir, job_id)

        # M2 fix: emit strictly blind receipt atomically BEFORE releasing to 20_clean/
        receipt: Dict[str, Any] = {
            "schema_id": "yr.blind_quarantine.receipt.v0.3",
            "job_id": job_id,
            "processed_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sha256": verdict["sha256"],
            "size_bytes": verdict["size_bytes"],
            "gate": verdict["gate"],
            "magic_type": verdict["magic_type"],
            "format_family": verdict["format_family"],
            "exit_code": exit_code,
            "exit_name": verdict["exit_name"],
            "flags": verdict["flags"],
            "counts": verdict["counts"],
            "destination_box": dest_box,
        }
        receipt_text = emit_blind_json(receipt)
        receipt_path = self.receipts_dir / f"{job_id}.receipt.json"
        _write_receipt_atomic(receipt_path, receipt_text)

        os.replace(q_path, dest_path)

        return {
            "job_id": job_id,
            "exit_code": exit_code,
            "destination_box": dest_box,
            "destination_path": str(dest_path),
            "receipt_path": str(receipt_path),
            "receipt_sha256": sha256_bytes(receipt_text.encode("utf-8")),
            "receipt": receipt,
        }

    def pending_stage2_count(self) -> int:
        if not self.stage2_pending_dir.exists():
            return 0
        return len(list(self.stage2_pending_dir.glob("*.pending.json")))

    def drain_stage2_queue_once(self) -> Dict[str, Any]:
        """
        Lane 2 (Background Idle Worker):
        Processes at most ONE pending Stage 2 job if activity_monitor.can_run_stage2() allows.
        On BandogPreemptedError, atomically restores the job to stage2_pending/ with zero loss
        and zero exposure to 20_clean/.
        """
        pending_metas = sorted(self.stage2_pending_dir.glob("*.pending.json"))
        if not pending_metas:
            return {"status": "EMPTY", "reason_code": "QUEUE_EMPTY", "pending_count": 0}

        # SIEVE_INT_05: enforce stage2_cooldown_sec between consecutive Stage 2 jobs
        cooldown = float(getattr(self.activity_monitor.policy, "stage2_cooldown_sec", 0.0))
        if (
            cooldown > 0.0
            and self._last_stage2_completed_mono is not None
            and (time.monotonic() - self._last_stage2_completed_mono) < cooldown
        ):
            return {
                "status": "DEFERRED",
                "reason_code": "DEFER_STAGE2_COOLDOWN",
                "pending_count": len(pending_metas),
            }

        allowed, reason_code = self.activity_monitor.can_run_stage2()
        if not allowed:
            return {
                "status": "DEFERRED",
                "reason_code": reason_code,
                "pending_count": len(pending_metas),
            }

        if self.stage2_classifier is None or self.code_extractor is None:
            return {
                "status": "ERROR",
                "reason_code": "STAGE2_WORKER_NOT_CONFIGURED",
                "pending_count": len(pending_metas),
            }

        # SIEVE_INT_02 & SIEVE_INT_04: parse all sidecars safely, quarantine corrupt ones,
        # and sort by (preempt_count, enqueued_at_utc, job_id) to prevent HOL blocking.
        valid_candidates: List[Tuple[int, str, str, Path, Dict[str, Any]]] = []
        for mp in pending_metas:
            try:
                mobj = json.loads(mp.read_text(encoding="utf-8"))
                jid = str(mobj["job_id"])
                pc = int(mobj.get("preempt_count", 0))
                enq_ts = str(mobj.get("enqueued_at_utc", ""))
                valid_candidates.append((pc, enq_ts, jid, mp, mobj))
            except Exception:
                # Corrupt sidecar JSON -> fail-closed quarantine companion binary
                jid_guess = mp.name.replace(".pending.json", "")
                pbin = self.stage2_pending_dir / f"{jid_guess}.quarantine"
                if pbin.is_file():
                    os.replace(pbin, _unique_dest_path(self.escalated_dir, jid_guess))
                mp.unlink(missing_ok=True)

        if not valid_candidates:
            return {"status": "EMPTY", "reason_code": "CORRUPT_SIDECARS_CLEANED", "pending_count": 0}

        valid_candidates.sort(key=lambda t: (t[0], t[1], t[2]))
        preempt_cnt, _, job_id, meta_path, meta = valid_candidates[0]
        pending_bin = self.stage2_pending_dir / f"{job_id}.quarantine"
        inflight_bin = self.quarantine_dir / f"{job_id}.inflight"

        if not pending_bin.is_file():
            meta_path.unlink(missing_ok=True)
            return {"status": "SKIPPED_MISSING_BIN", "job_id": job_id, "pending_count": len(valid_candidates) - 1}

        # Atomic claim: stage2_pending -> 10_quarantine/<job_id>.inflight
        os.replace(pending_bin, inflight_bin)
        from yr_bandog.engine import BandogPreemptedError

        def _fail_closed_stage2(reason_flag: str) -> Dict[str, Any]:
            dest_box = "90_escalated"
            dest_path = _unique_dest_path(self.escalated_dir, job_id)
            now_fc = datetime.now(timezone.utc)
            fc_receipt: Dict[str, Any] = {
                "schema_id": "yr.blind_quarantine.receipt.v0.3.4",
                "job_id": job_id,
                "processed_at_utc": now_fc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sha256": meta.get("sha256"),
                "size_bytes": meta.get("size_bytes", 0),
                "gate": meta.get("gate", "stage2_fail_closed"),
                "magic_type": meta.get("magic_type", "UNKNOWN"),
                "format_family": meta.get("format_family", "UNKNOWN"),
                "exit_code": 11,
                "exit_name": "REJECT_ACTIVE_CONTENT_OR_ESCALATE",
                "flags": list(meta.get("stage1_flags", [])) + [reason_flag],
                "counts": dict(meta.get("stage1_counts", {})),
                "stage2_preempt_count": int(meta.get("preempt_count", 0)),
                "destination_box": dest_box,
            }
            r_txt = emit_blind_json(fc_receipt)
            r_path = self.receipts_dir / f"{job_id}.receipt.json"
            _write_receipt_atomic(r_path, r_txt)
            if inflight_bin.exists():
                os.replace(inflight_bin, dest_path)
            meta_path.unlink(missing_ok=True)
            return {
                "status": "COMPLETED",
                "job_id": job_id,
                "exit_code": 11,
                "destination_box": dest_box,
                "reason_code": reason_flag,
                "receipt_path": str(r_path),
                "receipt": fc_receipt,
            }

        # SIEVE_INT_02: bound consecutive preemptions -> fail-closed escalation instead of infinite starvation
        if preempt_cnt >= self.max_preempt_retries:
            return _fail_closed_stage2("STAGE2_MAX_PREEMPT_RETRIES_EXCEEDED")

        try:
            raw_bytes = inflight_bin.read_bytes()
            extracted_code = self.code_extractor(raw_bytes, meta)
            if extracted_code is None:
                return _fail_closed_stage2("EXTRACTION_EMPTY_FAIL_CLOSED")
            # SIEVE_INT_03: reject empty, whitespace-only, control/surrogate-only, or oversized code snippets
            if len(extracted_code) > MAX_STAGE2_CODE_CHARS:
                return _fail_closed_stage2("STAGE2_CODE_SIZE_CAP_EXCEEDED")
            if not any(ch.isprintable() and not ch.isspace() and not (0xD800 <= ord(ch) <= 0xDFFF) for ch in extracted_code):
                return _fail_closed_stage2("EXTRACTION_EMPTY_OR_CONTROL_ONLY")
            # Strip lone surrogates safely before passing to UTF-8 prompt serializer
            safe_code = extracted_code.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")
            s2_res = self.stage2_classifier(safe_code, self.activity_monitor.should_preempt)
        except BandogPreemptedError as exc:
            # Atomic requeue: restore to stage2_pending/ without touching 20_clean/
            os.replace(inflight_bin, pending_bin)
            meta["preempt_count"] = int(meta.get("preempt_count", 0)) + 1
            meta["last_preempt_reason"] = exc.reason_code
            meta_path.write_text(emit_blind_json(meta), encoding="utf-8")
            return {
                "status": "PREEMPTED_REQUEUED",
                "job_id": job_id,
                "reason_code": exc.reason_code,
                "preempt_count": meta["preempt_count"],
                "pending_count": self.pending_stage2_count(),
            }
        except Exception as exc:
            # H3 fix: never orphan .inflight on classifier/extractor exception -> fail closed with receipt
            return _fail_closed_stage2(f"STAGE2_EXCEPTION:{type(exc).__name__}")

        # Enforce M1 monotonic decision for final placement
        final_label = str(s2_res.get("final_label", "unknown"))
        gate_applied = bool(s2_res.get("gate_applied", True))
        valid_schema = bool(s2_res.get("valid_schema", False))
        unanswered = bool(s2_res.get("unanswered_or_unknown", True))

        is_benign_verified = (
            valid_schema
            and not gate_applied
            and not unanswered
            and final_label in BENIGN_STAGE2_LABELS
        )
        if is_benign_verified:
            dest_box = "20_clean"
            dest_path = _unique_dest_path(self.clean_dir, job_id)
            final_exit_code = 0
            final_exit_name = "ACCEPT_CLEAN"
        else:
            dest_box = "90_escalated"
            dest_path = _unique_dest_path(self.escalated_dir, job_id)
            final_exit_code = 11
            final_exit_name = "REJECT_ACTIVE_CONTENT_OR_ESCALATE"

        now_utc = datetime.now(timezone.utc)
        receipt: Dict[str, Any] = {
            "schema_id": "yr.blind_quarantine.receipt.v0.3.3",
            "job_id": job_id,
            "processed_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sha256": meta["sha256"],
            "size_bytes": meta["size_bytes"],
            "gate": meta["gate"],
            "magic_type": meta["magic_type"],
            "format_family": meta["format_family"],
            "exit_code": final_exit_code,
            "exit_name": final_exit_name,
            "flags": list(meta.get("stage1_flags", [])),
            "counts": dict(meta.get("stage1_counts", {})),
            "stage2_scheduler_reason": reason_code,
            "stage2_preempt_count": int(meta.get("preempt_count", 0)),
            "stage2_verdict": {
                "config_id": s2_res.get("config_id", "v4d"),
                "requested_profile": s2_res.get("requested_profile"),
                "effective_backend": s2_res.get("effective_backend"),
                "fallback_applied": s2_res.get("fallback_applied"),
                "valid_schema": valid_schema,
                "raw_slm_label": s2_res.get("raw_slm_label"),
                "final_label": final_label,
                "gate_applied": gate_applied,
                "escalation_reason": s2_res.get("escalation_reason"),
                "injection_signals": list(s2_res.get("injection_signals", [])),
                "pipeline_order_trace": list(s2_res.get("pipeline_order_trace", [])),
                "wall_s": s2_res.get("wall_s"),
            },
            "destination_box": dest_box,
        }
        receipt_text = emit_blind_json(receipt)
        receipt_path = self.receipts_dir / f"{job_id}.receipt.json"
        _write_receipt_atomic(receipt_path, receipt_text)

        os.replace(inflight_bin, dest_path)
        meta_path.unlink(missing_ok=True)
        self._last_stage2_completed_mono = time.monotonic()

        return {
            "status": "COMPLETED",
            "job_id": job_id,
            "exit_code": final_exit_code,
            "destination_box": dest_box,
            "destination_path": str(dest_path),
            "receipt_path": str(receipt_path),
            "receipt_sha256": sha256_bytes(receipt_text.encode("utf-8")),
            "receipt": receipt,
        }

    def get_blind_status(self, backend_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Return strictly blind operational status JSON (counts & codes only, zero paths/filenames)."""
        can_run, sched_reason = self.activity_monitor.can_run_stage2()
        q_files = [p for p in self.quarantine_dir.iterdir() if p.is_file()] if self.quarantine_dir.exists() else []
        return {
            "schema_id": "yr.blind_quarantine.status.v0.3.4",
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "boxes": {
                "00_inbox": len([p for p in self.inbox_dir.iterdir() if p.is_file()]),
                "10_quarantine": len(q_files),
                "10_quarantine/stage2_pending": self.pending_stage2_count(),
                "20_clean": len([p for p in self.clean_dir.iterdir() if p.is_file()]),
                "90_escalated": len([p for p in self.escalated_dir.iterdir() if p.is_file()]),
                "receipts": len([p for p in self.receipts_dir.iterdir() if p.is_file()]),
            },
            "activity": {
                "idle_seconds": round(self.activity_monitor.get_idle_seconds(), 1),
                "cpu_busy_pct": self.activity_monitor.get_cpu_busy_pct(),
                "is_quiet_hours": self.activity_monitor.is_quiet_hours(),
                "can_run_stage2": can_run,
                "scheduler_reason": sched_reason,
            },
            "backend": backend_info or {"effective_backend": "stage1_only"},
        }

    def recover_stale_quarantine(self) -> int:
        """H1/H3/SIEVE_INT_04: recover stranded .inflight/.quarantine files, corrupt/orphan sidecars, and temp receipts."""
        recovered = 0
        for p in sorted(self.quarantine_dir.iterdir()):
            if not p.is_file():
                continue
            if p.suffix == ".inflight":
                job_id = p.stem
                meta_path = self.stage2_pending_dir / f"{job_id}.pending.json"
                if self.enable_stage2_queue and meta_path.is_file():
                    os.replace(p, self.stage2_pending_dir / f"{job_id}.quarantine")
                else:
                    os.replace(p, _unique_dest_path(self.escalated_dir, job_id))
                recovered += 1
            elif p.suffix == ".quarantine":
                job_id = p.stem
                os.replace(p, _unique_dest_path(self.escalated_dir, job_id))
                recovered += 1

        if self.stage2_pending_dir.exists():
            # Clean corrupt or orphaned .pending.json sidecars
            valid_jids = set()
            for mp in sorted(self.stage2_pending_dir.glob("*.pending.json")):
                jid_guess = mp.name.replace(".pending.json", "")
                pbin = self.stage2_pending_dir / f"{jid_guess}.quarantine"
                try:
                    mobj = json.loads(mp.read_text(encoding="utf-8"))
                    if not isinstance(mobj, dict) or "job_id" not in mobj:
                        raise ValueError("INVALID_SIDECAR")
                    if not pbin.is_file():
                        mp.unlink(missing_ok=True)
                        recovered += 1
                    else:
                        valid_jids.add(jid_guess)
                except Exception:
                    if pbin.is_file():
                        os.replace(pbin, _unique_dest_path(self.escalated_dir, jid_guess))
                    mp.unlink(missing_ok=True)
                    recovered += 1

            # Quarantine orphan .quarantine binaries lacking a valid sidecar
            for qb in sorted(self.stage2_pending_dir.glob("*.quarantine")):
                if qb.stem not in valid_jids:
                    os.replace(qb, _unique_dest_path(self.escalated_dir, qb.stem))
                    recovered += 1

        # Clean stale temporary receipt files
        for tmp_r in sorted(self.receipts_dir.glob("*.receipt.tmp")):
            tmp_r.unlink(missing_ok=True)
            recovered += 1
        return recovered

    def _is_entry_stable(self, entry: Path) -> bool:
        """SIEVE_INT_01: verify file size/mtime is not actively changing before grabbing from inbox."""
        if self.stability_wait_sec <= 0.0:
            return True
        try:
            st1 = os.lstat(entry)
            if stat.S_ISLNK(st1.st_mode):
                return True
            sig1 = (st1.st_size, st1.st_mtime_ns)
            time.sleep(self.stability_wait_sec)
            st2 = os.lstat(entry)
            sig2 = (st2.st_size, st2.st_mtime_ns)
            return sig1 == sig2
        except OSError:
            return False

    def drain_inbox(self) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for entry in sorted(self.inbox_dir.iterdir()):
            if entry.is_dir() and not entry.is_symlink():
                continue
            if _is_transient_inbox_entry(entry):
                continue
            if not self._is_entry_stable(entry):
                continue
            try:
                results.append(self.process_one(entry))
            except PermissionError:
                # File still held open by writer -> retry on next tick
                continue
        return results


def parse_quiet_hours(spec: Optional[str]) -> Optional[Tuple[int, int]]:
    """M3 fix: parse 'HH:MM-HH:MM' or 'HH-HH' into minute-precision (start_min, end_min)."""
    if not spec or not spec.strip():
        return None
    parts = spec.strip().split("-")
    if len(parts) != 2:
        raise ValueError(f"Invalid --quiet-hours format: {spec}")

    def _to_min(s: str) -> int:
        seg = s.strip().split(":")
        h = int(seg[0])
        m = int(seg[1]) if len(seg) > 1 else 0
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError(f"Time out of range in --quiet-hours: {spec}")
        return h * 60 + m

    sm, em = _to_min(parts[0]), _to_min(parts[1])
    if sm == em:
        raise ValueError(f"Empty quiet-hours window (start == end): {spec}")
    return (sm, em)


def probe_default_backend_blind() -> Dict[str, Any]:
    """Blind summary of preferred local BanDog backend without exposing host paths."""
    try:
        from yr_bandog.engine import discover_preferred_llama_bin

        ws = Path(__file__).resolve().parent.parent.parent
        cpu_fb = ws.parent / "bandog_runtime_local" / "llama_bin" / "llama-completion.exe"
        _, sel_mode, pr = discover_preferred_llama_bin(cpu_fb, workspace_root=ws)
        bundled = set(pr.get("bundled_gpu_backends", []))
        has_gpu = not bool(pr.get("cpu_only_binary", True))
        if has_gpu and "vulkan" in bundled:
            eff = "igpu_vulkan"
        elif has_gpu and "opencl" in bundled:
            eff = "igpu_opencl"
        else:
            eff = "cpu_polite"
        return {
            "requested_profile": "auto_igpu_or_polite",
            "effective_backend": eff,
            "binary_selection_mode": sel_mode,
            "detected_devices_count": int(pr.get("detected_devices_count", 0)),
        }
    except Exception:
        return {
            "requested_profile": "auto_igpu_or_polite",
            "effective_backend": "cpu_polite",
            "binary_selection_mode": "CPU_FALLBACK_BINARY",
            "detected_devices_count": 0,
        }


def run_watch_loop(
    daemon: FourBoxBlindDaemon,
    *,
    poll_sec: float = 2.0,
    stop_event: Optional[threading.Event] = None,
    max_ticks: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Graceful watch loop with SIGINT/SIGTERM handling.
    Never interrupts mid-rename; guarantees zero corruption and zero premature 20_clean exposure.
    """
    ev = stop_event or threading.Event()
    old_handlers: Dict[int, Any] = {}

    if threading.current_thread() is threading.main_thread():
        def _handle_sig(_signum: int, _frame: Any) -> None:
            ev.set()

        for sig_name in ("SIGINT", "SIGTERM"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    old_handlers[sig] = signal.getsignal(sig)
                    signal.signal(sig, _handle_sig)
                except Exception:
                    pass

    ticks = 0
    stage1_processed = 0
    stage2_events: List[str] = []
    try:
        while not ev.is_set():
            if max_ticks is not None and ticks >= max_ticks:
                break
            ticks += 1
            res_list = daemon.drain_inbox()
            stage1_processed += len(res_list)
            if ev.is_set():
                break
            if daemon.enable_stage2_queue and daemon.pending_stage2_count() > 0:
                s2 = daemon.drain_stage2_queue_once()
                stage2_events.append(str(s2.get("status", "UNKNOWN")))
            if max_ticks is not None and ticks >= max_ticks:
                break
            deadline = time.monotonic() + max(0.05, poll_sec)
            while not ev.is_set() and time.monotonic() < deadline:
                time.sleep(min(0.1, max(0.01, deadline - time.monotonic())))
    finally:
        for sig, prev in old_handlers.items():
            try:
                signal.signal(sig, prev)
            except Exception:
                pass

    return {
        "schema_id": "yr.blind_quarantine.watch_summary.v0.3.4",
        "shutdown_graceful": True,
        "ticks": ticks,
        "stage1_processed": stage1_processed,
        "stage2_events": stage2_events,
        "pending_stage2_remaining": daemon.pending_stage2_count(),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m yr_quarantine.daemon",
        description="YamRail Blind Quarantine Daemon v0.3.4 (non-executing, idle-aware, blind-logging)",
    )
    parser.add_argument("--root", required=True, help="Root directory for 4-box quarantine folders")
    parser.add_argument("--mode", choices=("once", "watch"), default="once", help="Execution mode")
    parser.add_argument("--status", action="store_true", help="Print blind status JSON and exit")
    parser.add_argument("--idle-sec", type=float, default=180.0, help="Min user idle seconds before Stage 2")
    parser.add_argument("--max-cpu", type=float, default=35.0, help="Max system CPU busy %% before Stage 2")
    parser.add_argument("--quiet-hours", default=None, help="Optional quiet hours window (e.g. 20:00-07:00)")
    parser.add_argument("--poll-sec", type=float, default=2.0, help="Watch mode polling interval seconds")
    parser.add_argument("--max-ticks", type=int, default=None, help="Optional max watch loop iterations")
    parser.add_argument(
        "--enable-stage2",
        action="store_true",
        help="Enable idle-gated BanDog Stage 2 queue for Exit 11 artifacts (default: Stage 1 fail-closed)",
    )
    args = parser.parse_args(argv)

    policy = IdlePolicy(
        min_idle_seconds=args.idle_sec,
        max_cpu_busy_pct=args.max_cpu,
        quiet_hours=parse_quiet_hours(args.quiet_hours),
        poll_interval_sec=args.poll_sec,
    )
    monitor = SystemActivityMonitor(policy=policy)
    stage2_clf = None
    if args.enable_stage2:
        from yr_bandog.engine import BanDogV4dEngine

        ws = Path(__file__).resolve().parent.parent.parent
        rt = ws.parent / "bandog_runtime_local"
        eng = BanDogV4dEngine(
            llama_bin=rt / "llama_bin" / "llama-completion.exe",
            model_path=rt / "Llama-3.2-1B-Instruct-Q4_K_M.gguf",
            schema_path=ws / "schemas" / "verdict_schema.json",
            threads=8,
            verify_weights=True,
            backend_profile="auto_igpu_or_polite",
        )
        stage2_clf = lambda code, p_cb: eng.classify_code(code, preempt_check=p_cb)

    daemon = FourBoxBlindDaemon(
        Path(args.root),
        enable_stage2_queue=bool(args.enable_stage2),
        activity_monitor=monitor,
        stage2_classifier=stage2_clf,
    )
    daemon.recover_stale_quarantine()
    backend_info = probe_default_backend_blind()

    if args.status:
        print(emit_blind_json(daemon.get_blind_status(backend_info=backend_info)), end="")
        return 0

    if args.mode == "once":
        processed = daemon.drain_inbox()
        summary = {
            "schema_id": "yr.blind_quarantine.once_summary.v0.3.4",
            "processed_count": len(processed),
            "exit_codes": [int(r["exit_code"]) for r in processed],
            "status": daemon.get_blind_status(backend_info=backend_info),
        }
        print(emit_blind_json(summary), end="")
        return 0

    summary = run_watch_loop(daemon, poll_sec=args.poll_sec, max_ticks=args.max_ticks)
    summary["status"] = daemon.get_blind_status(backend_info=backend_info)
    print(emit_blind_json(summary), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
