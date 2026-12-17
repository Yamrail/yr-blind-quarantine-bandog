#!/usr/bin/env python3
"""
End-to-End Integration Tests:
  1. Four-box atomic move & zero intermediate exposure in 20_clean/
  2. Immutable yr.blind_quarantine.override.v1 SHA-256 chain & tamper detection
  3. Replay E2E across all 37 real Round 3 infra specimens + 2 synthetic PQ specimens
  4. Blind-log probe zero leakage verification (LEAKS == 0)
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from yr_quarantine.daemon import FourBoxBlindDaemon
from yr_quarantine.override import create_override_receipt, verify_override_chain

R3_DIR = ROOT.parent / "infra_corpus_survey_r3_20261208"


class TestFourBoxDaemonAndE2E(unittest.TestCase):
    def test_four_box_atomic_move_and_zero_clean_exposure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            daemon = FourBoxBlindDaemon(Path(tmp))
            dxf = b"0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC\n0\nEOF\n"
            in_file = daemon.inbox_dir / "secret_client_drawing_name.dxf"
            in_file.write_bytes(dxf)

            clean_count_during_quarantine = []

            def _hook(job_id: str) -> None:
                clean_count_during_quarantine.append(len(list(daemon.clean_dir.iterdir())))
                self.assertTrue((daemon.quarantine_dir / f"{job_id}.quarantine").is_file())
                self.assertFalse(in_file.exists())

            res = daemon.process_one(in_file, on_quarantine_hook=_hook)
            self.assertEqual(clean_count_during_quarantine, [0])
            self.assertEqual(res["exit_code"], 0)
            self.assertEqual(res["destination_box"], "20_clean")
            self.assertEqual(len(list(daemon.clean_dir.iterdir())), 1)
            self.assertEqual(len(list(daemon.quarantine_dir.iterdir())), 0)
            # Blind receipt must NEVER leak original filename
            receipt_text = Path(res["receipt_path"]).read_text(encoding="utf-8")
            self.assertNotIn("secret_client_drawing_name", receipt_text)

    def test_override_receipt_sha256_chain_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            daemon = FourBoxBlindDaemon(Path(tmp))
            bad_html = daemon.inbox_dir / "bad.pdf"
            bad_html.write_bytes(b"<!DOCTYPE html><html><title>404</title></html>")
            res = daemon.process_one(bad_html)
            self.assertEqual(res["exit_code"], 12)
            self.assertEqual(res["destination_box"], "90_escalated")

            parent_rp = Path(res["receipt_path"])
            ov_path = daemon.receipts_dir / f"{res['job_id']}.override.json"
            create_override_receipt(
                parent_rp,
                operator_id="op_yamrail_01",
                reason_one_line="Verified test artifact override approved by human gate",
                out_path=ov_path,
            )
            ok, msg = verify_override_chain(parent_rp, ov_path)
            self.assertTrue(ok, msg)

            # Immutability: second creation at same path fails
            with self.assertRaises(FileExistsError):
                create_override_receipt(
                    parent_rp,
                    operator_id="op_yamrail_01",
                    reason_one_line="Duplicate",
                    out_path=ov_path,
                )

            # Tamper detection: modifying override invalidates chain
            tampered = json.loads(ov_path.read_text(encoding="utf-8"))
            tampered["operator_id"] = "attacker"
            ov_path.write_text(json.dumps(tampered), encoding="utf-8")
            ok_t, msg_t = verify_override_chain(parent_rp, ov_path)
            self.assertFalse(ok_t)
            self.assertEqual(msg_t, "OVERRIDE_SELF_SHA256_TAMPERED")

    def test_full_replay_r3_and_synthetic_corpus_with_blind_log_check(self) -> None:
        corpus_files = sorted((R3_DIR / "corpus").glob("*"))
        synth_files = sorted((R3_DIR / "synthetic").glob("*"))
        all_inputs = [p for p in corpus_files + synth_files if p.is_file()]
        self.assertEqual(len(all_inputs), 39)

        # Extract internal probe strings from Excel corpus for blind-log verification
        probes: list[str] = []
        for fp in corpus_files:
            if fp.suffix == ".bin_zip":
                try:
                    with zipfile.ZipFile(fp, "r") as zf:
                        for zi in zf.infolist():
                            if zi.filename.lower() == "xl/sharedstrings.xml" and zi.file_size < 1024 * 1024:
                                raw = zf.read(zi).decode("utf-8", errors="ignore")
                                for m in re.findall(r"<t[^>]*>([^<]{18,48})</t>", raw):
                                    cand = m.strip()
                                    if cand and not cand.startswith("http") and cand not in probes:
                                        probes.append(cand)
                                        if len(probes) >= 20:
                                            break
                except Exception:
                    pass
            if len(probes) >= 20:
                break
        self.assertGreaterEqual(len(probes), 10)

        with tempfile.TemporaryDirectory() as tmp:
            daemon = FourBoxBlindDaemon(Path(tmp))
            for idx, src in enumerate(all_inputs, 1):
                dst = daemon.inbox_dir / f"in_{idx:03d}{src.suffix}"
                shutil.copy2(src, dst)

            results = daemon.drain_inbox()
            self.assertEqual(len(results), 39)
            self.assertEqual(len(list(daemon.inbox_dir.iterdir())), 0)
            self.assertEqual(len(list(daemon.quarantine_dir.iterdir())), 0)

            dist: dict[int, int] = {}
            all_receipt_text = []
            for r in results:
                ec = r["exit_code"]
                dist[ec] = dist.get(ec, 0) + 1
                all_receipt_text.append(Path(r["receipt_path"]).read_text(encoding="utf-8"))

            # Verify synthetic PQ calibration: SELF_CONTAINED_ONLY=0, LIVE_EXTERNAL_IO=13
            # Plus R3_002 (VBA + LIVE_HTTP_URL) = 13 -> total Exit 13 == 2
            self.assertEqual(dist.get(13, 0), 2, f"Unexpected exit dist: {dist}")
            # R3_023 (hidden /AA) -> Exit 11
            self.assertGreaterEqual(dist.get(11, 0), 1, f"Unexpected exit dist: {dist}")
            # R3_035 (/ObjStm /Link /URI): R002 pdf_2 classifies benign /ObjStm Link URI as INFO (Exit 0);
            # non-ObjStm hidden /URI remains Exit 10 (covered in test_gates_v03, test_gates_v031, test_pdf_r002_closure).
            has_objstm_uri_info = any("PDF_OBJSTM_LINK_URI_INFO" in t for t in all_receipt_text)
            self.assertTrue(
                dist.get(10, 0) >= 1 or has_objstm_uri_info,
                f"Unexpected exit dist (neither Exit 10 nor PDF_OBJSTM_LINK_URI_INFO): {dist}",
            )

            # Blind-log zero leakage check across all 39 receipts
            blob = "\n".join(all_receipt_text)
            leaks = [p for p in probes if p in blob]
            self.assertEqual(leaks, [], f"Blind log leaked {len(leaks)} probe(s)")
            print(f"[E2E_REPLAY] total=39 exit_dist={dist} probes={len(probes)} leaks=0", flush=True)


if __name__ == "__main__":
    unittest.main()
