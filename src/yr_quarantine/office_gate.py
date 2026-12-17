#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Word & PowerPoint Gate (Draft v0.3)
Python 3.11+ stdlib only.
Checks:
  - External .rels (HTTP_URL / UNC_PATH -> Exit 10; DEAD_LOCAL_PATH -> FLAG_DEAD_LOCAL_PATH_CDR_STRIP Exit 0)
  - Word attachedTemplate external ref, mailMerge, dangerous field codes (DDE/DDEAUTO -> Exit 13/10; INCLUDEPICTURE/INCLUDETEXT -> Exit 10)
  - PowerPoint ppaction:// and external slide actions -> Exit 10
  - VBA project + live external -> Exit 13; standalone VBA -> Exit 11
  - Benign OLE embeddings without external rels -> FLAG_OLE_EMBEDDING_CDR_STRIP_CANDIDATE (Exit 0)
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, Optional

from .common import (
    GateVerdict,
    classify_external_relationship,
    decode_zip_member_name,
    inspect_zip_safety,
    is_executable_magic,
    walk_ole2_cfb,
)
from .language_gate import LanguageQuarantinePolicy
from .ooxml_channels import apply_ooxml_channel_verdict

WORD_DDE_FIELD_RE = re.compile(r"\b(?:DDEAUTO|DDE)\b", re.IGNORECASE)
WORD_EXT_FIELD_RE = re.compile(r"\b(?:INCLUDEPICTURE|INCLUDETEXT|IMPORT|LINK)\b", re.IGNORECASE)
PPT_ACTION_RE = re.compile(r"ppaction://", re.IGNORECASE)


def analyze_office_ooxml(
    data: bytes,
    family: str,
    zstat: Optional[Dict[str, Any]] = None,
    language_policy: Optional[LanguageQuarantinePolicy] = None,
) -> GateVerdict:
    v = GateVerdict(gate="office_gate", magic_type="ZIP_CONTAINER", format_family=family)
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

    ext_counts = {
        "DEAD_LOCAL_PATH": 0,
        "AUTO_FETCH_HTTP_URL": 0,
        "UNC_PATH": 0,
        "SAFE_HYPERLINK_HTTP": 0,
        "FILE_HYPERLINK": 0,
        "DANGEROUS_SCHEME": 0,
        "OTHER_URI": 0,
    }
    vba_present = False
    ole_embed_count = 0
    attached_template_ext = False
    mail_merge_present = False
    word_dde_field_count = 0
    word_ext_field_count = 0
    ppt_action_count = 0

    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        for zi in zf.infolist():
            dec_name, _ = decode_zip_member_name(zi)
            nl = dec_name.lower()
            if zi.is_dir():
                continue

            if nl.endswith("vbaproject.bin"):
                vba_present = True
            elif "/embeddings/" in nl:
                ole_embed_count += 1

            if zi.file_size > 16 * 1024 * 1024:
                # H6 fix: never silently skip oversized members -> fail closed
                v.escalate(12, "OOXML_OVERSIZED_MEMBER_UNSCANNED")
                continue

            if "/embeddings/" in nl or "/activex/" in nl:
                # H7 fix: inspect embedded payloads for executables, VBA, or activeX binaries
                if "/activex/" in nl and nl.endswith(".bin"):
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
                            rel_type = el.attrib.get("Type", "")
                            cls = classify_external_relationship(rel_type, el.attrib.get("Target", ""))
                            ext_counts[cls] += 1
                            if "attachedtemplate" in rel_type.lower():
                                attached_template_ext = True
                except ET.ParseError:
                    v.escalate(12, "MALFORMED_RELS_XML")

            elif family == "OOXML_WORD" and nl.startswith("word/") and nl.endswith(".xml"):
                raw = zf.read(zi)
                if nl == "word/settings.xml" and b"mailMerge" in raw:
                    mail_merge_present = True
                try:
                    root = ET.fromstring(raw)
                    # M4 fix: reassemble split <w:instrText> runs across complex fields
                    instr_parts = []
                    for el in root.iter():
                        tag = el.tag.rsplit("}", 1)[-1]
                        if tag == "instrText" and el.text:
                            instr_parts.append(el.text)
                        elif tag == "fldSimple":
                            txt = (el.text or "") + " " + el.attrib.get("instr", "")
                            if WORD_DDE_FIELD_RE.search(txt):
                                word_dde_field_count += 1
                            elif WORD_EXT_FIELD_RE.search(txt):
                                word_ext_field_count += 1
                    if instr_parts:
                        joined_instr = "".join(instr_parts)
                        if WORD_DDE_FIELD_RE.search(joined_instr):
                            word_dde_field_count += 1
                        elif WORD_EXT_FIELD_RE.search(joined_instr):
                            word_ext_field_count += 1
                except ET.ParseError:
                    v.escalate(12, "MALFORMED_WORD_XML")

            elif family == "OOXML_POWERPOINT" and nl.startswith("ppt/") and nl.endswith(".xml"):
                raw_text = zf.read(zi).decode("utf-8", errors="ignore")
                ppt_action_count += len(PPT_ACTION_RE.findall(raw_text))

    v.counts.update(
        {
            "external_rel_counts": ext_counts,
            "ole_embedded_count": ole_embed_count,
            "attached_template_external": attached_template_ext,
            "mail_merge_present": mail_merge_present,
            "word_dde_field_count": word_dde_field_count,
            "word_ext_field_count": word_ext_field_count,
            "ppt_action_count": ppt_action_count,
        }
    )

    live_auto_fetch = (
        ext_counts["AUTO_FETCH_HTTP_URL"] > 0
        or ext_counts["UNC_PATH"] > 0
        or ext_counts["FILE_HYPERLINK"] > 0
    )
    any_remote = live_auto_fetch or ext_counts["SAFE_HYPERLINK_HTTP"] > 0

    if ext_counts["DANGEROUS_SCHEME"] > 0:
        v.escalate(13, "DANGEROUS_HYPERLINK_SCHEME")
    if vba_present and any_remote:
        v.escalate(13, "COMPOUND_VBA_AND_LIVE_EXTERNAL_REL")
    if vba_present:
        v.escalate(11, "OOXML_VBA_PROJECT_PRESENT")
    if live_auto_fetch:
        v.escalate(10, "LIVE_EXTERNAL_RELATIONSHIP")
    if attached_template_ext:
        v.escalate(10, "WORD_EXTERNAL_ATTACHED_TEMPLATE")
    if mail_merge_present:
        v.escalate(10, "WORD_MAIL_MERGE_PRESENT")
    if word_dde_field_count > 0:
        v.escalate(10, "WORD_DDE_FIELD_CODE")
    if word_ext_field_count > 0:
        v.escalate(10, "WORD_EXTERNAL_FIELD_CODE")
    if ppt_action_count > 0:
        v.escalate(10, "PPT_PPACTION_PRESENT")

    if ext_counts["SAFE_HYPERLINK_HTTP"] > 0:
        v.add_flag("FLAG_EXTERNAL_HYPERLINK_HTTP")
    if ext_counts["DEAD_LOCAL_PATH"] > 0:
        v.add_flag("FLAG_DEAD_LOCAL_PATH_CDR_STRIP")
    if ole_embed_count > 0 and not live_auto_fetch:
        v.add_flag("FLAG_OLE_EMBEDDING_CDR_STRIP_CANDIDATE")

    # R002 P0-P3: OOXML visible/hidden channel M3, Bidi/Zawgyi, language_policy & WCAG contrast
    apply_ooxml_channel_verdict(v, data, family, language_policy=language_policy)

    return v
