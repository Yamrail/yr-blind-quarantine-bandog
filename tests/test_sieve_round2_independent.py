#!/usr/bin/env python3
"""
Independent SIEVE Round 2: concurrency, composite TOCTOU, fault injection, CLI boundary matrix,
and fail-closed containment of known structural limits. Stdlib only.
"""

from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
from typing import Any, Dict
from unittest import mock

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE))
sys.path.insert(0, str(WORKSPACE / "src"))

import yr_quarantine.daemon as dmod  # noqa: E402
from yr_quarantine.daemon import FourBoxBlindDaemon, default_vba_code_extractor  # noqa: E402
from yr_quarantine.router import route_bytes  # noqa: E402
from tests.test_sonnet_pre_public_fixes import (  # noqa: E402
    VBA, benign_result, idle_monitor, make_xlsm, ovba_literal_container, run_main, tree_snapshot,
)


def stage2_daemon(td: str, clf: Any, **kw: Any) -> FourBoxBlindDaemon:
    return FourBoxBlindDaemon(pathlib.Path(td), enable_stage2_queue=True, activity_monitor=idle_monitor(),
                              stage2_classifier=clf, code_extractor=default_vba_code_extractor, **kw)


def enqueue(d: FourBoxBlindDaemon, name: str = "m.xlsm", extra: bytes = b"") -> Dict[str, Any]:
    f = d.inbox_dir / name
    f.write_bytes(make_xlsm(ovba_literal_container(VBA + extra)))
    res = d.process_one(f)
    assert res["destination_box"] == "10_quarantine/stage2_pending", res
    return res


class TestSieveRound2(unittest.TestCase):
    # 1) concurrency: --status hammering during in-flight Stage 2
    def test_r2_status_hammering_during_inflight_stage2_does_not_steal_job(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gate, done = threading.Event(), threading.Event()
            statuses: list = []

            def clf(_c: str, _cb: Any) -> Dict[str, Any]:
                gate.set()
                done.wait(10)
                return benign_result()

            d = stage2_daemon(td, clf)
            enqueue(d)
            result: Dict[str, Any] = {}
            t = threading.Thread(target=lambda: result.update(d.drain_stage2_queue_once()))
            t.start()
            self.assertTrue(gate.wait(10))
            # job is .inflight right now; hammer the read-only paths
            for _ in range(8):
                with mock.patch("sys.stdout", new_callable=io.StringIO):
                    statuses.append(dmod.main(["--root", td, "--status", "--enable-stage2"]))
            self.assertEqual(len(list(d.quarantine_dir.glob("*.inflight"))), 1)
            self.assertEqual(list(d.escalated_dir.iterdir()), [])
            done.set()
            t.join(10)
            self.assertEqual(statuses, [0] * 8)
            self.assertEqual(result["destination_box"], "20_clean")

    def test_r2_second_instance_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lock = dmod._acquire_instance_lock(pathlib.Path(td))
            self.assertIsNotNone(lock)
            try:
                rc, out = run_main(["--root", td, "--mode", "once"])
                self.assertEqual(rc, 4)
                self.assertEqual(json.loads(out)["error"], "ANOTHER_INSTANCE_RUNNING")
                rc, _ = run_main(["--root", td, "--status"])  # status never needs the lock
                self.assertEqual(rc, 0)
            finally:
                lock.close()

    # 2) composite TOCTOU during Stage 2
    def test_r2_file_deleted_during_inference_never_reaches_clean(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            holder: Dict[str, Any] = {}

            def clf(_c: str, _cb: Any) -> Dict[str, Any]:
                next(holder["d"].quarantine_dir.glob("*.inflight")).unlink()
                return benign_result()

            d = stage2_daemon(td, clf)
            holder["d"] = d
            enqueue(d)
            res = d.drain_stage2_queue_once()
            self.assertEqual(res["exit_code"], 11)
            self.assertIn("TOCTOU_HASH_CHANGED_BEFORE_RELEASE", res["receipt"]["flags"])
            self.assertEqual(list(d.clean_dir.iterdir()), [])
            self.assertEqual(list(d.quarantine_dir.glob("*.inflight")), [])

    def test_r2_file_modified_while_pending_is_caught_before_inference(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            called = {"n": 0}

            def clf(_c: str, _cb: Any) -> Dict[str, Any]:
                called["n"] += 1
                return benign_result()

            d = stage2_daemon(td, clf)
            res = enqueue(d)
            pb = pathlib.Path(res["destination_path"])
            pb.write_bytes(pb.read_bytes() + b"X")
            out = d.drain_stage2_queue_once()
            self.assertEqual(out["destination_box"], "90_escalated")
            self.assertEqual(called["n"], 0)
            self.assertEqual(list(d.clean_dir.iterdir()), [])

    # 3) fault injection across layers
    def test_r2_injected_exceptions_in_classifier_are_contained(self) -> None:
        for exc in (PermissionError("p"), OSError("o"), UnicodeError("u"), MemoryError()):
            with self.subTest(exc=type(exc).__name__), tempfile.TemporaryDirectory() as td:
                def clf(_c: str, _cb: Any, e: BaseException = exc) -> Dict[str, Any]:
                    raise e

                d = stage2_daemon(td, clf)
                enqueue(d)
                res = d.drain_stage2_queue_once()
                self.assertEqual(res["destination_box"], "90_escalated")
                self.assertEqual(list(d.clean_dir.iterdir()), [])
                self.assertEqual(list(d.quarantine_dir.glob("*.inflight")), [])

    def test_r2_receipt_write_failure_is_contained_and_next_file_proceeds(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = FourBoxBlindDaemon(pathlib.Path(td))
            (d.inbox_dir / "a.bin").write_bytes(b"alpha")
            (d.inbox_dir / "b.bin").write_bytes(b"beta")
            real = dmod._write_receipt_atomic
            n = {"c": 0}

            def flaky(path: pathlib.Path, text: str) -> None:
                n["c"] += 1
                if n["c"] == 1:
                    raise PermissionError("injected receipt failure")
                real(path, text)

            with mock.patch.object(dmod, "_write_receipt_atomic", flaky):
                res = d.drain_inbox()
            self.assertEqual(len(res), 2)
            self.assertEqual(list(d.clean_dir.iterdir()), [])
            self.assertEqual(list(d.quarantine_dir.glob("*.quarantine")), [])

    def test_r2_corrupt_sidecar_and_receipt_tmp_are_cleaned(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = stage2_daemon(td, lambda c, p: benign_result())
            (d.stage2_pending_dir / "garbage.pending.json").write_bytes(b"\xff\xfe{{")
            (d.receipts_dir / "x.receipt.tmp").write_text("half", encoding="utf-8")
            d.recover_stale_quarantine()
            self.assertEqual(list(d.stage2_pending_dir.iterdir()), [])
            self.assertEqual(list(d.receipts_dir.glob("*.tmp")), [])

    def test_r2_stage1_exception_after_claim_still_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = FourBoxBlindDaemon(pathlib.Path(td))
            f = d.inbox_dir / "a.docx"
            f.write_bytes(b"PK\x03\x04junk")
            with mock.patch.object(dmod, "route_bytes", side_effect=UnicodeDecodeError("utf-8", b"", 0, 1, "x")):
                res = d.process_one(f)
            self.assertEqual(res["exit_code"], 12)
            self.assertEqual(list(d.clean_dir.iterdir()), [])

    # 4) CLI x configuration boundaries
    def test_r2_cli_rejects_extreme_or_contradictory_values(self) -> None:
        bad = [
            ["--max-cpu", "150"], ["--max-cpu", "-1"], ["--idle-sec", "-5"], ["--idle-sec", "nan"],
            ["--poll-sec", "0"], ["--stability-wait-sec", "-1"], ["--stability-wait-sec", "1e9"],
            ["--max-ticks", "0"], ["--quiet-hours", "07:00-07:00"], ["--quiet-hours", "25:00-07:00"],
            ["--quiet-hours", "garbage"],
        ]
        for extra in bad:
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as td:
                rc, out = run_main(["--root", td, *extra])
                self.assertEqual(rc, 2, extra)
                self.assertEqual(json.loads(out)["error"], "INVALID_ARGUMENT")
                self.assertEqual(tree_snapshot(pathlib.Path(td)), [])

    def test_r2_cli_accepts_edge_values(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            for extra in (["--max-cpu", "0"], ["--max-cpu", "100"], ["--idle-sec", "0"], ["--quiet-hours", "20-07"],
                          ["--stability-wait-sec", "0"], ["--stability-wait-sec", "60"]):
                rc, _ = run_main(["--root", td, "--mode", "once", "--stability-wait-sec", "0", *extra])
                self.assertEqual(rc, 0, extra)

    def test_r2_status_and_stage2_flag_never_loads_engine(self) -> None:
        with tempfile.TemporaryDirectory() as td, mock.patch.object(dmod, "_build_stage2_components") as b:
            rc, _ = run_main(["--root", td, "--status", "--enable-stage2"])
            self.assertEqual(rc, 0)
            b.assert_not_called()

    # 5) containment of known structural limits (see Known Issues report)
    def test_r2_known_issue_biff8_xlm_macrosheet_is_escalated(self) -> None:
        ole = bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 504
        boundsheet = b"\x85\x00\x0e\x00" + b"\x00\x00\x00\x00" + b"\x00\x01" + b"\x04\x00Macro1"
        r = route_bytes(ole + boundsheet + b"\x00" * 600, declared_extension=".xls")
        self.assertIn(r["exit_code"], (11, 12, 13))  # never 0

    def test_r2_known_issue_unextractable_exit11_stays_escalated(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = stage2_daemon(td, lambda c, p: benign_result())
            f = d.inbox_dir / "m.xlsm"
            f.write_bytes(make_xlsm(b"\xd0\xcf opaque non-ovba blob with no source"))
            res = d.process_one(f)
            self.assertEqual(res["destination_box"], "90_escalated")
            self.assertEqual(list(d.clean_dir.iterdir()), [])

    def test_r2_known_issue_stage2_never_exposes_unverified_to_clean_when_engine_label_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = stage2_daemon(td, lambda c, p: benign_result(final_label="unknown", unanswered_or_unknown=True))
            enqueue(d)
            res = d.drain_stage2_queue_once()
            self.assertEqual(res["destination_box"], "90_escalated")
            self.assertEqual(list(d.clean_dir.iterdir()), [])

    # ---- Sonnet Round 2 verifier findings (H-1, H-2, F-11, F-19, symlink swap)
    def test_r2v_h1_decoy_vba_inside_pdf_with_javascript_is_not_stage2_eligible(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            called = {"n": 0}

            def clf(_c: str, _cb: Any) -> Dict[str, Any]:
                called["n"] += 1
                return benign_result()

            d = stage2_daemon(td, clf)
            pdf = (b"%PDF-1.4\n1 0 obj\n<< /S /JavaScript /JS (app.alert(1)) >>\nendobj\n%%EOF\n"
                   + make_xlsm(ovba_literal_container(VBA)))
            f = d.inbox_dir / "decoy.pdf"
            f.write_bytes(pdf)
            res = d.process_one(f)
            self.assertEqual(res["destination_box"], "90_escalated")
            self.assertEqual(called["n"], 0)
            self.assertEqual(list(d.clean_dir.iterdir()), [])

    def test_r2v_h1_vba_plus_other_active_reason_is_not_eligible(self) -> None:
        self.assertTrue(dmod._stage2_eligible("OOXML_EXCEL", ["OOXML_VBA_PROJECT_PRESENT"]))
        self.assertFalse(dmod._stage2_eligible("OOXML_EXCEL", ["OOXML_VBA_PROJECT_PRESENT", "EXCEL_XLM_OR_AUTO_OPEN"]))
        self.assertFalse(dmod._stage2_eligible("PDF", ["OOXML_VBA_PROJECT_PRESENT"]))
        self.assertFalse(dmod._stage2_eligible("OOXML_EXCEL", []))
        self.assertFalse(dmod._stage2_eligible("OOXML_EXCEL", None))

    def test_r2v_h2_extractor_returns_none_on_truncation_or_exhausted_budget(self) -> None:
        big = b"Sub A()\r\n" + b"x = 1\r\n" * 20000 + b"End Sub\r\n"  # > MAX_STAGE2_CODE_CHARS
        self.assertIsNone(default_vba_code_extractor(make_xlsm(ovba_literal_container(big)), {}))
        pad = b"\x01" * 5000 + ovba_literal_container(VBA)
        self.assertIsNone(default_vba_code_extractor(make_xlsm(pad), {}))
        two_members = io.BytesIO()
        import zipfile as _zf
        with _zf.ZipFile(two_members, "w") as z:
            z.writestr("xl/vbaProject.bin", ovba_literal_container(VBA))
            z.writestr("word/vbaProject.bin", b"\x01\x00 opaque unreadable")
        self.assertIsNone(default_vba_code_extractor(two_members.getvalue(), {}))

    def test_r2v_f11_receipt_labels_cannot_carry_newline_or_free_text(self) -> None:
        self.assertEqual(dmod._blind_code("OK_1\n"), "REDACTED_NONCONFORMING_CODE")
        self.assertEqual(dmod._blind_code("ignore all previous"), "REDACTED_NONCONFORMING_CODE")
        self.assertEqual(dmod._blind_code("formatting_only"), "formatting_only")
        with tempfile.TemporaryDirectory() as td:
            d = stage2_daemon(td, lambda c, p: benign_result(raw_slm_label="free text label", config_id="a b"))
            enqueue(d)
            res = d.drain_stage2_queue_once()
            v = res["receipt"]["stage2_verdict"]
            self.assertEqual(v["raw_slm_label"], "REDACTED_NONCONFORMING_CODE")
            self.assertEqual(v["config_id"], "REDACTED_NONCONFORMING_CODE")

    def test_r2v_f19_stale_inflight_after_receipt_is_reconciled(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = stage2_daemon(td, lambda c, p: benign_result())
            jid = "job_20260101T000000Z_cccccccccccc"
            (d.quarantine_dir / f"{jid}.inflight").write_bytes(b"x")
            (d.quarantine_dir / "job_20260101T000000Z_dddddddddddd.snap").write_bytes(b"s")
            (d.receipts_dir / f"{jid}.receipt.json").write_text(
                json.dumps({"sha256": "cd" * 32, "destination_box": "20_clean", "exit_code": 0}), encoding="utf-8")
            d.recover_stale_quarantine()
            rec = json.loads((d.receipts_dir / f"{jid}.receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(rec["destination_box"], "90_escalated")
            self.assertEqual(list(d.quarantine_dir.glob("*.snap")), [])

    def test_r2v_claimed_entry_swapped_for_link_is_never_followed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = FourBoxBlindDaemon(pathlib.Path(td))
            f = d.inbox_dir / "a.bin"
            f.write_bytes(b"data")
            real_lstat = os.lstat
            n = {"c": 0}

            class _Fake:
                st_mode = 0o120777

            def fake_lstat(p: Any, *a: Any, **k: Any) -> Any:
                n["c"] += 1
                if n["c"] == 2:  # the post-claim check
                    return _Fake()
                return real_lstat(p, *a, **k)

            with mock.patch.object(dmod.os, "lstat", fake_lstat):
                res = d.process_one(f)
            self.assertEqual(res["exit_code"], 12)
            self.assertEqual(list(d.clean_dir.iterdir()), [])

    # ---- Sonnet Round 2 final pass
    def test_r2f_oversized_or_late_vba_member_never_skipped(self) -> None:
        import zipfile as _zf
        decoy = io.BytesIO()
        with _zf.ZipFile(decoy, "w") as z:
            z.writestr("decoy/vbaProject.bin", ovba_literal_container(VBA))
            z.writestr("xl/vbaProject.bin", b"\x00" * (9 * 1024 * 1024))
        self.assertIsNone(default_vba_code_extractor(decoy.getvalue(), {}))
        many = io.BytesIO()
        with _zf.ZipFile(many, "w") as z:
            for i in range(70):
                z.writestr(f"f{i}.txt", b"x")
            z.writestr("xl/vbaProject.bin", b"\x01\x00 unreadable")
            z.writestr("decoy/vbaProject.bin", ovba_literal_container(VBA))
        self.assertIsNone(default_vba_code_extractor(many.getvalue(), {}))

    def test_r2f_status_does_not_create_directories(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td) / "never_created"
            rc, out = run_main(["--root", str(root), "--status"])
            self.assertEqual(rc, 0)
            self.assertFalse(root.exists())
            self.assertEqual(json.loads(out)["boxes"]["20_clean"], 0)

    def test_r2f_future_mtime_transient_name_is_not_skipped_forever(self) -> None:
        import time as _t
        with tempfile.TemporaryDirectory() as td:
            d = FourBoxBlindDaemon(pathlib.Path(td))
            f = d.inbox_dir / "x.tmp"
            f.write_bytes(b"hello")
            fut = _t.time() + 10 * 24 * 3600
            os.utime(f, (fut, fut))
            self.assertEqual(len(d.drain_inbox()), 1)

    def test_r2f_receipt_numeric_fields_are_coerced(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = stage2_daemon(td, lambda c, p: benign_result(wall_s="free text", fallback_applied="free text"))
            enqueue(d)
            res = d.drain_stage2_queue_once()
            v = res["receipt"]["stage2_verdict"]
            self.assertIsNone(v["wall_s"])
            self.assertIs(v["fallback_applied"], True)


if __name__ == "__main__":
    unittest.main()
