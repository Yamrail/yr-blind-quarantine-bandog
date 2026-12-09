#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Excel Gate (Draft v0.3 + AM_01)
Supports OOXML (.xlsx/.xlsm) and OLE2 (.xls) via Python stdlib only.

Key v0.3 / AM_01 rules:
  - True DDE exec (=cmd|, =powershell|, =mshta|, =wscript|, =cscript|, =msexcel|, etc.) -> Exit 13
  - WEBSERVICE / RTD / CALL / REGISTER.ID / formula UNC literal -> Exit 10
  - Legacy external workbook ref -> LEGACY_EXTERNAL_REF_SHAPED (no false positive Exit 10/13)
  - DEAD_LOCAL_PATH external link -> FLAG_DEAD_LOCAL_PATH_CDR_STRIP (Exit 0)
  - Power Query SELF_CONTAINED_ONLY -> Exit 0; LIVE_EXTERNAL_IO -> Exit 13; OBFUSCATED_OR_UNPARSEABLE -> Exit 12
  - VBA + LIVE HTTP/UNC co-occurrence -> Exit 13; standalone VBA / XLM / Auto_Open -> Exit 11
  - OLE2 CFB walker: _VBA_PROJECT_CUR/Macros -> Exit 11; EncryptedPackage -> Exit 12
"""

from __future__ import annotations

import base64
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, Optional

from .language_gate import LanguageQuarantinePolicy
from .ooxml_channels import apply_ooxml_channel_verdict
from .common import (
    GateVerdict,
    classify_external_relationship,
    decode_zip_member_name,
    inspect_zip_safety,
    is_executable_magic,
    walk_ole2_cfb,
)

# AM_01: True DDE execution formulas -> Exit 13
TRUE_DDE_EXEC_RE = re.compile(
    r"""^\s*[=+\-@]?\s*(?:cmd|powershell|pwsh|mshta|wscript|cscript|msexcel|msword|msaccess|rundll32|regsvr32|certutil|bitsadmin|dde)\s*\|""",
    re.IGNORECASE,
)
GENERIC_DDE_PIPE_BANG_RE = re.compile(
    r"""^\s*[=+\-@]?\s*([A-Za-z0-9_.\\/-]+)\s*\|\s*['"][^'"]+['"]\s*!"""
)

# Policy external-reach formulas -> Exit 10
POLICY_EXT_FORMULA_RE = re.compile(
    r"""\b(?:WEBSERVICE|RTD|CALL|REGISTER\.ID)\s*\(""",
    re.IGNORECASE,
)
FORMULA_UNC_RE = re.compile(r"""['"]\\\\[^\\'"]+\\[^\\'"]+""")
LEGACY_EXT_REF_RE = re.compile(
    r"""(?:\[\d+\]|\[[^\]]+\.(?:xlsx?|xlsm|xlsb)\]|[A-Za-z]:\\[^!]+!)""",
    re.IGNORECASE,
)

# Power Query (M language) I/O classifiers
PQ_LIVE_IO_RE = re.compile(
    r"\b(?:Web\.Contents|Web\.Page|OData\.Feed|Sql\.Database|Sql\.Databases|"
    r"SharePoint\.Files|SharePoint\.Tables|SharePoint\.Contents|"
    r"File\.Contents|Folder\.Files|Oracle\.Database|MySQL\.Database|"
    r"PostgreSQL\.Database|Odbc\.DataSource|Odbc\.Query|OleDb\.DataSource|"
    r"ActiveDirectory\.Domains|Exchange\.Contents|SapHana\.Database|"
    r"AzureStorage\.Blobs|Python\.Execute|R\.Execute)\b"
)
PQ_SELF_CONTAINED_RE = re.compile(
    r"\b(?:Excel\.CurrentWorkbook|Table\.|List\.|Record\.|Text\.|Number\.|Date\.)"
)


def classify_formula(formula_text: str) -> str:
    f = (formula_text or "").strip()
    if not f:
        return "NORMAL"
    if TRUE_DDE_EXEC_RE.search(f):
        return "TRUE_DDE_EXEC"
    m = GENERIC_DDE_PIPE_BANG_RE.search(f)
    if m and "[" not in m.group(1) and "]" not in m.group(1):
        return "TRUE_DDE_EXEC"
    if POLICY_EXT_FORMULA_RE.search(f) or FORMULA_UNC_RE.search(f):
        return "POLICY_EXTERNAL_FORMULA"
    if ("|" in f and "!" in f) or LEGACY_EXT_REF_RE.search(f):
        return "LEGACY_EXTERNAL_REF_SHAPED"
    return "NORMAL"


def classify_datamashup(xml_bytes: bytes) -> Optional[str]:
    if b"DataMashup" not in xml_bytes:
        return None
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return "OBFUSCATED_OR_UNPARSEABLE"
    b64 = (root.text or "").strip()
    if not b64:
        return "OBFUSCATED_OR_UNPARSEABLE"
    try:
        blob = base64.b64decode(b64, validate=False)
    except Exception:
        return "OBFUSCATED_OR_UNPARSEABLE"
    zpos = blob.find(b"PK\x03\x04")
    if zpos == -1:
        return "OBFUSCATED_OR_UNPARSEABLE"
    m_parts = []
    try:
        with zipfile.ZipFile(io.BytesIO(blob[zpos:]), "r") as mz:
            for zi in mz.infolist()[:128]:
                if zi.file_size <= 2 * 1024 * 1024 and zi.filename.lower().endswith(".m"):
                    m_parts.append(mz.read(zi).decode("utf-8", errors="replace"))
    except Exception:
        return "OBFUSCATED_OR_UNPARSEABLE"
    m_text = "\n".join(m_parts)
    if not m_text.strip():
        return "OBFUSCATED_OR_UNPARSEABLE"
    if PQ_LIVE_IO_RE.search(m_text):
        return "LIVE_EXTERNAL_IO"
    if PQ_SELF_CONTAINED_RE.search(m_text):
        return "SELF_CONTAINED_ONLY"
    return "OBFUSCATED_OR_UNPARSEABLE"


def analyze_excel_ooxml(
    data: bytes,
    zstat: Optional[Dict[str, Any]] = None,
    language_policy: Optional[LanguageQuarantinePolicy] = None,
) -> GateVerdict:
    v = GateVerdict(gate="excel_gate", magic_type="ZIP_CONTAINER", format_family="OOXML_EXCEL")
    if zstat is None:
        zstat = inspect_zip_safety(data)
    v.counts.update(
        {
            "zip_entry_count": zstat["entry_count"],
            "zip_total_uncompressed_bytes": zstat["total_uncompressed_bytes"],
            "zip_max_entry_ratio": zstat["max_entry_ratio"],
            "zip_overall_ratio": zstat["overall_ratio"],
        }
    )
    if not zstat["valid_zip"]:
        if zstat["entry_limit_exceeded"]:
            v.escalate(12, "ZIP_ENTRY_LIMIT_EXCEEDED")
        else:
            v.escalate(12, "ZIP_UNPARSEABLE")
        return v
    if zstat["path_traversal_detected"]:
        v.escalate(13, "ZIP_PATH_TRAVERSAL")
    if zstat["zip_bomb_triggered"] or zstat["uncompressed_limit_exceeded"]:
        v.escalate(13, "ZIP_BOMB_OR_UNCOMPRESSED_LIMIT")
        return v
    if zstat["cp932_zip_member_detected"]:
        v.add_flag("CP932_ZIP_MEMBER_DETECTED")
        v.counts["cp932_zip_member_count"] = zstat["cp932_zip_member_count"]

    ext_counts = {
        "DEAD_LOCAL_PATH": 0,
        "AUTO_FETCH_HTTP_URL": 0,
        "UNC_PATH": 0,
        "SAFE_HYPERLINK_HTTP": 0,
        "FILE_HYPERLINK": 0,
        "DANGEROUS_SCHEME": 0,
        "OTHER_URI": 0,
    }
    true_dde_count = 0
    policy_formula_count = 0
    legacy_ext_ref_count = 0
    vba_present = False
    xlm_or_auto_open = False
    ole_embed_count = 0
    table_count = 0
    connections_present = False
    pq_class: Optional[str] = None

    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        for zi in zf.infolist():
            dec_name, _ = decode_zip_member_name(zi)
            nl = dec_name.lower()
            if zi.is_dir():
                continue

            if nl.endswith("vbaproject.bin"):
                vba_present = True
            elif nl.startswith("xl/macrosheets/"):
                xlm_or_auto_open = True
            elif nl.startswith("xl/embeddings/"):
                ole_embed_count += 1
            elif nl.startswith("xl/tables/") and nl.endswith(".xml"):
                table_count += 1
            elif nl == "xl/connections.xml":
                connections_present = True

            if zi.file_size > 16 * 1024 * 1024:
                # H6 fix: never silently skip oversized members -> fail closed
                v.escalate(12, "OOXML_OVERSIZED_MEMBER_UNSCANNED")
                continue

            if nl.startswith("xl/embeddings/") or nl.startswith("xl/activex/"):
                # H7 fix: inspect embedded payloads for executables, VBA, or activeX binaries
                if nl.startswith("xl/activex/") and nl.endswith(".bin"):
                    v.escalate(11, "OOXML_ACTIVEX_BINARY_PRESENT")
                else:
                    try:
                        emb = zf.read(zi)
                        if is_executable_magic(emb):
                            v.escalate(13, "OOXML_EMBEDDED_EXECUTABLE")
                        elif emb.startswith(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"):
                            ecfb = walk_ole2_cfb(emb)
                            if ecfb.get("vba_storage_detected"):
                                v.escalate(11, "OOXML_EMBEDDED_OLE_VBA")
                            elif b"MZ\x90\x00" in emb[:4096]:
                                v.escalate(13, "OOXML_EMBEDDED_EXECUTABLE")
                        elif emb.startswith(b"PK\x03\x04"):
                            ez = inspect_zip_safety(emb)
                            if any(mn.lower().endswith("vbaproject.bin") for mn in ez.get("member_names", [])):
                                v.escalate(11, "OOXML_EMBEDDED_MACRO_OOXML")
                    except Exception:
                        v.escalate(12, "OOXML_EMBEDDING_UNREADABLE")

            if nl.endswith(".rels"):
                try:
                    root = ET.fromstring(zf.read(zi))
                    for el in root.iter():
                        if el.tag.endswith("Relationship") and el.attrib.get("TargetMode", "").lower() == "external":
                            cls = classify_external_relationship(
                                el.attrib.get("Type", ""), el.attrib.get("Target", "")
                            )
                            ext_counts[cls] += 1
                except ET.ParseError:
                    v.escalate(12, "MALFORMED_RELS_XML")

            elif (nl.startswith("xl/worksheets/") and nl.endswith(".xml")) or nl == "xl/workbook.xml":
                try:
                    root = ET.fromstring(zf.read(zi))
                    for el in root.iter():
                        tag = el.tag.rsplit("}", 1)[-1]
                        if tag == "definedName":
                            dn_name = el.attrib.get("name", "").lower()
                            if dn_name in ("auto_open", "_xlfn.auto_open", "auto_close"):
                                xlm_or_auto_open = True
                        if tag in ("f", "definedName") and el.text:
                            fc = classify_formula(el.text)
                            if fc == "TRUE_DDE_EXEC":
                                true_dde_count += 1
                            elif fc == "POLICY_EXTERNAL_FORMULA":
                                policy_formula_count += 1
                            elif fc == "LEGACY_EXTERNAL_REF_SHAPED":
                                legacy_ext_ref_count += 1
                except ET.ParseError:
                    v.escalate(12, "MALFORMED_WORKSHEET_XML")

            elif nl.startswith("customxml/") and nl.endswith(".xml"):
                res_pq = classify_datamashup(zf.read(zi))
                if res_pq is not None:
                    pq_class = res_pq

    v.counts.update(
        {
            "external_rel_counts": ext_counts,
            "true_dde_exec_count": true_dde_count,
            "policy_external_formula_count": policy_formula_count,
            "legacy_external_ref_count": legacy_ext_ref_count,
            "ole_embedded_count": ole_embed_count,
            "table_part_count": table_count,
            "connections_xml_present": connections_present,
            "power_query_io_class": pq_class,
        }
    )

    live_auto_fetch = (
        ext_counts["AUTO_FETCH_HTTP_URL"] > 0
        or ext_counts["UNC_PATH"] > 0
        or ext_counts["FILE_HYPERLINK"] > 0
    )
    any_remote_http_or_unc = live_auto_fetch or ext_counts["SAFE_HYPERLINK_HTTP"] > 0

    # Exit 13 triggers
    if true_dde_count > 0:
        v.escalate(13, "TRUE_DDE_EXEC_FORMULA")
    if ext_counts["DANGEROUS_SCHEME"] > 0:
        v.escalate(13, "DANGEROUS_HYPERLINK_SCHEME")
    if vba_present and any_remote_http_or_unc:
        v.escalate(13, "COMPOUND_VBA_AND_LIVE_EXTERNAL_REL")
    if pq_class == "LIVE_EXTERNAL_IO":
        v.escalate(13, "POWER_QUERY_LIVE_EXTERNAL_IO")

    # Exit 11 triggers
    if vba_present:
        v.escalate(11, "OOXML_VBA_PROJECT_PRESENT")
    if xlm_or_auto_open:
        v.escalate(11, "EXCEL_XLM_OR_AUTO_OPEN")

    # Exit 10 triggers (auto-fetch / UNC / file:// hyperlink; excludes plain http/https/mailto hyperlinks)
    if live_auto_fetch:
        v.escalate(10, "LIVE_EXTERNAL_RELATIONSHIP")
    if policy_formula_count > 0:
        v.escalate(10, "POLICY_EXTERNAL_FORMULA_PRESENT")

    # Exit 12 triggers
    if pq_class == "OBFUSCATED_OR_UNPARSEABLE":
        v.escalate(12, "POWER_QUERY_OBFUSCATED_OR_UNPARSEABLE")

    # v0.3 / v0.3.1 benign false-positive calibrations (Exit 0 + audit flags)
    if ext_counts["SAFE_HYPERLINK_HTTP"] > 0:
        v.add_flag("FLAG_EXTERNAL_HYPERLINK_HTTP")
    if ext_counts["DEAD_LOCAL_PATH"] > 0:
        v.add_flag("FLAG_DEAD_LOCAL_PATH_CDR_STRIP")
    if legacy_ext_ref_count > 0:
        v.add_flag("LEGACY_EXTERNAL_REF_SHAPED")
    if pq_class == "SELF_CONTAINED_ONLY":
        v.add_flag("POWER_QUERY_SELF_CONTAINED_ONLY")
    if ole_embed_count > 0 and not live_auto_fetch:
        v.add_flag("FLAG_OLE_EMBEDDING_CDR_STRIP_CANDIDATE")

    # R002 P0-P3: OOXML visible/hidden channel M3, Bidi/Zawgyi, language_policy & WCAG contrast
    apply_ooxml_channel_verdict(v, data, "OOXML_EXCEL", language_policy=language_policy)

    return v


# Known Issue (BIFF8 XLM records not parsed): fail-closed raw BoundSheet8 scan for Excel 4.0 macro sheets.
# BoundSheet8 = id 0x0085, cb, lbPlyPos(4), hsState(0..2), dt(0x01 = macro sheet).
_BIFF8_MACROSHEET_RE = re.compile(rb"\x85\x00[\x08-\xff]\x00.{4}[\x00-\x02]\x01", re.DOTALL)


def analyze_excel_ole2(data: bytes) -> GateVerdict:
    v = GateVerdict(gate="excel_gate", magic_type="OLE2_CFB", format_family="OLE2_EXCEL")
    cfb = walk_ole2_cfb(data)
    v.counts.update(
        {
            "ole2_dir_entry_count": cfb["dir_entry_count"],
            "ole2_stream_classes": cfb["stream_classes"],
        }
    )
    if not cfb["cfb_parsed"]:
        v.escalate(12, "OLE2_CFB_UNPARSEABLE")
        return v
    if cfb["encrypted_package_detected"]:
        v.escalate(12, "OLE2_ENCRYPTED_PACKAGE")
    if cfb["vba_storage_detected"]:
        v.escalate(11, "OLE2_VBA_STORAGE_CONFIRMED")
    if _BIFF8_MACROSHEET_RE.search(data):
        v.escalate(11, "OLE2_BIFF8_XLM_MACROSHEET_SUSPECTED")
    if cfb["ole_object_pool_detected"]:
        v.add_flag("FLAG_OLE_EMBEDDING_CDR_STRIP_CANDIDATE")
    return v
