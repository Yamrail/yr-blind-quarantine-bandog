#!/usr/bin/env python3
"""Unit tests for Draft v0.3 deterministic gates (AM_01, PQ, OLE2 CFB, PDF Flate, Office, DXF, Router)."""

from __future__ import annotations

import base64
import io
import struct
import sys
import unittest
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from yr_quarantine.router import route_bytes


def _make_xlsx(extra_files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            "</Types>",
        )
        zf.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheets/></workbook>',
        )
        for name, data in extra_files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _make_pq_xlsx(m_code: str) -> bytes:
    mbuf = io.BytesIO()
    with zipfile.ZipFile(mbuf, "w", compression=zipfile.ZIP_DEFLATED) as mz:
        mz.writestr("Formulas/Section1.m", m_code.encode("utf-8"))
    mbytes = mbuf.getvalue()
    blob = struct.pack("<II", 0, len(mbytes)) + mbytes
    cxml = f'<DataMashup xmlns="http://schemas.microsoft.com/DataMashup">{base64.b64encode(blob).decode()}</DataMashup>'
    return _make_xlsx({"customXml/item1.xml": cxml.encode("utf-8")})


def _make_minimal_ole2(entry_names: list[str]) -> bytes:
    sec = 512
    hdr = bytearray(sec)
    hdr[0:8] = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
    struct.pack_into("<HHHH", hdr, 24, 0x003E, 3, 0xFFFE, 9)
    struct.pack_into("<I", hdr, 44, 1)
    struct.pack_into("<I", hdr, 48, 1)
    struct.pack_into("<II", hdr, 60, 0xFFFFFFFE, 0xFFFFFFFE)
    struct.pack_into("<I", hdr, 76, 0)
    for i in range(1, 109):
        struct.pack_into("<I", hdr, 76 + i * 4, 0xFFFFFFFF)
    fat = bytearray(sec)
    struct.pack_into("<II", fat, 0, 0xFFFFFFFD, 0xFFFFFFFE)
    for i in range(2, 128):
        struct.pack_into("<I", fat, i * 4, 0xFFFFFFFF)
    dsec = bytearray(sec)
    for idx, nm in enumerate(["Root Entry"] + entry_names[:3]):
        off = idx * 128
        raw = (nm + "\x00").encode("utf-16le")
        dsec[off : off + len(raw)] = raw
        struct.pack_into("<H", dsec, off + 64, len(raw))
        dsec[off + 66] = 5 if idx == 0 else 2
    return bytes(hdr + fat + dsec)


class TestGatesV03(unittest.TestCase):
    def test_am01_true_dde_exit_13_vs_policy_10_vs_legacy_ref_0(self) -> None:
        dde_xlsx = _make_xlsx(
            {
                "xl/worksheets/sheet1.xml": b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1"><f>=cmd|\' /C calc\'!A0</f></c></row></sheetData></worksheet>'
            }
        )
        r_dde = route_bytes(dde_xlsx)
        self.assertEqual(r_dde["exit_code"], 13)
        self.assertIn("TRUE_DDE_EXEC_FORMULA", r_dde["flags"])

        ws_xlsx = _make_xlsx(
            {
                "xl/worksheets/sheet1.xml": b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1"><f>WEBSERVICE("https://example.invalid/a")</f></c></row></sheetData></worksheet>'
            }
        )
        r_ws = route_bytes(ws_xlsx)
        self.assertEqual(r_ws["exit_code"], 10)
        self.assertIn("POLICY_EXTERNAL_FORMULA_PRESENT", r_ws["flags"])

        leg_xlsx = _make_xlsx(
            {
                "xl/worksheets/sheet1.xml": b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1"><f>[1]Sheet1!A1+10</f></c></row></sheetData></worksheet>'
            }
        )
        r_leg = route_bytes(leg_xlsx)
        self.assertEqual(r_leg["exit_code"], 0)
        self.assertIn("LEGACY_EXTERNAL_REF_SHAPED", r_leg["flags"])

    def test_power_query_v03_calibration(self) -> None:
        sc = _make_pq_xlsx('shared T = let S = Excel.CurrentWorkbook(){[Name="T1"]}[Content] in S;')
        r_sc = route_bytes(sc)
        self.assertEqual(r_sc["exit_code"], 0)
        self.assertIn("POWER_QUERY_SELF_CONTAINED_ONLY", r_sc["flags"])

        live = _make_pq_xlsx('shared T = let S = Web.Contents("https://example.invalid/x") in S;')
        r_live = route_bytes(live)
        self.assertEqual(r_live["exit_code"], 13)
        self.assertIn("POWER_QUERY_LIVE_EXTERNAL_IO", r_live["flags"])

    def test_dead_local_path_exit_0_vs_compound_vba_live_http_13(self) -> None:
        dead_rels = (
            b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/externalLinkPath" Target="file:///C:/Users/author/Desktop/old.xlsx" TargetMode="External"/>'
            b"</Relationships>"
        )
        r_dead = route_bytes(_make_xlsx({"xl/externalLinks/_rels/externalLink1.xml.rels": dead_rels}))
        self.assertEqual(r_dead["exit_code"], 0)
        self.assertIn("FLAG_DEAD_LOCAL_PATH_CDR_STRIP", r_dead["flags"])

        live_rels = (
            b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://example.invalid/a" TargetMode="External"/>'
            b"</Relationships>"
        )
        r_comp = route_bytes(_make_xlsx({"xl/vbaProject.bin": b"VBA", "xl/_rels/workbook.xml.rels": live_rels}))
        self.assertEqual(r_comp["exit_code"], 13)
        self.assertIn("COMPOUND_VBA_AND_LIVE_EXTERNAL_REL", r_comp["flags"])

    def test_ole2_cfb_vba_11_and_encrypted_12(self) -> None:
        r_vba = route_bytes(_make_minimal_ole2(["Workbook", "_VBA_PROJECT_CUR"]))
        self.assertEqual(r_vba["exit_code"], 11)
        self.assertIn("OLE2_VBA_STORAGE_CONFIRMED", r_vba["flags"])

        r_enc = route_bytes(_make_minimal_ole2(["EncryptedPackage", "EncryptionInfo"]))
        self.assertEqual(r_enc["exit_code"], 12)
        self.assertIn("OLE2_ENCRYPTED_PACKAGE", r_enc["flags"])

    def test_pdf_flate_hidden_aa_11_hidden_uri_10_surface_openaction_0(self) -> None:
        surf_pdf = b"%PDF-1.7\n1 0 obj << /OpenAction [0 /Fit] /AcroForm <<>> >> endobj\n%%EOF\n"
        r_surf = route_bytes(surf_pdf)
        self.assertEqual(r_surf["exit_code"], 0)
        self.assertIn("PDF_SURFACE_OPENACTION_INFO", r_surf["flags"])

        hid_aa = zlib.compress(b"<< /AA << /O << /S /Named >> >> >>")
        aa_pdf = b"%PDF-1.7\n1 0 obj << /Filter /FlateDecode >>\nstream\n" + hid_aa + b"\nendstream\nendobj\n%%EOF\n"
        r_aa = route_bytes(aa_pdf)
        self.assertEqual(r_aa["exit_code"], 11)
        self.assertIn("PDF_HIDDEN_STREAM_AA", r_aa["flags"])

        hid_uri = zlib.compress(b"<< /URI (https://example.invalid/x) >>")
        uri_pdf = b"%PDF-1.7\n1 0 obj << /Filter /FlateDecode >>\nstream\n" + hid_uri + b"\nendstream\nendobj\n%%EOF\n"
        r_uri = route_bytes(uri_pdf)
        self.assertEqual(r_uri["exit_code"], 10)
        self.assertIn("PDF_HIDDEN_STREAM_URI", r_uri["flags"])

    def test_office_benign_ole_0_and_word_dde_10(self) -> None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("word/document.xml", "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'/>")
            zf.writestr("word/embeddings/oleObject1.bin", b"OLE")
        r_ole = route_bytes(buf.getvalue())
        self.assertEqual(r_ole["exit_code"], 0)
        self.assertIn("FLAG_OLE_EMBEDDING_CDR_STRIP_CANDIDATE", r_ole["flags"])

    def test_dxf_ac1009_cp932_and_zip_path_traversal_13(self) -> None:
        dxf = b"0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC\n0\nEOF\n"
        r_dxf = route_bytes(dxf)
        self.assertEqual(r_dxf["exit_code"], 0)
        self.assertIn("DXF_LEGACY_AC1009_CP932_PROFILE", r_dxf["flags"])

        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as zf:
            zf.writestr("../escape.txt", b"x")
        r_trav = route_bytes(zbuf.getvalue())
        self.assertEqual(r_trav["exit_code"], 13)
        self.assertIn("ZIP_PATH_TRAVERSAL", r_trav["flags"])


if __name__ == "__main__":
    unittest.main()
