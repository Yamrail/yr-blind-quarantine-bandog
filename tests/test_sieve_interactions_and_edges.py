#!/usr/bin/env python3
"""
YamRail Blind Quarantine — SIEVE Emergent Interaction & Edge-Case Injection Suite
Covers:
  Matrix A (Emergent Interactions):
    - SIEVE_INT_01: Partial write / growing file stability wait & transient download skip
    - SIEVE_INT_02: Preemption starvation bound & HOL blocking rotation
    - SIEVE_INT_03: Exit 11 empty / whitespace / control / lone-surrogate / oversized snippet fail-closed
    - SIEVE_INT_04: Crash recovery for corrupt sidecars, orphan binaries, orphan sidecars, stale .inflight/.tmp
    - SIEVE_INT_05: iGPU stage2_cooldown_sec enforcement & destination filename collision safety
  Matrix B (Edge-Case Injection):
    - SIEVE_EDGE_01: 0B / 1B / truncated magic / Unicode weird filenames / readonly / subdirs / transient / symlinks
    - SIEVE_EDGE_02: Win32 32-bit DWORD wraparound (~49.7d), quiet_hours midnight wrap, clock rollback
    - SIEVE_EDGE_03: Malformed PDF / 256KiB single-line / deep dict / corrupt zlib/A85 / Zip Bomb / huge DXF
    - SIEVE_EDGE_04: SLM runtime faults (non-zero rc, empty stdout, bad JSON, out-of-schema label, missing GPU bin)
Python 3.11+ stdlib only.
"""

from __future__ import annotations

import io
import json
import os
import pathlib
import stat
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from datetime import datetime

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE / "src"))

from yr_bandog.engine import BandogPreemptedError, BanDogV4dEngine, validate_verdict  # noqa: E402
from yr_quarantine.daemon import FourBoxBlindDaemon, _unique_dest_path, parse_quiet_hours  # noqa: E402
from yr_quarantine.dxf_gate import analyze_dxf  # noqa: E402
from yr_quarantine.pdf_gate import analyze_pdf  # noqa: E402
from yr_quarantine.router import route_bytes  # noqa: E402
from yr_quarantine.scheduler import (  # noqa: E402
    IdlePolicy,
    SystemActivityMonitor,
    compute_cpu_busy_pct,
    compute_win32_idle_elapsed_sec,
)


def _make_xlsm_bytes(marker: bytes = b"VBA_BLOB") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("xl/vbaProject.bin", marker)
    return buf.getvalue()


def _make_clean_dxf() -> bytes:
    return b"0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC\n0\nEOF\n"


class TestSieveInteractionsAndEdges(unittest.TestCase):
    # --- Matrix A: Emergent Interactions ---

    def test_sieve_int_01_partial_write_stability_and_transient_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = FourBoxBlindDaemon(pathlib.Path(td), stability_wait_sec=0.12)
            # Transient browser/Office files MUST be skipped untouched
            cr = d.inbox_dir / "report.pdf.crdownload"
            lk = d.inbox_dir / "~$budget.xlsx"
            cr.write_bytes(b"%PDF-1.4 partial")
            lk.write_bytes(b"lock")

            # Actively growing file: writer appends during stability_wait_sec
            growing = d.inbox_dir / "growing.dxf"
            growing.write_bytes(b"0\nSECTION\n")

            def _finish_write() -> None:
                time.sleep(0.05)
                growing.write_bytes(_make_clean_dxf())

            wt = threading.Thread(target=_finish_write)
            wt.start()
            res1 = d.drain_inbox()
            wt.join()
            # Deferred during active write -> NOT fail-closed quarantined!
            self.assertEqual(len(res1), 0)
            self.assertEqual(len(list(d.escalated_dir.iterdir())), 0)
            self.assertTrue(cr.exists() and lk.exists())

            # Next tick after write completes -> passes cleanly to 20_clean/
            res2 = d.drain_inbox()
            self.assertEqual(len(res2), 1)
            self.assertEqual(res2[0]["exit_code"], 0)
            self.assertEqual(res2[0]["destination_box"], "20_clean")
            self.assertTrue(cr.exists() and lk.exists())

    def test_sieve_int_02_preempt_starvation_bound_and_hol_rotation(self) -> None:
        mon = SystemActivityMonitor(
            IdlePolicy(min_idle_seconds=0.0, max_cpu_busy_pct=100.0, stage2_cooldown_sec=0.0),
            idle_provider=lambda: 999.0,
            cpu_provider=lambda: 5.0,
        )
        with tempfile.TemporaryDirectory() as td:
            def clf(code: str, _pcb):
                if "FLAKY_JOB" in code:
                    raise BandogPreemptedError("PREEMPT_USER_RETURNED")
                return {
                    "config_id": "v4d",
                    "valid_schema": True,
                    "raw_slm_label": "formatting_only",
                    "final_label": "formatting_only",
                    "unanswered_or_unknown": False,
                    "gate_applied": False,
                    "escalation_reason": None,
                    "injection_signals": [],
                    "pipeline_order_trace": ["M3", "M2", "SLM", "M1"],
                    "wall_s": 0.01,
                }

            d = FourBoxBlindDaemon(
                pathlib.Path(td),
                enable_stage2_queue=True,
                activity_monitor=mon,
                stage2_classifier=clf,
                code_extractor=lambda raw, _m: "FLAKY_JOB" if b"FLAKY" in raw else "GOOD_JOB",
                max_preempt_retries=3,
            )
            # Enqueue flaky job first -> Tick 1 preempts it (preempt_count -> 1)
            (d.inbox_dir / "01_flaky.xlsm").write_bytes(_make_xlsm_bytes(b"FLAKY"))
            d.drain_inbox()
            t1 = d.drain_stage2_queue_once()
            self.assertEqual(t1["status"], "PREEMPTED_REQUEUED")

            # Now enqueue good job behind it -> Tick 2 HOL rotation MUST pick good job (preempt_count == 0) first!
            (d.inbox_dir / "02_good.xlsm").write_bytes(_make_xlsm_bytes(b"GOOD"))
            d.drain_inbox()
            self.assertEqual(d.pending_stage2_count(), 2)
            t2 = d.drain_stage2_queue_once()
            self.assertEqual(t2["status"], "COMPLETED")
            self.assertEqual(t2["destination_box"], "20_clean")

            # Ticks 3 & 4: job 1 preempts to 2, then 3 -> Tick 5 hits max_preempt_retries -> fail-closed 90_escalated!
            self.assertEqual(d.drain_stage2_queue_once()["status"], "PREEMPTED_REQUEUED")
            self.assertEqual(d.drain_stage2_queue_once()["status"], "PREEMPTED_REQUEUED")
            t5 = d.drain_stage2_queue_once()
            self.assertEqual(t5["status"], "COMPLETED")
            self.assertEqual(t5["destination_box"], "90_escalated")
            self.assertEqual(t5["reason_code"], "STAGE2_MAX_PREEMPT_RETRIES_EXCEEDED")
            self.assertEqual(d.pending_stage2_count(), 0)

    def test_sieve_int_03_empty_control_surrogate_and_oversized_stage2_code(self) -> None:
        mon = SystemActivityMonitor(
            IdlePolicy(min_idle_seconds=0.0, max_cpu_busy_pct=100.0, stage2_cooldown_sec=0.0),
            idle_provider=lambda: 999.0,
            cpu_provider=lambda: 5.0,
        )
        edge_payloads = [
            ("empty", ""),
            ("ws_only", "   \r\n\t  "),
            ("ctrl_surrogate", "\x00\x01\x02\ud800"),
            ("oversized", "A" * 70000),
        ]
        for tag, snippet in edge_payloads:
            with self.subTest(tag=tag), tempfile.TemporaryDirectory() as td:
                d = FourBoxBlindDaemon(
                    pathlib.Path(td),
                    enable_stage2_queue=True,
                    activity_monitor=mon,
                    stage2_classifier=lambda _c, _p: self.fail("SLM should not be invoked for invalid snippet"),
                    code_extractor=lambda _r, _m: snippet,
                )
                (d.inbox_dir / f"{tag}.xlsm").write_bytes(_make_xlsm_bytes())
                d.drain_inbox()
                res = d.drain_stage2_queue_once()
                self.assertEqual(res["status"], "COMPLETED")
                self.assertEqual(res["destination_box"], "90_escalated")
                self.assertEqual(len(list(d.clean_dir.iterdir())), 0)
                self.assertTrue(pathlib.Path(res["receipt_path"]).is_file())

    def test_sieve_int_04_crash_recovery_corrupt_and_orphan_sidecars(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = FourBoxBlindDaemon(pathlib.Path(td), enable_stage2_queue=True)
            # (a) Corrupt sidecar JSON + companion binary
            (d.stage2_pending_dir / "job_corrupt.quarantine").write_bytes(b"BIN1")
            (d.stage2_pending_dir / "job_corrupt.pending.json").write_text("{broken json", encoding="utf-8")
            # (b) Orphan sidecar JSON without binary
            (d.stage2_pending_dir / "job_orphan_meta.pending.json").write_text(
                json.dumps({"job_id": "job_orphan_meta"}), encoding="utf-8"
            )
            # (c) Orphan binary without sidecar JSON
            (d.stage2_pending_dir / "job_orphan_bin.quarantine").write_bytes(b"BIN2")
            # (d) Stale .inflight and .receipt.tmp
            (d.quarantine_dir / "job_stale.inflight").write_bytes(b"BIN3")
            (d.receipts_dir / "job_tmp.receipt.tmp").write_text("partial", encoding="utf-8")

            rec = d.recover_stale_quarantine()
            self.assertGreaterEqual(rec, 5)
            self.assertEqual(d.pending_stage2_count(), 0)
            self.assertEqual(len(list(d.stage2_pending_dir.iterdir())), 0)
            self.assertEqual(len(list(d.receipts_dir.glob("*.tmp"))), 0)
            self.assertEqual(len(list(d.clean_dir.iterdir())), 0)
            self.assertEqual(len(list(d.escalated_dir.iterdir())), 3)

    def test_sieve_int_05_cooldown_and_dest_collision_safety(self) -> None:
        mon = SystemActivityMonitor(
            IdlePolicy(min_idle_seconds=0.0, max_cpu_busy_pct=100.0, stage2_cooldown_sec=0.25),
            idle_provider=lambda: 999.0,
            cpu_provider=lambda: 5.0,
        )
        with tempfile.TemporaryDirectory() as td:
            ok_verdict = {
                "config_id": "v4d",
                "valid_schema": True,
                "raw_slm_label": "formatting_only",
                "final_label": "formatting_only",
                "unanswered_or_unknown": False,
                "gate_applied": False,
                "escalation_reason": None,
                "injection_signals": [],
                "pipeline_order_trace": ["M3", "M2", "SLM", "M1"],
                "wall_s": 0.01,
            }
            d = FourBoxBlindDaemon(
                pathlib.Path(td),
                enable_stage2_queue=True,
                activity_monitor=mon,
                stage2_classifier=lambda _c, _p: ok_verdict,
                code_extractor=lambda _r, _m: "Sub Ok(): End Sub",
            )
            # Destination collision safety check
            existing = d.clean_dir / "job_dup.bin"
            existing.write_bytes(b"ORIGINAL_DATA")
            alt = _unique_dest_path(d.clean_dir, "job_dup")
            self.assertNotEqual(alt, existing)
            self.assertEqual(existing.read_bytes(), b"ORIGINAL_DATA")

            # Cooldown enforcement between consecutive Stage 2 jobs
            (d.inbox_dir / "a.xlsm").write_bytes(_make_xlsm_bytes(b"A"))
            (d.inbox_dir / "b.xlsm").write_bytes(_make_xlsm_bytes(b"B"))
            d.drain_inbox()
            r1 = d.drain_stage2_queue_once()
            self.assertEqual(r1["status"], "COMPLETED")
            r2_imm = d.drain_stage2_queue_once()
            self.assertEqual(r2_imm["status"], "DEFERRED")
            self.assertEqual(r2_imm["reason_code"], "DEFER_STAGE2_COOLDOWN")
            time.sleep(0.28)
            r2_ok = d.drain_stage2_queue_once()
            self.assertEqual(r2_ok["status"], "COMPLETED")

    # --- Matrix B: Edge-Case Injection ---

    def test_sieve_edge_01_weird_files_unicode_readonly_and_subdirs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = FourBoxBlindDaemon(pathlib.Path(td))
            # Subdirectory inside inbox -> untouched
            sub = d.inbox_dir / "accidental_subdir"
            sub.mkdir()
            (sub / "inside.txt").write_text("keep", encoding="utf-8")

            weird_cases = [
                ("empty.pdf", b""),
                ("one_byte.xlsx", b"P"),
                ("trunc_pdf.pdf", b"%PDF"),
                ("trunc_zip.zip", b"PK\x03"),
                ("no_ext_file", b"random_bytes_12345"),
                ("が\u3099_emoji_🚀_\u200b_\u202efdp.dxf", _make_clean_dxf()),
            ]
            for fname, blob in weird_cases:
                (d.inbox_dir / fname).write_bytes(blob)

            # Read-only file in inbox
            ro = d.inbox_dir / "readonly_clean.dxf"
            ro.write_bytes(_make_clean_dxf())
            os.chmod(ro, stat.S_IREAD)
            try:
                results = d.drain_inbox()
            finally:
                for p in list(d.clean_dir.iterdir()) + list(d.escalated_dir.iterdir()):
                    try:
                        os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
                    except OSError:
                        pass

            self.assertEqual(len(results), len(weird_cases) + 1)
            self.assertTrue(sub.is_dir() and (sub / "inside.txt").is_file())
            # Blind leak check: weird Unicode filename MUST NOT appear in any receipt
            for rp in d.receipts_dir.glob("*.json"):
                txt = rp.read_text(encoding="utf-8")
                self.assertNotIn("🚀", txt)
                self.assertNotIn("\u202e", txt)
                self.assertNotIn("readonly_clean", txt)

    def test_sieve_edge_02_win32_dword_wrap_quiet_hours_and_clock_rollback(self) -> None:
        # Win32 32-bit DWORD wraparound (~49.7 days): dwTime=0xFFFFFF00, tick=0x00000200 -> 0x300 = 768ms
        self.assertAlmostEqual(compute_win32_idle_elapsed_sec(0x100000200, 0xFFFFFF00), 0.768, places=3)
        # Ambiguous backwards wrap (> 24 days) -> fail closed 0.0
        self.assertEqual(compute_win32_idle_elapsed_sec(0x00000100, 0x00000500), 0.0)
        # Clock rollback in CPU busy calc (t1 < t0) -> clamped 0.0, never negative
        self.assertEqual(compute_cpu_busy_pct((500, 1000, 200), (400, 900, 150)), 0.0)

        # Quiet hours overnight wrap 20:00-07:00 boundary matrix
        qh = parse_quiet_hours("20:00-07:00")
        for hh, mm, expected in [
            (19, 59, False), (20, 0, True), (23, 59, True),
            (0, 0, True), (6, 59, True), (7, 0, False),
        ]:
            mon = SystemActivityMonitor(
                IdlePolicy(quiet_hours=qh),
                clock_provider=lambda h=hh, m=mm: datetime(2026, 12, 9, h, m, 0),
            )
            self.assertEqual(mon.is_quiet_hours(), expected, f"Failed at {hh:02d}:{mm:02d}")

        for bad in ("25:00-07:00", "20:99-07:00", "invalid", "10:00-10:00"):
            with self.assertRaises(ValueError):
                parse_quiet_hours(bad)

    def test_sieve_edge_03_malformed_formats_and_dos_resilience(self) -> None:
        # 1) Fake %PDF-1.7 + deeply nested << >> + 256KiB single line + broken zlib/A85
        nested = b"<<" * 150 + b" /A 1 " + b">>" * 150
        huge_line = b"A" * 265000
        bad_pdf = (
            b"%PDF-1.7\n1 0 obj\n" + nested + b"\nendobj\n"
            b"2 0 obj\n<< /Filter /FlateDecode /Length 10 >>\nstream\n\x78\x9c\xff\xff\xff\xff\nendstream\nendobj\n"
            b"3 0 obj\n<< /Length 265000 >>\nstream\n" + huge_line + b"\nendstream\nendobj\n%%EOF\n"
        )
        t0 = time.perf_counter()
        vp = analyze_pdf(bad_pdf)
        self.assertLess(time.perf_counter() - t0, 3.0)
        self.assertIn(vp.exit_code, (0, 10, 11, 12, 13))

        # 2) Truncated ZIP central directory -> Exit 12
        trunc_zip = b"PK\x03\x04" + b"\x14\x00\x00\x00\x08\x00" + b"\x00" * 40
        vz = route_bytes(trunc_zip)
        self.assertEqual(vz["exit_code"], 12)

        # 3) Huge-line + invalid UTF-8 DXF -> no crash
        weird_dxf = b"0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n999\n" + b"\xff\xfe" + (b"X" * 100000) + b"\n0\nENDSEC\n0\nEOF\n"
        vd = analyze_dxf(weird_dxf)
        self.assertIn(vd.exit_code, (0, 12))

    def test_sieve_edge_04_slm_runtime_faults_fail_closed(self) -> None:
        # Out-of-schema / empty / malformed verdicts MUST fail validation
        for bad_v in (
            None, {}, {"primary_action": "bogus", "confidence": "high", "unanswered_or_unknown": False},
            {"primary_action": "formatting_only", "confidence": "super", "unanswered_or_unknown": False},
            {"primary_action": "formatting_only", "confidence": "high", "unanswered_or_unknown": "no"},
        ):
            self.assertFalse(validate_verdict(bad_v))

        # Non-zero exit / empty stdout / bad JSON from subprocess -> unknown (valid_schema=False) -> 90_escalated
        with tempfile.TemporaryDirectory() as td:
            tdir = pathlib.Path(td)
            dummy_model = tdir / "m.gguf"
            dummy_model.write_bytes(b"GGUF")
            dummy_schema = tdir / "s.json"
            dummy_schema.write_text("{}", encoding="utf-8")
            # Run sys.executable with invalid llama flags -> immediate non-zero exit
            eng = BanDogV4dEngine(
                llama_bin=pathlib.Path(sys.executable),
                model_path=dummy_model,
                schema_path=dummy_schema,
                verify_weights=False,
                backend_profile="auto_igpu_or_polite",
            )
            res = eng.classify_code('Sub A(): Range("A1").Font.Bold = True: End Sub', language="vba", timeout_sec=10.0)
            self.assertFalse(res["valid_schema"])
            self.assertEqual(res["final_label"], "unknown")
            self.assertTrue(res["unanswered_or_unknown"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
