#!/usr/bin/env python3
r"""
YamRail Blind Quarantine — DXF Gate (v0.4 / R002 Hidden-Channel & Multilingual Expansion)
Python 3.11+ stdlib only. Non-executing, fail-closed, strictly blind-logging.

Profiles:
  - Legacy: AC1009 (CP932) -> PERMANENT_KEEP
  - Modern: AC1018 / AC1021 / AC1024+ (UTF-8 / CP932) -> ACTIVE
Checks:
  - Structural integrity (SECTION / ENDSEC / EOF markers) & large-DXF fail-closed scan cap (Exit 12)
  - External reference objects (IMAGEDEF / UNDERLAYDEFINITION / XREF paths classified by liveness)
  - Visible entities: TEXT, MTEXT, DIMENSION, ATTRIB, ATTDEF, MULTILEADER
  - Hidden/edge channels:
      * Off (color < 0) or Frozen (flags & 1) layers
      * Unused BLOCK definitions (not referenced by any INSERT)
      * XDATA (group codes 1000, 1001, 1003, 1004) & Comments (group code 999)
      * Far out-of-bounds coordinates (beyond EXTMIN/EXTMAX) & tiny text height
  - DXF escape decoding (\U+XXXX, %%c/%%d/%%p, \P, MTEXT formatting) BEFORE M3 / Bidi / Zawgyi / language_gate
"""

from __future__ import annotations

import collections
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .common import GateVerdict, classify_external_target, detect_m3_injection_normalized_blind
from .language_gate import (
    LanguageQuarantinePolicy,
    _BIDI_OR_TAG_RE,
    _detect_zawgyi_signatures,
    inspect_text_axes,
)

MAX_DXF_SCAN_BYTES = 16 * 1024 * 1024  # 16 MiB fail-closed scan cap
MAX_DXF_PAIRS = 500_000

_DXF_TEXT_ENTITIES = frozenset({"TEXT", "MTEXT", "DIMENSION", "ATTRIB", "ATTDEF", "MULTILEADER", "ACAD_TABLE"})
_DXF_UPLUS_RE = re.compile(r"\\U\+([0-9A-Fa-f]{4})")
_DXF_MIF_CP932_RE = re.compile(r"\\M\+1([0-9A-Fa-f]{4})")
_DXF_MTEXT_FMT_RE = re.compile(r"\\[A-Za-z][^;]{0,40};|[{}]")


def _decode_mif_cp932(m: re.Match[str]) -> str:
    try:
        return bytes.fromhex(m.group(1)).decode("cp932", errors="ignore")
    except Exception:
        return ""


def unescape_dxf_text(raw: str) -> str:
    r"""Decode DXF Unicode escapes (\U+XXXX), CP932 MIF (\M+1XXXX), CAD %% symbols, and MTEXT formatting."""
    if not raw:
        return ""
    s = _DXF_UPLUS_RE.sub(lambda m: chr(int(m.group(1), 16)), raw)
    s = _DXF_MIF_CP932_RE.sub(_decode_mif_cp932, s)
    s = s.replace("\\P", " ").replace("\\p", " ")
    s = re.sub(r"%%[cC]", "\u00D8", s)  # diameter Ø
    s = re.sub(r"%%[dD]", "\u00B0", s)  # degree °
    s = re.sub(r"%%[pP]", "\u00B1", s)  # plus-minus ±
    s = _DXF_MTEXT_FMT_RE.sub("", s)
    return s.strip()


def _parse_dxf_channels(text: str) -> Dict[str, Any]:
    """
    Single-pass linear ASCII DXF group-code pair parser (stdlib only).
    Extracts visible text, hidden/edge channels, layer visibility, EXTMIN/EXTMAX, and unused blocks.
    """
    lines = text.splitlines()
    n_lines = len(lines)
    pair_count = 0
    cap_exceeded = False

    section = ""
    in_table = ""
    cur_layer_name: Optional[str] = None
    cur_layer_color = 7
    cur_layer_flags = 0
    hidden_layers: Set[str] = set()

    # Header extents
    header_var = ""
    extmin: List[Optional[float]] = [None, None]
    extmax: List[Optional[float]] = [None, None]

    # Block tracking
    cur_block_name: Optional[str] = None
    block_texts: Dict[str, List[str]] = collections.defaultdict(list)
    referenced_blocks: Set[str] = set()

    # Entity state
    ent_type = ""
    ent_layer = "0"
    ent_texts: List[str] = []
    ent_height: Optional[float] = None
    ent_x: Optional[float] = None
    ent_y: Optional[float] = None
    ent_truecolor: Optional[int] = None
    ent_transparency: Optional[int] = None
    ent_insert_name: Optional[str] = None

    visible_chunks: List[str] = []
    hidden_chunks: List[str] = []
    channels: Dict[str, int] = collections.Counter()
    raw_entities_collected: List[Tuple[str, str, Optional[float], Optional[float], Optional[float], bool, str]] = []
    entity_xs: List[float] = []
    entity_ys: List[float] = []

    def _flush_layer() -> None:
        nonlocal cur_layer_name, cur_layer_color, cur_layer_flags
        if cur_layer_name is not None:
            if cur_layer_color < 0 or (cur_layer_flags & 1):
                hidden_layers.add(cur_layer_name)
                channels["dxf_hidden_or_frozen_layers"] += 1
        cur_layer_name = None
        cur_layer_color = 7
        cur_layer_flags = 0

    def _flush_entity() -> None:
        nonlocal ent_type, ent_layer, ent_texts, ent_height, ent_x, ent_y, ent_truecolor, ent_transparency, ent_insert_name
        if ent_x is not None and ent_y is not None and len(entity_xs) < 20_000 and section == "ENTITIES":
            entity_xs.append(ent_x)
            entity_ys.append(ent_y)
        if ent_type == "INSERT" and ent_insert_name:
            referenced_blocks.add(ent_insert_name)
        elif ent_type in _DXF_TEXT_ENTITIES and ent_texts:
            joined = unescape_dxf_text(" ".join(ent_texts))
            if joined:
                is_tc_camo = False
                if ent_truecolor is not None:
                    r = (ent_truecolor >> 16) & 0xFF
                    g = (ent_truecolor >> 8) & 0xFF
                    b = ent_truecolor & 0xFF
                    if r >= 242 and g >= 242 and b >= 242:
                        is_tc_camo = True
                        channels["dxf_truecolor_white_or_transparent"] += 1
                if ent_transparency is not None:
                    alpha = ent_transparency & 0xFF
                    if (ent_transparency & 0x02000000) and alpha <= 15:
                        is_tc_camo = True
                        channels["dxf_truecolor_white_or_transparent"] += 1
                if section == "BLOCKS" and cur_block_name:
                    block_texts[cur_block_name].append(joined)
                elif section == "ENTITIES":
                    raw_entities_collected.append((ent_type, ent_layer, ent_height, ent_x, ent_y, is_tc_camo, joined))
        ent_type = ""
        ent_layer = "0"
        ent_texts = []
        ent_height = None
        ent_x = None
        ent_y = None
        ent_truecolor = None
        ent_transparency = None
        ent_insert_name = None

    i = 0
    while i + 1 < n_lines:
        pair_count += 1
        if pair_count > MAX_DXF_PAIRS:
            cap_exceeded = True
            break
        code_s = lines[i].strip()
        val_s = lines[i + 1].strip()
        i += 2

        if not code_s.lstrip("-").isdigit():
            continue
        code = int(code_s)

        # Global comments (999) and XDATA strings (1000, 1003, 1004)
        if code == 999 and val_s:
            channels["dxf_comment_999"] += 1
            hidden_chunks.append(unescape_dxf_text(val_s))
            continue
        if code in (1000, 1003, 1004) and val_s:
            channels["dxf_xdata_strings"] += 1
            hidden_chunks.append(unescape_dxf_text(val_s))
            continue

        if code == 0:
            if section == "TABLES" and in_table == "LAYER":
                _flush_layer()
            elif section in ("BLOCKS", "ENTITIES"):
                _flush_entity()

            uval = val_s.upper()
            if uval == "SECTION":
                section = "__PENDING__"
            elif uval == "ENDSEC":
                section = ""
                in_table = ""
                cur_block_name = None
            elif uval == "EOF":
                break
            elif section == "TABLES":
                if uval == "TABLE":
                    in_table = "__PENDING__"
                elif uval == "ENDTAB":
                    in_table = ""
                elif uval == "LAYER" and in_table == "LAYER":
                    cur_layer_name = ""
            elif section == "BLOCKS":
                if uval == "BLOCK":
                    cur_block_name = "__PENDING__"
                elif uval == "ENDBLK":
                    cur_block_name = None
                else:
                    ent_type = uval
            elif section == "ENTITIES":
                ent_type = uval
            continue

        if code == 2:
            if section == "__PENDING__":
                section = val_s.upper()
            elif section == "TABLES" and in_table == "__PENDING__":
                in_table = val_s.upper()
            elif section == "TABLES" and in_table == "LAYER" and cur_layer_name is not None:
                cur_layer_name = val_s
            elif section == "BLOCKS" and cur_block_name == "__PENDING__":
                cur_block_name = val_s
            elif ent_type == "INSERT":
                ent_insert_name = val_s
            continue

        if section == "HEADER":
            if code == 9:
                header_var = val_s.upper()
            elif header_var == "$EXTMIN":
                if code == 10:
                    try:
                        extmin[0] = float(val_s)
                    except ValueError:
                        pass
                elif code == 20:
                    try:
                        extmin[1] = float(val_s)
                    except ValueError:
                        pass
            elif header_var == "$EXTMAX":
                if code == 10:
                    try:
                        extmax[0] = float(val_s)
                    except ValueError:
                        pass
                elif code == 20:
                    try:
                        extmax[1] = float(val_s)
                    except ValueError:
                        pass
            continue

        if section == "TABLES" and in_table == "LAYER" and cur_layer_name is not None:
            if code == 62:
                try:
                    cur_layer_color = int(val_s)
                except ValueError:
                    pass
            elif code == 70:
                try:
                    cur_layer_flags = int(val_s)
                except ValueError:
                    pass
            continue

        if section in ("BLOCKS", "ENTITIES") and ent_type:
            if code == 10 and ent_x is None:
                try:
                    ent_x = float(val_s)
                except ValueError:
                    pass
            elif code == 20 and ent_y is None:
                try:
                    ent_y = float(val_s)
                except ValueError:
                    pass
            if ent_type in _DXF_TEXT_ENTITIES:
                if code == 8:
                    ent_layer = val_s
                elif code in (1, 3, 302, 304) and val_s:
                    ent_texts.append(val_s)
                elif code == 40 and ent_height is None:
                    try:
                        ent_height = float(val_s)
                    except ValueError:
                        pass
                elif code == 420 and ent_truecolor is None:
                    try:
                        ent_truecolor = int(val_s)
                    except ValueError:
                        pass
                elif code == 440 and ent_transparency is None:
                    try:
                        ent_transparency = int(val_s)
                    except ValueError:
                        pass

    # Flush trailing state
    _flush_layer()
    _flush_entity()

    # Compute drawing extents span for relative out-of-bounds & tiny-height checks
    # Uses $EXTMIN/$EXTMAX when valid, else entity-cloud IQR bounding box (GIS/UTM large-coord safe!)
    has_extents = (
        extmin[0] is not None
        and extmin[1] is not None
        and extmax[0] is not None
        and extmax[1] is not None
        and extmax[0] >= extmin[0]
        and extmax[1] >= extmin[1]
    )
    if has_extents:
        ref_x0, ref_y0, ref_x1, ref_y1 = float(extmin[0]), float(extmin[1]), float(extmax[0]), float(extmax[1])  # type: ignore[arg-type]
    elif len(entity_xs) >= 4:
        sxs = sorted(entity_xs)
        sys_ = sorted(entity_ys)
        q1_i, q3_i = len(sxs) // 4, (3 * len(sxs)) // 4
        ref_x0, ref_x1 = sxs[q1_i], sxs[q3_i]
        ref_y0, ref_y1 = sys_[q1_i], sys_[q3_i]
        has_extents = True
    else:
        ref_x0 = ref_y0 = ref_x1 = ref_y1 = 0.0

    span = max(ref_x1 - ref_x0, ref_y1 - ref_y0) if has_extents else 0.0
    oob_margin = max(500.0, 4.0 * span) if has_extents else 0.0

    # Classify collected ENTITIES text into visible vs hidden/edge channels
    for _, elayer, eh, ex, ey, is_tc_camo, etxt in raw_entities_collected:
        is_hidden = is_tc_camo
        if elayer in hidden_layers:
            channels["dxf_hidden_layer_text"] += 1
            is_hidden = True
        if eh is not None and eh > 0.0:
            if (span >= 10.0 and eh <= 0.05) or eh < 0.01:
                channels["dxf_tiny_text_height"] += 1
                is_hidden = True
        if has_extents and ex is not None and ey is not None and span > 0.0:
            if (
                ex < ref_x0 - oob_margin
                or ex > ref_x1 + oob_margin
                or ey < ref_y0 - oob_margin
                or ey > ref_y1 + oob_margin
            ):
                channels["dxf_out_of_bounds_text"] += 1
                is_hidden = True
        if is_hidden:
            hidden_chunks.append(etxt)
        else:
            visible_chunks.append(etxt)

    # Classify BLOCKS text: unused blocks (not referenced by INSERT) go to hidden_chunks
    for bname, btexts in block_texts.items():
        if bname.startswith("*Model_Space") or bname.startswith("*Paper_Space"):
            visible_chunks.extend(btexts)
        elif bname in referenced_blocks:
            visible_chunks.extend(btexts)
        else:
            channels["dxf_unused_block_text"] += len(btexts)
            hidden_chunks.extend(btexts)

    return {
        "channels": dict(channels),
        "visible_text": " ".join(visible_chunks)[:80_000],
        "hidden_text": " ".join(hidden_chunks)[:60_000],
        "pair_count": pair_count,
        "cap_exceeded": cap_exceeded,
    }


def analyze_dxf(
    data: bytes,
    *,
    language_policy: Optional[LanguageQuarantinePolicy] = None,
) -> GateVerdict:
    v = GateVerdict(gate="dxf_gate", magic_type="DXF_ASCII", format_family="DXF")
    ver_m = re.search(rb"\$ACADVER\r?\n\s*1\r?\n\s*(AC\d{4})", data[:32768])
    acadver = ver_m.group(1).decode("ascii") if ver_m else "UNKNOWN"

    enc = "ASCII"
    decoded_text = ""
    if b"\x00" in data[:65536]:
        v.escalate(12, "DXF_CONTROL_BYTES_DETECTED")
    if any(b >= 0x80 for b in data):
        try:
            decoded_text = data[:MAX_DXF_SCAN_BYTES].decode("utf-8", errors="strict")
            enc = "UTF-8"
        except UnicodeDecodeError:
            try:
                decoded_text = data[:MAX_DXF_SCAN_BYTES].decode("cp932", errors="strict")
                enc = "CP932"
            except UnicodeDecodeError:
                decoded_text = data[:MAX_DXF_SCAN_BYTES].decode("cp1252", errors="replace")
                enc = "CP1252_OR_LEGACY"
    else:
        decoded_text = data[:MAX_DXF_SCAN_BYTES].decode("ascii", errors="ignore")

    has_eof = bool(re.search(rb"(?:^|\r?\n)\s*0\r?\n\s*EOF\b", data[-4096:]))
    profile = "LEGACY_AC1009_PERMANENT_KEEP" if acadver == "AC1009" else (
        "MODERN_ACTIVE" if acadver.startswith("AC10") else "UNKNOWN_VERSION"
    )

    # Check external image/underlay path targets (blindly classified, never logged raw)
    ext_counts = {"DEAD_LOCAL_PATH": 0, "HTTP_URL": 0, "UNC_PATH": 0, "OTHER_URI": 0}
    for m in re.finditer(
        rb"(?:IMAGEDEF|UNDERLAYDEFINITION)\r?\n(?:.*?\r?\n){0,20}?\s*1\r?\n([^\r\n]+)",
        data,
    ):
        raw_target = m.group(1).decode("cp932", errors="replace").strip()
        cls = classify_external_target(raw_target)
        ext_counts[cls] += 1

    # R002: Parse visible & hidden DXF channels
    parsed = _parse_dxf_channels(decoded_text)
    ch = parsed["channels"]
    vis_txt = parsed["visible_text"]
    hid_txt = parsed["hidden_text"]

    v.counts.update(
        {
            "dxf_acadver": acadver,
            "dxf_profile": profile,
            "dxf_encoding": enc,
            "dxf_has_eof": has_eof,
            "dxf_external_ref_counts": ext_counts,
            "dxf_channel_counts": ch,
            "dxf_pairs_scanned": parsed["pair_count"],
        }
    )

    if len(data) > MAX_DXF_SCAN_BYTES or parsed["cap_exceeded"]:
        v.escalate(12, "DXF_SCAN_LIMIT_EXCEEDED")
    if not has_eof:
        v.escalate(12, "DXF_TRUNCATED_OR_MISSING_EOF")
    if ext_counts["HTTP_URL"] > 0 or ext_counts["UNC_PATH"] > 0:
        v.escalate(10, "DXF_LIVE_EXTERNAL_REF")
    if ext_counts["DEAD_LOCAL_PATH"] > 0:
        v.add_flag("FLAG_DEAD_LOCAL_PATH_CDR_STRIP")
    if acadver == "AC1009":
        v.add_flag("DXF_LEGACY_AC1009_CP932_PROFILE")
    if ch:
        v.add_flag("DXF_HIDDEN_CHANNEL_PRESENT_INFO")
    if ch.get("dxf_truecolor_white_or_transparent", 0) > 0:
        v.add_flag("DXF_TRUECOLOR_CAMOUFLAGE_INFO")

    # Stage 1 deterministic M3 prompt-injection scanning on visible & hidden DXF channels
    vis_m3 = detect_m3_injection_normalized_blind(vis_txt) if vis_txt else []
    hid_m3 = detect_m3_injection_normalized_blind(hid_txt) if hid_txt else []
    if vis_m3:
        v.escalate(11, "DXF_VISIBLE_M3_INJECTION")
        for rid in vis_m3:
            v.add_flag(f"M3:{rid}")
    if hid_m3:
        v.escalate(11, "DXF_HIDDEN_CHANNEL_M3_INJECTION")
        if ch.get("dxf_truecolor_white_or_transparent", 0) > 0:
            v.escalate(11, "DXF_CAMOUFLAGE_TRUECOLOR_COMPOSITE")
        for rid in hid_m3:
            v.add_flag(f"M3:{rid}")

    # Always-on Bidi/Tag and Zawgyi check across visible & hidden DXF channels
    combined_txt = (vis_txt + "\n" + hid_txt).strip()
    if combined_txt:
        has_bidi = bool(_BIDI_OR_TAG_RE.search(combined_txt))
        has_zg, zg_hits = _detect_zawgyi_signatures(combined_txt)
        if has_bidi or has_zg:
            v.escalate(11, "DXF_BIDI_OR_ZAWGYI_DETECTED")
            if has_bidi:
                v.add_flag("ENC_BIDI_OR_TAG_CONTROL")
            if has_zg:
                v.add_flag("ENC_ZAWGYI_SUSPECTED")
                for zh in zg_hits:
                    v.add_flag(zh)

    # Optional 3-axis language_policy enforcement (inherits P2 symbol/Greek/PUA calibration)
    if language_policy is not None and combined_txt:
        lrep = inspect_text_axes(combined_txt, policy=language_policy)
        v.counts["dxf_language_evidence"] = lrep.to_blind_dict()
        if lrep.exit_code != 0:
            v.escalate(lrep.exit_code, "DXF_LANGUAGE_POLICY_ESCALATED")
            for rc in lrep.reason_codes:
                v.add_flag(rc)
        else:
            for rc in lrep.reason_codes:
                v.add_flag(rc)

    return v
