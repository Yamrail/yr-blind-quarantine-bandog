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
import io
import json
import os
import re
import secrets
import signal
import stat
import threading
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .common import emit_blind_json, sha256_bytes
from .router import route_bytes
from .scheduler import IdlePolicy, SystemActivityMonitor

BENIGN_STAGE2_LABELS = frozenset({"formatting_only", "data_transform"})
TRANSIENT_INBOX_SUFFIXES = frozenset({".crdownload", ".part", ".tmp"})
MAX_STAGE2_CODE_CHARS = 65536
# F-06: a transient-looking name is only honoured for a bounded time, then the entry is inspected normally.
TRANSIENT_SKIP_TTL_SEC = 24 * 3600
# F-09: bounded Stage 2 backlog; overflow is escalated (fail-closed), never silently queued.
MAX_STAGE2_PENDING = 256
# Round 2 H-1: Stage 2 may only ever judge a file whose ONLY Stage 1 escalation reason is an OOXML VBA project.
# Anything else that caused Exit 11 (PDF JavaScript, DDE, XLM, external links, ...) stays escalated.
STAGE2_ELIGIBLE_FAMILIES = frozenset({"OOXML_EXCEL", "OOXML_WORD", "OOXML_POWERPOINT"})
STAGE2_ELIGIBLE_FLAGS = frozenset({"OOXML_VBA_PROJECT_PRESENT"})


def _stage2_eligible(family: Any, flags: Any) -> bool:
    try:
        fl = set(str(f) for f in (flags or []))
    except TypeError:
        return False
    return str(family) in STAGE2_ELIGIBLE_FAMILIES and bool(fl) and fl <= STAGE2_ELIGIBLE_FLAGS
# F-02: CLI default write-stability window (library default stays 0.0 for deterministic unit tests).
DEFAULT_STABILITY_WAIT_SEC = 1.0
# F-10: job ids are daemon-generated; anything else read from a sidecar is hostile.
JOB_ID_RE = re.compile(r"^job_\d{8}T\d{6}Z_[0-9a-f]{12}$")
# F-11: receipts may only carry fixed-vocabulary codes from the classifier.
_BLIND_CODE_RE = re.compile(r"[A-Za-z0-9_:.\-]{1,64}")


def _blind_codes(values: Any) -> List[str]:
    """F-11: allow-list classifier-supplied strings before they reach a receipt."""
    out: List[str] = []
    for v in list(values or []):
        sv = str(v)
        out.append(sv if _BLIND_CODE_RE.fullmatch(sv) else "REDACTED_NONCONFORMING_CODE")
    return out


def _blind_float(value: Any) -> Optional[float]:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return round(f, 3) if f == f and abs(f) < 1e9 else None


def _blind_code(value: Any) -> Optional[str]:
    if value is None:
        return None
    sv = str(value)
    return sv if _BLIND_CODE_RE.fullmatch(sv) else "REDACTED_NONCONFORMING_CODE"


def _write_text_atomic(path: Path, text: str) -> None:
    """F-18: sidecars are written temp + os.replace so a crash never leaves a truncated file."""
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    os.replace(tmp, path)


def _ovba_decompress(buf: bytes, start: int = 0) -> Optional[bytes]:
    """MS-OVBA 2.4.1 CompressedContainer decompression (bounded; returns None when malformed)."""
    if start >= len(buf) or buf[start] != 0x01:
        return None
    out = bytearray()
    pos = start + 1
    while pos + 2 <= len(buf):
        hdr = int.from_bytes(buf[pos:pos + 2], "little")
        if ((hdr >> 12) & 0x7) != 0b011:
            if out:
                break  # trailing bytes after at least one valid chunk
            return None
        size = (hdr & 0x0FFF) + 3
        compressed = bool(hdr & 0x8000)
        end = min(len(buf), pos + size)
        pos += 2
        if not compressed:
            out += buf[pos:pos + 4096]
            pos = end
        else:
            chunk_start = len(out)
            while pos < end:
                flag = buf[pos]
                pos += 1
                for bit in range(8):
                    if pos >= end:
                        break
                    if not (flag >> bit) & 1:
                        out.append(buf[pos])
                        pos += 1
                    else:
                        if pos + 2 > end:
                            return None
                        tok = int.from_bytes(buf[pos:pos + 2], "little")
                        pos += 2
                        diff = len(out) - chunk_start
                        bit_count = max((diff - 1).bit_length(), 4)
                        len_mask = 0xFFFF >> bit_count
                        length = (tok & len_mask) + 3
                        offset = (tok >> (16 - bit_count)) + 1
                        if offset > len(out) - chunk_start or length > 4096:
                            return None
                        for _ in range(length):
                            out.append(out[-offset])
        if len(out) > 4 * MAX_STAGE2_CODE_CHARS:
            break
    return bytes(out)


_VBA_HINT_RE = re.compile(r"\b(Sub|Function|Dim|End|Attribute|Shell|CreateObject)\b")


def default_vba_code_extractor(raw: bytes, _meta: Dict[str, Any]) -> Optional[str]:
    """
    Best-effort, NON-EXECUTING VBA source recovery for Stage 2 (F-05).
    Scans ZIP-contained vbaProject.bin members for MS-OVBA compressed containers and returns the
    decompressed text when it looks like VBA. Returns None (=> stays Exit 11 / escalated) otherwise.
    This is a heuristic scan, not a full CFB/dir-stream parser (tracked as a Known Issue).
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except Exception:
        return None
    pieces: List[str] = []
    with zf:
        infos = zf.infolist()
        if len(infos) > 4096:
            return None  # cannot enumerate every member -> unknown content -> stay escalated
        for info in infos:
            if not info.filename.lower().endswith("vbaproject.bin"):
                continue
            if info.file_size > 8 * 1024 * 1024:
                return None  # oversized VBA member is never silently skipped
            blob = zf.read(info)
            i = blob.find(b"\x01")
            scanned = 0
            found_here = False
            while i != -1:
                scanned += 1
                if scanned > 4096:
                    return None  # scan budget exhausted (padding) -> coverage unknown -> stay escalated
                dec = _ovba_decompress(blob, i)
                if dec and len(dec) >= 8:
                    txt = dec.decode("latin-1")
                    printable = sum(1 for c in txt if c.isprintable() or c in "\r\n\t")
                    if printable / len(txt) >= 0.95 and _VBA_HINT_RE.search(txt):
                        pieces.append(txt)
                        found_here = True
                i = blob.find(b"\x01", i + 1)
            if not found_here:
                return None  # a VBA project member we could not read -> unknown content
    if not pieces:
        return None
    joined = "\n".join(pieces)
    if len(joined) > MAX_STAGE2_CODE_CHARS:
        return None  # never classify a silently truncated prefix
    return joined


def _is_transient_inbox_entry(p: Path) -> bool:
    """SIEVE_INT_01 / SIEVE_EDGE_01: skip browser partial downloads & Office lock files."""
    name = p.name
    if not (name.startswith("~$") or p.suffix.lower() in TRANSIENT_INBOX_SUFFIXES):
        return False
    # F-06: skip only while the entry is fresh; stale "transient" names are inspected like any other file.
    try:
        age = time.time() - os.lstat(p).st_mtime
    except OSError:
        return True
    return 0.0 <= age < TRANSIENT_SKIP_TTL_SEC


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
        readonly: bool = False,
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

        self.readonly = bool(readonly)
        if self.readonly:
            return  # --status: never create directories or touch the filesystem state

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
            claimed = os.lstat(q_path)
            if stat.S_ISLNK(claimed.st_mode) or not stat.S_ISREG(claimed.st_mode):
                raise RuntimeError("CLAIMED_ENTRY_NOT_REGULAR")  # swapped for a link after lstat; never follow it
            raw_bytes = q_path.read_bytes()
            # F-01: replace the (possibly still writer-held) inode with a daemon-owned snapshot of
            # exactly the bytes being classified, so what is released is what was verified.
            snap = q_path.with_name(q_path.name + ".snap")
            with snap.open("wb") as sf:
                sf.write(raw_bytes)
                sf.flush()
                try:
                    os.fsync(sf.fileno())
                except OSError:
                    pass
            os.replace(snap, q_path)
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
        stage2_candidate = False
        if (
            exit_code == 11
            and self.enable_stage2_queue
            and self.code_extractor is not None
            and _stage2_eligible(verdict.get("format_family"), verdict.get("flags"))
        ):
            if self.pending_stage2_count() >= MAX_STAGE2_PENDING:
                verdict["flags"] = list(verdict.get("flags", [])) + ["STAGE2_QUEUE_FULL_ESCALATED"]
            else:
                try:
                    stage2_candidate = self.code_extractor(raw_bytes, verdict) is not None
                except Exception:
                    # F-03: extractor crash on hostile input -> stay escalated, never propagate
                    verdict["flags"] = list(verdict.get("flags", [])) + ["STAGE2_EXTRACTOR_EXCEPTION"]
        if stage2_candidate:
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
            _write_text_atomic(meta_path, emit_blind_json(pending_meta))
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
            try:
                recheck_sha = sha256_bytes(q_path.read_bytes())
            except OSError:
                recheck_sha = None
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
        try:
            return len(list(self.stage2_pending_dir.glob("*.pending.json")))
        except OSError:
            return 0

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
                if not JOB_ID_RE.match(jid) or mp.name != f"{jid}.pending.json":
                    raise ValueError("INVALID_JOB_ID")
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
            if sha256_bytes(raw_bytes) != meta.get("sha256"):
                return _fail_closed_stage2("TOCTOU_HASH_CHANGED_BEFORE_INFERENCE")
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
            _write_text_atomic(meta_path, emit_blind_json(meta))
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
        final_label_receipt = _blind_code(final_label)
        gate_applied = bool(s2_res.get("gate_applied", True))
        valid_schema = bool(s2_res.get("valid_schema", False))
        unanswered = bool(s2_res.get("unanswered_or_unknown", True))

        is_benign_verified = (
            valid_schema
            and not gate_applied
            and not unanswered
            and final_label in BENIGN_STAGE2_LABELS
        )
        if is_benign_verified and not _stage2_eligible(meta.get("format_family"), meta.get("stage1_flags")):
            return _fail_closed_stage2("STAGE2_NOT_ELIGIBLE_AT_RELEASE")
        if is_benign_verified:
            # F-01: the bytes about to be released must still equal the SHA-256 recorded at enqueue.
            try:
                release_sha = sha256_bytes(inflight_bin.read_bytes())
            except OSError:
                release_sha = None
            if release_sha is None or release_sha != meta.get("sha256"):
                return _fail_closed_stage2("TOCTOU_HASH_CHANGED_BEFORE_RELEASE")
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
                "config_id": _blind_code(s2_res.get("config_id", "v4d")),
                "requested_profile": _blind_code(s2_res.get("requested_profile")),
                "effective_backend": _blind_code(s2_res.get("effective_backend")),
                "fallback_applied": (None if s2_res.get("fallback_applied") is None else bool(s2_res.get("fallback_applied"))),
                "valid_schema": valid_schema,
                "raw_slm_label": _blind_code(s2_res.get("raw_slm_label")),
                "final_label": final_label_receipt,
                "gate_applied": gate_applied,
                "escalation_reason": _blind_code(s2_res.get("escalation_reason")),
                "injection_signals": _blind_codes(s2_res.get("injection_signals", [])),
                "pipeline_order_trace": _blind_codes(s2_res.get("pipeline_order_trace", [])),
                "wall_s": _blind_float(s2_res.get("wall_s")),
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
        def _n(d: Path) -> int:
            try:
                return len([p for p in d.iterdir() if p.is_file()])
            except OSError:
                return 0

        q_files = [None] * _n(self.quarantine_dir)
        return {
            "schema_id": "yr.blind_quarantine.status.v0.3.4",
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "boxes": {
                "00_inbox": _n(self.inbox_dir),
                "10_quarantine": len(q_files),
                "10_quarantine/stage2_pending": self.pending_stage2_count(),
                "20_clean": _n(self.clean_dir),
                "90_escalated": _n(self.escalated_dir),
                "receipts": _n(self.receipts_dir),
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
                    self._reconcile_recovered_receipt(job_id)
                recovered += 1
            elif p.suffix == ".snap":
                p.unlink(missing_ok=True)
                recovered += 1
            elif p.suffix == ".quarantine":
                job_id = p.stem
                os.replace(p, _unique_dest_path(self.escalated_dir, job_id))
                self._reconcile_recovered_receipt(job_id)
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
                        self._reconcile_recovered_receipt(jid_guess)
                    mp.unlink(missing_ok=True)
                    recovered += 1

            for tmp_meta in sorted(self.stage2_pending_dir.glob("*.tmp")):
                tmp_meta.unlink(missing_ok=True)
                recovered += 1

            # Quarantine orphan .quarantine binaries lacking a valid sidecar
            for qb in sorted(self.stage2_pending_dir.glob("*.quarantine")):
                if qb.stem not in valid_jids:
                    os.replace(qb, _unique_dest_path(self.escalated_dir, qb.stem))
                    self._reconcile_recovered_receipt(qb.stem)
                    recovered += 1

        # Clean stale temporary receipt files
        for tmp_r in sorted(self.receipts_dir.glob("*.receipt.tmp")):
            tmp_r.unlink(missing_ok=True)
            recovered += 1
        return recovered

    def _reconcile_recovered_receipt(self, job_id: str) -> None:
        """F-19: a crash between receipt write and move must not leave a receipt contradicting the real box."""
        if not JOB_ID_RE.match(job_id):
            return
        rp = self.receipts_dir / f"{job_id}.receipt.json"
        old: Dict[str, Any] = {}
        try:
            if rp.is_file():
                old = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            old = {}
        rec = {
            "schema_id": "yr.blind_quarantine.receipt.v0.3.4",
            "job_id": job_id,
            "processed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sha256": old.get("sha256"),
            "size_bytes": old.get("size_bytes", 0),
            "gate": "daemon_recovery",
            "magic_type": old.get("magic_type", "UNKNOWN"),
            "format_family": old.get("format_family", "UNKNOWN"),
            "exit_code": 12,
            "exit_name": "REJECT_UNPARSEABLE_OR_LIMIT",
            "flags": ["RECOVERED_STALE_AFTER_INTERRUPTION"],
            "counts": {},
            "destination_box": "90_escalated",
        }
        try:
            _write_receipt_atomic(rp, emit_blind_json(rec))
        except OSError:
            pass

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
        try:
            entries = sorted(self.inbox_dir.iterdir())
        except OSError:
            return results
        candidates: List[Path] = []
        for entry in entries:
            try:
                if entry.is_dir() and not entry.is_symlink():
                    continue
                if _is_transient_inbox_entry(entry):
                    continue
            except OSError:
                continue
            candidates.append(entry)

        # F-07: one shared stability window per tick (not one sleep per file).
        if self.stability_wait_sec > 0.0 and candidates:
            sigs: Dict[Path, Tuple[int, int]] = {}
            for e in candidates:
                try:
                    st = os.lstat(e)
                    sigs[e] = (st.st_size, st.st_mtime_ns)
                except OSError:
                    pass
            time.sleep(self.stability_wait_sec)
            stable: List[Path] = []
            for e in candidates:
                try:
                    st = os.lstat(e)
                except OSError:
                    continue
                if sigs.get(e) == (st.st_size, st.st_mtime_ns) or stat.S_ISLNK(st.st_mode):
                    stable.append(e)
            candidates = stable

        for entry in candidates:
            try:
                results.append(self.process_one(entry))
            except (PermissionError, FileNotFoundError) as exc:
                if entry.exists():
                    # Still in the inbox: held open by a writer before the claim -> retry next tick
                    continue
                # Round 2: claimed (or vanished) and then failed -> never leave it stranded in quarantine
                self._contain_after_exception()
                if isinstance(exc, FileNotFoundError):
                    continue
                results.append({"job_id": None, "exit_code": 12, "destination_box": "90_escalated",
                                "destination_path": None, "receipt_path": None, "receipt": None,
                                "status": f"ENTRY_EXCEPTION:{type(exc).__name__}"})
            except Exception as exc:  # F-03: one hostile entry must never take the daemon down
                self._contain_after_exception()
                results.append(
                    {
                        "job_id": None,
                        "exit_code": 12,
                        "destination_box": "90_escalated",
                        "destination_path": None,
                        "receipt_path": None,
                        "receipt": None,
                        "status": f"ENTRY_EXCEPTION:{type(exc).__name__}",
                    }
                )
        return results

    def _contain_after_exception(self) -> None:
        """F-03: single-threaded in-process recovery; strands nothing outside escalated/pending."""
        try:
            self.recover_stale_quarantine()
        except Exception:
            pass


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
    Signals only request shutdown between ticks (a running inference is not interrupted); renames are atomic and nothing is released to 20_clean without a prior receipt.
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
    loop_errors = 0
    try:
        while not ev.is_set():
            if max_ticks is not None and ticks >= max_ticks:
                break
            ticks += 1
            try:
                res_list = daemon.drain_inbox()
                stage1_processed += len(res_list)
            except Exception:  # F-03: loop-level boundary
                loop_errors += 1
                daemon._contain_after_exception()
            if ev.is_set():
                break
            try:
                if daemon.enable_stage2_queue and daemon.pending_stage2_count() > 0:
                    s2 = daemon.drain_stage2_queue_once()
                    stage2_events.append(str(s2.get("status", "UNKNOWN")))
            except Exception as exc:
                loop_errors += 1
                stage2_events.append(f"LOOP_EXCEPTION:{type(exc).__name__}")
                daemon._contain_after_exception()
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
        "loop_errors": loop_errors,
        "ticks": ticks,
        "stage1_processed": stage1_processed,
        "stage2_events": stage2_events,
        "pending_stage2_remaining": daemon.pending_stage2_count(),
    }


def _acquire_instance_lock(root: Path) -> Optional[Any]:
    """F-04: single-instance guard (OS-level lock, auto-released on process death)."""
    root.mkdir(parents=True, exist_ok=True)
    fh = open(root / ".daemon.lock", "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def _build_stage2_components() -> Tuple[Callable[[str, Callable[[], Tuple[bool, str]]], Dict[str, Any]], Callable[[bytes, Dict[str, Any]], Optional[str]]]:
    """F-05: real Stage 2 wiring (classifier + extractor). Raises if the pinned runtime is unavailable."""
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
    return (lambda code, p_cb: eng.classify_code(code, preempt_check=p_cb)), default_vba_code_extractor


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m yr_quarantine.daemon",
        description="YamRail Blind Quarantine Daemon v0.3.4 (non-executing, idle-aware, blind-logging)",
    )
    parser.add_argument("--root", required=True, help="Root directory for 4-box quarantine folders")
    parser.add_argument("--mode", choices=("once", "watch"), default="once", help="Execution mode")
    parser.add_argument("--status", action="store_true", help="Print blind status JSON and exit (strictly read-only)")
    parser.add_argument("--idle-sec", type=float, default=180.0, help="Min user idle seconds before Stage 2")
    parser.add_argument("--max-cpu", type=float, default=35.0, help="Max system CPU busy %% before Stage 2")
    parser.add_argument("--quiet-hours", default=None, help="Optional quiet hours window (e.g. 20:00-07:00)")
    parser.add_argument("--poll-sec", type=float, default=2.0, help="Watch mode polling interval seconds")
    parser.add_argument("--max-ticks", type=int, default=None, help="Optional max watch loop iterations")
    parser.add_argument(
        "--stability-wait-sec",
        type=float,
        default=DEFAULT_STABILITY_WAIT_SEC,
        help="Inbox write-stability window in seconds (default 1.0; 0 disables, max 60)",
    )
    parser.add_argument(
        "--enable-stage2",
        action="store_true",
        help="Enable idle-gated BanDog Stage 2 queue for Exit 11 artifacts (default: Stage 1 fail-closed)",
    )
    args = parser.parse_args(argv)

    # CLI x configuration boundary validation (SIEVE round 2): reject nonsensical values explicitly.
    for name, val, lo, hi in (
        ("--idle-sec", args.idle_sec, 0.0, 30 * 24 * 3600.0),
        ("--max-cpu", args.max_cpu, 0.0, 100.0),
        ("--poll-sec", args.poll_sec, 0.05, 3600.0),
        ("--stability-wait-sec", args.stability_wait_sec, 0.0, 60.0),
    ):
        if not (val == val) or not (lo <= val <= hi):  # NaN-safe
            print(emit_blind_json({"schema_id": "yr.blind_quarantine.cli_error.v0.3.4", "error": "INVALID_ARGUMENT", "argument": name}), end="")
            return 2
    if args.max_ticks is not None and args.max_ticks < 1:
        print(emit_blind_json({"schema_id": "yr.blind_quarantine.cli_error.v0.3.4", "error": "INVALID_ARGUMENT", "argument": "--max-ticks"}), end="")
        return 2
    try:
        quiet = parse_quiet_hours(args.quiet_hours)
    except ValueError:
        print(emit_blind_json({"schema_id": "yr.blind_quarantine.cli_error.v0.3.4", "error": "INVALID_ARGUMENT", "argument": "--quiet-hours"}), end="")
        return 2

    policy = IdlePolicy(
        min_idle_seconds=args.idle_sec,
        max_cpu_busy_pct=args.max_cpu,
        quiet_hours=quiet,
        poll_interval_sec=args.poll_sec,
    )
    monitor = SystemActivityMonitor(policy=policy)

    stage2_clf = None
    extractor = None
    if args.enable_stage2 and not args.status:
        try:
            stage2_clf, extractor = _build_stage2_components()
        except Exception as exc:
            # Fail closed: refuse to start rather than silently running without the requested Stage 2.
            print(emit_blind_json({"schema_id": "yr.blind_quarantine.cli_error.v0.3.4", "error": "STAGE2_ENGINE_UNAVAILABLE", "detail": type(exc).__name__}), end="")
            return 3

    daemon = FourBoxBlindDaemon(
        Path(args.root),
        enable_stage2_queue=bool(args.enable_stage2),
        activity_monitor=monitor,
        stage2_classifier=stage2_clf,
        code_extractor=extractor,
        stability_wait_sec=args.stability_wait_sec,
        readonly=bool(args.status),
    )
    backend_info = probe_default_backend_blind()

    if args.status:
        # F-04: strictly read-only. No recovery, no lock, no file moves.
        print(emit_blind_json(daemon.get_blind_status(backend_info=backend_info)), end="")
        return 0

    lock = _acquire_instance_lock(Path(args.root))
    if lock is None:
        print(emit_blind_json({"schema_id": "yr.blind_quarantine.cli_error.v0.3.4", "error": "ANOTHER_INSTANCE_RUNNING"}), end="")
        return 4
    try:
        daemon.recover_stale_quarantine()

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
    finally:
        try:
            lock.close()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
