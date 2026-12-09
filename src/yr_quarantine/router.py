#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Unified Monotonic Router (Draft v0.3)
Priority: 13 > 11 > 10 > 12 > 0
Python 3.11+ stdlib only. Non-executing, blind-logging.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from .common import (
    EXIT_NAMES,
    MAX_INPUT_BYTES,
    MAX_NESTING_DEPTH,
    MAX_TOTAL_UNCOMPRESSED_BYTES,
    GateVerdict,
    classify_magic_bytes,
    classify_zip_aux_member,
    decode_zip_member_name,
    inspect_zip_safety,
    is_executable_magic,
    monotonic_merge_exit,
    sha256_bytes,
    walk_ole2_cfb,
)
from .dxf_gate import analyze_dxf
from .excel_gate import analyze_excel_ole2, analyze_excel_ooxml
from .language_gate import LanguageQuarantinePolicy, analyze_text_language_evidence
from .office_gate import analyze_office_ooxml
from .pdf_gate import analyze_pdf


def _detect_ooxml_family(member_names: list[str]) -> Optional[str]:
    low = {n.lower() for n in member_names}
    if "[content_types].xml" not in low:
        return None
    if any(n.startswith("xl/") for n in low):
        return "OOXML_EXCEL"
    if any(n.startswith("word/") for n in low):
        return "OOXML_WORD"
    if any(n.startswith("ppt/") for n in low):
        return "OOXML_POWERPOINT"
    return "OOXML_OTHER"


def _analyze_archive_zip(
    data: bytes,
    depth: int,
    zstat: Optional[Dict[str, Any]] = None,
    cumulative_budget: Optional[List[int]] = None,
    language_policy: Optional[LanguageQuarantinePolicy] = None,
) -> GateVerdict:
    v = GateVerdict(gate="archive_zip_router", magic_type="ZIP_CONTAINER", format_family="ARCHIVE_ZIP")
    if depth >= MAX_NESTING_DEPTH:
        v.escalate(12, "ZIP_MAX_NESTING_DEPTH_EXCEEDED")
        return v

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
        v.escalate(12, "ZIP_ENTRY_LIMIT_EXCEEDED" if zstat["entry_limit_exceeded"] else "ZIP_UNPARSEABLE")
        return v
    if zstat["path_traversal_detected"]:
        v.escalate(13, "ZIP_PATH_TRAVERSAL")
    if zstat["zip_bomb_triggered"] or zstat["uncompressed_limit_exceeded"]:
        v.escalate(13, "ZIP_BOMB_OR_UNCOMPRESSED_LIMIT")
        return v
    if zstat["cp932_zip_member_detected"]:
        v.add_flag("CP932_ZIP_MEMBER_DETECTED")
        v.counts["cp932_zip_member_count"] = zstat["cp932_zip_member_count"]

    child_results = []
    if cumulative_budget is None:
        cumulative_budget = [MAX_TOTAL_UNCOMPRESSED_BYTES]
    try:
        zf_ctx = zipfile.ZipFile(io.BytesIO(data), "r")
    except Exception:
        v.escalate(12, "ZIP_UNPARSEABLE")
        return v

    with zf_ctx as zf:
        for zi in zf.infolist():
            if zi.is_dir():
                continue
            dec_name, _ = decode_zip_member_name(zi)
            if zi.file_size > MAX_INPUT_BYTES:
                v.escalate(12, "NESTED_MEMBER_SIZE_LIMIT_EXCEEDED")
                continue
            if zi.file_size > cumulative_budget[0]:
                v.escalate(12, "NESTED_CUMULATIVE_BUDGET_EXCEEDED")
                break
            try:
                member_bytes = zf.read(zi)
            except RuntimeError:
                v.escalate(12, "ZIP_ENCRYPTED_OR_UNREADABLE_MEMBER")
                continue
            except Exception:
                v.escalate(12, "ZIP_CORRUPT_MEMBER")
                continue
            cumulative_budget[0] = max(0, cumulative_budget[0] - len(member_bytes))

            # P2: Check hostile executables & benign static aux files inside distribution ZIP
            aux_cls = classify_zip_aux_member(member_bytes, dec_name)
            if aux_cls == "HOSTILE_EXECUTABLE":
                v.escalate(13, "ZIP_HOSTILE_EXECUTABLE_MEMBER")
                child_results.append(
                    {"format_family": "HOSTILE_EXECUTABLE", "exit_code": 13, "flags": ["ZIP_HOSTILE_EXECUTABLE_MEMBER"]}
                )
                continue
            if aux_cls in ("BENIGN_IMAGE_PNG", "BENIGN_IMAGE_JPEG", "BENIGN_PLAIN_TEXT"):
                if aux_cls == "BENIGN_PLAIN_TEXT" and language_policy is not None:
                    try:
                        txt_dec = member_bytes.decode("utf-8", errors="strict")
                    except UnicodeDecodeError:
                        txt_dec = member_bytes.decode("cp932", errors="replace")
                    lv = analyze_text_language_evidence(txt_dec, raw_bytes=member_bytes, policy=language_policy)
                    if lv.exit_code != 0:
                        v.exit_code = monotonic_merge_exit(v.exit_code, lv.exit_code)
                        v.exit_name = EXIT_NAMES[v.exit_code]
                        for fl in lv.flags:
                            v.add_flag(f"INNER:{fl}")
                        child_results.append(
                            {"format_family": aux_cls, "exit_code": lv.exit_code, "flags": list(lv.flags)}
                        )
                        continue
                    for fl in lv.flags:
                        v.add_flag(f"INNER:{fl}")
                v.add_flag("FLAG_ZIP_BENIGN_AUX_FILE")
                child_results.append(
                    {"format_family": aux_cls, "exit_code": 0, "flags": ["FLAG_ZIP_BENIGN_AUX_FILE"]}
                )
                continue

            child = route_bytes(
                member_bytes,
                depth=depth + 1,
                _cumulative_budget=cumulative_budget,
                language_policy=language_policy,
            )
            child_results.append(
                {
                    "format_family": child["format_family"],
                    "exit_code": child["exit_code"],
                    "flags": child["flags"],
                }
            )
            v.exit_code = monotonic_merge_exit(v.exit_code, child["exit_code"])
            v.exit_name = EXIT_NAMES[v.exit_code]
            for fl in child["flags"]:
                v.add_flag(f"INNER:{fl}")

    v.counts["inner_member_count"] = len(child_results)
    v.counts["inner_summaries"] = child_results
    return v


def route_bytes(
    data: bytes,
    *,
    declared_extension: Optional[str] = None,
    depth: int = 0,
    _cumulative_budget: Optional[List[int]] = None,
    language_policy: Optional[LanguageQuarantinePolicy] = None,
) -> Dict[str, Any]:
    """
    Route raw bytes through the appropriate Draft v0.3 deterministic gate.
    Returns a strictly blind-logged verdict dict.
    """
    digest = sha256_bytes(data)
    size_bytes = len(data)
    magic = classify_magic_bytes(data)

    if size_bytes > MAX_INPUT_BYTES:
        v = GateVerdict(gate="router", magic_type=magic, format_family="OVERSIZED")
        v.escalate(12, "INPUT_SIZE_LIMIT_EXCEEDED")
    elif magic == "HOSTILE_EXECUTABLE":
        v = GateVerdict(gate="router", magic_type=magic, format_family="HOSTILE_EXECUTABLE")
        v.escalate(13, "HOSTILE_EXECUTABLE_MAGIC")
    elif magic in ("REJECTED_HTML_ERROR_PAGE", "EMPTY", "UNKNOWN_BINARY", "DXF_BINARY"):
        if magic == "UNKNOWN_BINARY" and is_executable_magic(data):
            v = GateVerdict(gate="router", magic_type=magic, format_family="HOSTILE_EXECUTABLE")
            v.escalate(13, "HOSTILE_EXECUTABLE_MAGIC")
        else:
            v = GateVerdict(gate="router", magic_type=magic, format_family=magic)
            v.escalate(12, f"UNSUPPORTED_OR_REJECTED_MAGIC:{magic}")
    elif magic == "PDF":
        v = analyze_pdf(data, language_policy=language_policy)
    elif magic == "DXF_ASCII":
        v = analyze_dxf(data, language_policy=language_policy)
    elif magic == "OLE2_CFB":
        cfb = walk_ole2_cfb(data)
        if "EXCEL_WORKBOOK_STREAM" in cfb["stream_classes"] or not cfb["stream_classes"]:
            v = analyze_excel_ole2(data)
        else:
            v = GateVerdict(gate="ole2_router", magic_type="OLE2_CFB", format_family="OLE2_OFFICE_OTHER")
            v.counts["ole2_dir_entry_count"] = cfb["dir_entry_count"]
            v.counts["ole2_stream_classes"] = cfb["stream_classes"]
            if not cfb["cfb_parsed"]:
                v.escalate(12, "OLE2_CFB_UNPARSEABLE")
            elif cfb["encrypted_package_detected"]:
                v.escalate(12, "OLE2_ENCRYPTED_PACKAGE")
            elif cfb["vba_storage_detected"]:
                v.escalate(11, "OLE2_VBA_STORAGE_CONFIRMED")
    elif magic == "ZIP_CONTAINER":
        zstat = inspect_zip_safety(data)
        if not zstat["valid_zip"]:
            v = GateVerdict(gate="router", magic_type=magic, format_family="ZIP_INVALID")
            v.escalate(12, "ZIP_ENTRY_LIMIT_EXCEEDED" if zstat["entry_limit_exceeded"] else "ZIP_UNPARSEABLE")
        elif zstat["path_traversal_detected"]:
            v = GateVerdict(gate="router", magic_type=magic, format_family="ZIP_HOSTILE")
            v.escalate(13, "ZIP_PATH_TRAVERSAL")
        elif zstat["zip_bomb_triggered"] or zstat["uncompressed_limit_exceeded"]:
            v = GateVerdict(gate="router", magic_type=magic, format_family="ZIP_HOSTILE")
            v.escalate(13, "ZIP_BOMB_OR_UNCOMPRESSED_LIMIT")
        else:
            ooxml_family = _detect_ooxml_family(zstat["member_names"])
            if ooxml_family == "OOXML_EXCEL":
                v = analyze_excel_ooxml(data, zstat=zstat, language_policy=language_policy)
            elif ooxml_family in ("OOXML_WORD", "OOXML_POWERPOINT"):
                v = analyze_office_ooxml(data, ooxml_family, zstat=zstat, language_policy=language_policy)
            elif ooxml_family == "OOXML_OTHER":
                v = GateVerdict(gate="router", magic_type=magic, format_family="OOXML_OTHER")
                v.escalate(12, "UNSUPPORTED_OOXML_FAMILY")
            else:
                v = _analyze_archive_zip(
                    data,
                    depth=depth,
                    zstat=zstat,
                    cumulative_budget=_cumulative_budget,
                    language_policy=language_policy,
                )
    else:
        v = GateVerdict(gate="router", magic_type=magic, format_family="UNKNOWN")
        v.escalate(12, "UNHANDLED_MAGIC")

    # Optional extension vs magic consistency check
    if declared_extension:
        ext = declared_extension.lower().lstrip(".")
        expected_magic_map = {
            "xlsx": "ZIP_CONTAINER",
            "xlsm": "ZIP_CONTAINER",
            "docx": "ZIP_CONTAINER",
            "pptx": "ZIP_CONTAINER",
            "zip": "ZIP_CONTAINER",
            "xls": "OLE2_CFB",
            "doc": "OLE2_CFB",
            "ppt": "OLE2_CFB",
            "pdf": "PDF",
            "dxf": "DXF_ASCII",
        }
        exp_m = expected_magic_map.get(ext)
        if exp_m and exp_m != magic:
            v.escalate(12, "EXTENSION_MAGIC_MISMATCH")

    out = v.to_dict()
    out["sha256"] = digest
    out["size_bytes"] = size_bytes
    return out


def route_file(
    path: Path,
    *,
    language_policy: Optional[LanguageQuarantinePolicy] = None,
) -> Dict[str, Any]:
    ext = path.suffix if not path.suffix.startswith(".bin_") else None
    return route_bytes(path.read_bytes(), declared_extension=ext, language_policy=language_policy)
