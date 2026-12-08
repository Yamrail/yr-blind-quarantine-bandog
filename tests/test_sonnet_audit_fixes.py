#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Sonnet Adversarial Audit Regression Tests (SA-01..SA-17)
Verifies every ACCEPT_AND_FIX finding from Round 1 Sonnet Audit with concrete PoCs.
Python 3.11+ stdlib only.
"""

from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE / "src"))

from yr_bandog.guardrails import apply_m1_monotonic_gate, prepare_m3_m2_payload  # noqa: E402
from yr_quarantine.common import classify_magic_bytes, walk_ole2_cfb  # noqa: E402
from yr_quarantine.daemon import FourBoxBlindDaemon, parse_quiet_hours  # noqa: E402
from yr_quarantine.office_gate import analyze_office_ooxml  # noqa: E402
from yr_quarantine.override import create_override_receipt  # noqa: E402
from yr_quarantine.pdf_gate import analyze_pdf  # noqa: E402
from yr_quarantine.router import route_bytes  # noqa: E402
from yr_quarantine.scheduler import IdlePolicy, SystemActivityMonitor  # noqa: E402


class TestSonnetAuditFixes(unittest.TestCase):
    def test_h1_corrupt_or_encrypted_zip_fails_closed_without_crashing_daemon(self) -> None:
        # Build a ZIP with a corrupted member payload
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("a.txt", b"hello world" * 10)
        raw = bytearray(buf.getvalue())
        # Corrupt compressed data byte
        idx = raw.find(b"a.txt")
        raw[idx + 6] ^= 0xFF
        with tempfile.TemporaryDirectory() as td:
            d = FourBoxBlindDaemon(pathlib.Path(td))
            f = d.inbox_dir / "corrupt.zip"
            f.write_bytes(bytes(raw))
            res = d.process_one(f)
            self.assertEqual(res["exit_code"], 12)
            self.assertEqual(res["destination_box"], "90_escalated")
            self.assertTrue(pathlib.Path(res["receipt_path"]).is_file())
            self.assertEqual(len(list(d.quarantine_dir.iterdir())), 0)

    def test_h3_chr_5000_digits_and_stage2_exception_fail_closed_with_receipt(self) -> None:
        # Chr(<5000 digits>) must NOT raise ValueError
        evil_code = f'Sub X()\n  s = Chr({"9" * 5000})\nEnd Sub'
        prep = prepare_m3_m2_payload(evil_code, language="vba")
        self.assertIsNotNone(prep.framed_text)

        # Stage 2 classifier crash must fail closed to 90_escalated + emit receipt + leave 0 inflight
        mon = SystemActivityMonitor(
            IdlePolicy(min_idle_seconds=0.0, max_cpu_busy_pct=100.0),
            idle_provider=lambda: 999.0,
            cpu_provider=lambda: 1.0,
        )
        with tempfile.TemporaryDirectory() as td:
            def boom(_code, _pcb):
                raise RuntimeError("simulated classifier crash")

            d = FourBoxBlindDaemon(
                pathlib.Path(td),
                enable_stage2_queue=True,
                activity_monitor=mon,
                stage2_classifier=boom,
                code_extractor=lambda _b, _m: "Sub A(): End Sub",
            )
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("[Content_Types].xml", "<Types/>")
                zf.writestr("xl/workbook.xml", "<workbook/>")
                zf.writestr("xl/vbaProject.bin", b"VBA")
            f = d.inbox_dir / "s2.xlsm"
            f.write_bytes(buf.getvalue())
            d.process_one(f)
            r = d.drain_stage2_queue_once()
            self.assertEqual(r["status"], "COMPLETED")
            self.assertEqual(r["destination_box"], "90_escalated")
            self.assertTrue(pathlib.Path(r["receipt_path"]).is_file())
            self.assertEqual(d.pending_stage2_count(), 0)

    def test_h4_pdf_hex_escaped_names_caught(self) -> None:
        pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /OpenAction << /S /J#61vaScript /#4AS (app.alert(1)) >> >>\nendobj\n%%EOF\n"
        v = analyze_pdf(pdf)
        self.assertEqual(v.exit_code, 11)
        self.assertIn("PDF_HIGH_RISK_TOKEN:/JavaScript", v.flags)

    def test_h5_pdf_embeddedfile_and_unsupported_lzw_filter_fail_closed(self) -> None:
        pdf_emb = b"%PDF-1.4\n1 0 obj\n<< /Type /EmbeddedFile /Length 4 >>\nstream\nMZ..\nendstream\nendobj\n%%EOF\n"
        v1 = analyze_pdf(pdf_emb)
        self.assertEqual(v1.exit_code, 11)
        self.assertIn("PDF_HIGH_RISK_TOKEN:/EmbeddedFile", v1.flags)

        pdf_lzw = b"%PDF-1.4\n1 0 obj\n<< /Filter /LZWDecode /Length 4 >>\nstream\n\x80\x00\x00\x00\nendstream\nendobj\n%%EOF\n"
        v2 = analyze_pdf(pdf_lzw)
        self.assertEqual(v2.exit_code, 12)
        self.assertIn("PDF_UNSUPPORTED_STREAM_FILTER", v2.flags)

        # H5 final fix: (obj) substring after /Filter AND >64 KiB padding MUST both be caught
        import base64, zlib
        payload = base64.a85encode(zlib.compress(b"<< /S /JavaScript /JS (app.alert(1)) >>"), adobe=True)
        pad_obj = b" /X (obj) /Pad (" + (b"A" * 5200) + b")"
        pdf_padded = (
            b"%PDF-1.4\n1 0 obj\n<< /Filter [/ASCII85Decode /FlateDecode]" + pad_obj
            + f" /Length {len(payload)} >>\nstream\n".encode("ascii")
            + payload + b"\nendstream\nendobj\n%%EOF\n"
        )
        v3 = analyze_pdf(pdf_padded)
        self.assertEqual(v3.exit_code, 11)
        self.assertIn("PDF_HIGH_RISK_TOKEN:/JavaScript", v3.flags)

        pad_70k = b" /Pad (" + (b"B" * 70000) + b")"
        pdf_70k = (
            b"%PDF-1.4\n1 0 obj\n<< /Filter [/ASCII85Decode /FlateDecode]" + pad_70k
            + f" /Length {len(payload)} >>\nstream\n".encode("ascii")
            + payload + b"\nendstream\nendobj\n%%EOF\n"
        )
        v4 = analyze_pdf(pdf_70k)
        self.assertIn(v4.exit_code, (11, 12))

    def test_h7_office_embedded_exe_blocked_exit_13(self) -> None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("word/document.xml", "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'/>")
            zf.writestr("word/embeddings/evil.bin", b"MZ\x90\x00" + b"\x00" * 64)
        v = analyze_office_ooxml(buf.getvalue(), "OOXML_WORD")
        self.assertEqual(v.exit_code, 13)
        self.assertIn("OOXML_EMBEDDED_EXECUTABLE", v.flags)

    def test_h8_malformed_ole2_cfb_fails_closed_exit_12(self) -> None:
        # Valid OLE2 header magic + sector_shift=9, but first_dir_sec points past EOF -> unreadable sector
        hdr = bytearray(512)
        hdr[0:8] = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
        hdr[30:32] = (9).to_bytes(2, "little")
        hdr[48:52] = (999).to_bytes(4, "little")
        res = walk_ole2_cfb(bytes(hdr))
        self.assertFalse(res["cfb_parsed"])
        rv = route_bytes(bytes(hdr))
        self.assertEqual(rv["exit_code"], 12)

    def test_h9_pe_elf_dxf_polyglot_blocked_exit_13(self) -> None:
        poly = b"MZ\x90\x00" + b"\x00" * 60 + b"\n0\nSECTION\n2\nHEADER\n0\nENDSEC\n0\nEOF\n"
        self.assertEqual(classify_magic_bytes(poly), "HOSTILE_EXECUTABLE")
        rv = route_bytes(poly)
        self.assertEqual(rv["exit_code"], 13)

    def test_m3_quiet_hours_minute_precision_and_reject_equal(self) -> None:
        self.assertEqual(parse_quiet_hours("07:00-07:30"), (420, 450))
        with self.assertRaises(ValueError):
            parse_quiet_hours("07:00-07:00")
        mon = SystemActivityMonitor(
            IdlePolicy(quiet_hours=(420, 450)),
            clock_provider=lambda: datetime(2026, 12, 9, 7, 15, 0),
        )
        self.assertTrue(mon.is_quiet_hours())
        mon2 = SystemActivityMonitor(
            IdlePolicy(quiet_hours=(420, 450)),
            clock_provider=lambda: datetime(2026, 12, 9, 7, 45, 0),
        )
        self.assertFalse(mon2.is_quiet_hours())

    def test_m4_word_split_instrtext_dde_caught(self) -> None:
        buf = io.BytesIO()
        doc_xml = (
            "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'>"
            "<w:body><w:p><w:r><w:instrText>DD</w:instrText></w:r>"
            "<w:r><w:instrText>EAUTO c:\\windows\\system32\\cmd.exe</w:instrText></w:r></w:p></w:body>"
            "</w:document>"
        )
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("word/document.xml", doc_xml)
        v = analyze_office_ooxml(buf.getvalue(), "OOXML_WORD")
        self.assertEqual(v.exit_code, 10)
        self.assertIn("WORD_DDE_FIELD_CODE", v.flags)

    def test_m5_m6_vba_prescan_and_file_write_m1_gate(self) -> None:
        code = 'Sub Evil()\n  Shell("cmd.exe /c calc")\nEnd Sub'
        prep = prepare_m3_m2_payload(code, language="vba")
        self.assertTrue(prep.stage1_internal_signals["exec_api_name"])

        fw_code = 'Sub Dump()\n  Open "out.txt" For Output As #1\nEnd Sub'
        prep2 = prepare_m3_m2_payload(fw_code, language="vba")
        self.assertTrue(prep2.stage1_internal_signals["file_write_api_name"])
        gated = apply_m1_monotonic_gate(
            {"primary_action": "formatting_only", "confidence": "high", "unanswered_or_unknown": False},
            prep2.stage1_internal_signals,
        )
        self.assertTrue(gated["gate_applied"])
        self.assertEqual(gated["primary_action"], "unknown")

    def test_m7_override_atomic_exclusive_create(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "parent.json"
            p.write_text(json.dumps({"job_id": "j1", "exit_code": 12, "flags": []}), encoding="utf-8")
            out = pathlib.Path(td) / "ov.json"
            create_override_receipt(p, operator_id="op1", reason_one_line="ok", out_path=out)
            with self.assertRaises(FileExistsError):
                create_override_receipt(p, operator_id="op1", reason_one_line="dup", out_path=out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
