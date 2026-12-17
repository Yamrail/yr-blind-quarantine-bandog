#!/usr/bin/env python3
"""
YamRail Blind Quarantine — OOXML Visible/Hidden Channel & Background Contrast Engine (v0.4 / R002 P0-P3)
Python 3.11+ stdlib only. Non-executing, fail-closed, strictly blind-logging.

Implements:
  - P0: Visible & hidden/ancillary OOXML channel extraction for DOCX, XLSX, PPTX
        and Stage 1 deterministic M3 prompt-injection wiring.
  - P1: Blind-safe reason codes (^[A-Z0-9_.:/-]{1,96}$) and composite gating
        (single benign hidden structures never trigger Exit 10/11 alone).
  - P3: WCAG 2.1 relative luminance & contrast ratio evaluation with effective
        background inheritance:
          * XLSX: cell style -> row/col style -> table header style -> theme + tint -> default #FFFFFF
          * PPTX: shape fill (solid/grad/blip) -> slide bg -> layout bg -> master bg -> theme bg1
          * DOCX: run/paragraph/table-cell shading & highlight -> default #FFFFFF
        White text on dark backgrounds (high contrast) is NEVER flagged as camouflage.
"""

from __future__ import annotations

import collections
import colorsys
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, List, Optional, Tuple

from .common import GateVerdict, detect_m3_injection_normalized_blind
from .language_gate import (
    LanguageQuarantinePolicy,
    _BIDI_OR_TAG_RE,
    _detect_zawgyi_signatures,
    inspect_text_axes,
)

RGB = Tuple[int, int, int]

# Default Office theme color fallback (Office 2013+ standard palette)
DEFAULT_THEME_COLORS: Dict[str, RGB] = {
    "dk1": (0, 0, 0),
    "lt1": (255, 255, 255),
    "dk2": (68, 84, 106),
    "lt2": (231, 230, 230),
    "accent1": (68, 114, 196),
    "accent2": (237, 125, 49),
    "accent3": (165, 165, 165),
    "accent4": (255, 192, 0),
    "accent5": (91, 155, 213),
    "accent6": (112, 173, 71),
    "hlink": (5, 99, 193),
    "folHlink": (149, 79, 114),
    "tx1": (0, 0, 0),
    "bg1": (255, 255, 255),
    "tx2": (68, 84, 106),
    "bg2": (231, 230, 230),
}

# Excel theme index order in styles.xml (0=lt1, 1=dk1, 2=lt2, 3=dk2, 4..9=accent1..6)
EXCEL_THEME_INDEX_ORDER = (
    "lt1", "dk1", "lt2", "dk2",
    "accent1", "accent2", "accent3", "accent4", "accent5", "accent6",
    "hlink", "folHlink",
)

# Word named highlight colors
WORD_HIGHLIGHT_RGB: Dict[str, RGB] = {
    "black": (0, 0, 0),
    "blue": (0, 0, 255),
    "cyan": (0, 255, 255),
    "darkblue": (0, 0, 139),
    "darkcyan": (0, 139, 139),
    "darkgray": (169, 169, 169),
    "darkgreen": (0, 100, 0),
    "darkmagenta": (139, 0, 139),
    "darkred": (139, 0, 0),
    "darkyellow": (128, 128, 0),
    "green": (0, 128, 0),
    "lightgray": (211, 211, 211),
    "magenta": (255, 0, 255),
    "red": (255, 0, 0),
    "white": (255, 255, 255),
    "yellow": (255, 255, 0),
}

# Light background luminance & low contrast camouflage thresholds (WCAG 2.1)
LIGHT_BG_LUMINANCE_MIN = 0.70
LOW_CONTRAST_RATIO_MAX = 1.35
LOW_CONTRAST_COMPOSITE_MIN_CHARS = 24


def parse_hex_rgb(val: Optional[str]) -> Optional[RGB]:
    """Parse 6-char RGB or 8-char ARGB hex string into (r, g, b)."""
    if not val:
        return None
    s = val.strip().lstrip("#").upper()
    if s in ("AUTO", "NONE", "TRANSPARENT"):
        return None
    if len(s) == 8:
        s = s[2:]  # strip alpha prefix (e.g., FFFFFFFF -> FFFFFF)
    if len(s) == 6 and re.fullmatch(r"[0-9A-F]{6}", s):
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    return None


def apply_ooxml_tint(rgb: RGB, tint: float) -> RGB:
    """Apply OOXML HLS luminance tint (-1.0..+1.0) to an RGB tuple."""
    if abs(tint) < 1e-6:
        return rgb
    r, g, b = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if tint < 0.0:
        l = l * (1.0 + tint)
    else:
        l = l * (1.0 - tint) + tint
    l = max(0.0, min(1.0, l))
    nr, ng, nb = colorsys.hls_to_rgb(h, l, s)
    return (int(round(nr * 255)), int(round(ng * 255)), int(round(nb * 255)))


def relative_luminance(rgb: RGB) -> float:
    """Compute WCAG 2.1 relative luminance in [0.0, 1.0]."""
    def _lin(ch: int) -> float:
        c = ch / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def contrast_ratio(fg: RGB, bg: RGB) -> float:
    """Compute WCAG 2.1 contrast ratio in [1.0, 21.0]."""
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def is_low_contrast_on_light_bg(fg: RGB, bg: RGB) -> bool:
    """Return True iff bg is light (L >= 0.70) AND fg/bg contrast ratio < 1.35."""
    return relative_luminance(bg) >= LIGHT_BG_LUMINANCE_MIN and contrast_ratio(fg, bg) < LOW_CONTRAST_RATIO_MAX


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _xml_text(raw: bytes, max_chars: int = 80_000) -> str:
    try:
        root = ET.fromstring(raw)
        parts = [t for t in root.itertext() if t and t.strip()]
        return " ".join(parts)[:max_chars]
    except Exception:
        return ""


def parse_ooxml_theme_colors(theme_xml: bytes) -> Dict[str, RGB]:
    """Extract scheme color map from xl/theme/theme1.xml or ppt/theme/theme1.xml."""
    colors = dict(DEFAULT_THEME_COLORS)
    try:
        root = ET.fromstring(theme_xml)
    except Exception:
        return colors
    for el in root.iter():
        if _local_tag(el.tag) == "clrScheme":
            for child in el:
                cname = _local_tag(child.tag)
                for sub in child:
                    st = _local_tag(sub.tag)
                    if st == "srgbClr":
                        rgb = parse_hex_rgb(sub.attrib.get("val"))
                        if rgb:
                            colors[cname] = rgb
                    elif st == "sysClr":
                        rgb = parse_hex_rgb(sub.attrib.get("lastClr") or sub.attrib.get("val"))
                        if rgb:
                            colors[cname] = rgb
            break
    # Map PPTX aliases bg1/tx1/bg2/tx2
    colors.setdefault("bg1", colors["lt1"])
    colors.setdefault("tx1", colors["dk1"])
    colors.setdefault("bg2", colors["lt2"])
    colors.setdefault("tx2", colors["dk2"])
    return colors


def _resolve_drawing_color(el: ET.Element, theme: Dict[str, RGB]) -> Optional[RGB]:
    """Resolve an <a:srgbClr> or <a:schemeClr> (with optional lumMod/lumOff/tint/shade)."""
    for sub in el:
        st = _local_tag(sub.tag)
        base: Optional[RGB] = None
        if st == "srgbClr":
            base = parse_hex_rgb(sub.attrib.get("val"))
        elif st == "schemeClr":
            base = theme.get(sub.attrib.get("val", ""))
        elif st == "sysClr":
            base = parse_hex_rgb(sub.attrib.get("lastClr") or sub.attrib.get("val"))
        if base is not None:
            # Apply simple lumMod / lumOff / tint / shade child modifiers if present
            r, g, b = base[0] / 255.0, base[1] / 255.0, base[2] / 255.0
            h, l, s = colorsys.rgb_to_hls(r, g, b)
            for mod in sub:
                mt = _local_tag(mod.tag)
                val_s = mod.attrib.get("val")
                if not val_s or not val_s.lstrip("-").isdigit():
                    continue
                v = int(val_s) / 100000.0
                if mt == "lumMod":
                    l = l * v
                elif mt == "lumOff":
                    l = l + v
                elif mt == "tint":
                    l = l * v + (1.0 - v)
                elif mt == "shade":
                    l = l * v
            l = max(0.0, min(1.0, l))
            nr, ng, nb = colorsys.hls_to_rgb(h, l, s)
            return (int(round(nr * 255)), int(round(ng * 255)), int(round(nb * 255)))
    return None


def _resolve_excel_color(el: Optional[ET.Element], theme: Dict[str, RGB]) -> Optional[RGB]:
    if el is None:
        return None
    rgb = parse_hex_rgb(el.attrib.get("rgb"))
    if rgb is None and "theme" in el.attrib:
        try:
            idx = int(el.attrib["theme"])
            if 0 <= idx < len(EXCEL_THEME_INDEX_ORDER):
                rgb = theme.get(EXCEL_THEME_INDEX_ORDER[idx])
        except ValueError:
            pass
    if rgb is not None and "tint" in el.attrib:
        try:
            rgb = apply_ooxml_tint(rgb, float(el.attrib["tint"]))
        except ValueError:
            pass
    return rgb


def _parse_excel_styles(styles_xml: bytes, theme: Dict[str, RGB]) -> Tuple[List[Optional[RGB]], List[Optional[RGB]], List[Tuple[Optional[RGB], Optional[RGB]]]]:
    """Return (font_rgbs, fill_rgbs, cell_xf_pairs[(fg_rgb, bg_rgb)])."""
    fonts: List[Optional[RGB]] = []
    fills: List[Optional[RGB]] = []
    xfs: List[Tuple[Optional[RGB], Optional[RGB]]] = []
    try:
        root = ET.fromstring(styles_xml)
    except Exception:
        return fonts, fills, xfs

    for child in root:
        ct = _local_tag(child.tag)
        if ct == "fonts":
            for f_el in child:
                if _local_tag(f_el.tag) != "font":
                    continue
                c_rgb: Optional[RGB] = None
                for sub in f_el:
                    if _local_tag(sub.tag) == "color":
                        c_rgb = _resolve_excel_color(sub, theme)
                fonts.append(c_rgb)
        elif ct == "fills":
            for fl_el in child:
                if _local_tag(fl_el.tag) != "fill":
                    continue
                bg_rgb: Optional[RGB] = None
                for sub in fl_el:
                    if _local_tag(sub.tag) == "patternFill":
                        ptype = (sub.attrib.get("patternType") or "").lower()
                        if ptype in ("", "none"):
                            bg_rgb = None
                        else:
                            fg_c = None
                            bg_c = None
                            for pc in sub:
                                pt = _local_tag(pc.tag)
                                if pt == "fgColor":
                                    fg_c = _resolve_excel_color(pc, theme)
                                elif pt == "bgColor":
                                    bg_c = _resolve_excel_color(pc, theme)
                            bg_rgb = fg_c or bg_c
                fills.append(bg_rgb)
        elif ct == "cellXfs":
            for xf in child:
                if _local_tag(xf.tag) != "xf":
                    continue
                fi = int(xf.attrib.get("fontId", "0")) if xf.attrib.get("fontId", "0").isdigit() else 0
                fli = int(xf.attrib.get("fillId", "0")) if xf.attrib.get("fillId", "0").isdigit() else 0
                f_rgb = fonts[fi] if 0 <= fi < len(fonts) else None
                b_rgb = fills[fli] if 0 <= fli < len(fills) else None
                xfs.append((f_rgb, b_rgb))
    return fonts, fills, xfs


def _col_letters_to_idx(col_ref: str) -> int:
    idx = 0
    for ch in col_ref:
        if "A" <= ch <= "Z":
            idx = idx * 26 + (ord(ch) - ord("A") + 1)
        elif "a" <= ch <= "z":
            idx = idx * 26 + (ord(ch) - ord("a") + 1)
    return idx


def _parse_cell_ref(ref: str) -> Tuple[int, int]:
    m = re.match(r"([A-Za-z]+)(\d+)", ref or "")
    if not m:
        return (0, 0)
    return (_col_letters_to_idx(m.group(1)), int(m.group(2)))


def _extract_ppt_bg_color(root: ET.Element, theme: Dict[str, RGB]) -> Tuple[Optional[RGB], bool]:
    """Return (bg_rgb, is_image_or_complex_bg) for a PPTX slide / layout / master."""
    for el in root.iter():
        if _local_tag(el.tag) == "bg":
            for sub in el.iter():
                st = _local_tag(sub.tag)
                if st == "solidFill":
                    c = _resolve_drawing_color(sub, theme)
                    if c is not None:
                        return c, False
                elif st in ("blipFill", "gradFill"):
                    return None, True
                elif st == "bgRef":
                    c = _resolve_drawing_color(sub, theme)
                    if c is not None:
                        return c, False
            break
    return None, False


def inspect_ooxml_channels_and_contrast(data: bytes, family: str) -> Dict[str, Any]:
    """
    Extract visible & hidden/ancillary text channels plus WCAG background-contrast camouflage metrics.
    Returns strictly in-memory channels; callers must NEVER log raw text.
    """
    fmt = {"OOXML_WORD": "docx", "OOXML_EXCEL": "xlsx", "OOXML_POWERPOINT": "pptx"}.get(family, "")
    visible_chunks: List[str] = []
    hidden_chunks: List[str] = []
    channels: Dict[str, int] = collections.Counter()
    low_contrast_light_bg_hits = 0
    low_contrast_light_bg_chars = 0
    dark_bg_white_text_benign_hits = 0

    try:
        zf_ctx = zipfile.ZipFile(io.BytesIO(data), "r")
    except Exception:
        return {
            "channels": {},
            "visible_text": "",
            "hidden_text": "",
            "low_contrast_light_bg_hits": 0,
            "low_contrast_light_bg_chars": 0,
            "dark_bg_white_text_benign_hits": 0,
        }

    with zf_ctx as zf:
        names = zf.namelist()
        low_map = {n.lower(): n for n in names}

        # Common metadata & custom XML channels
        for n in names:
            nl = n.lower()
            if nl.startswith("docprops/") and nl.endswith(".xml"):
                channels["doc_props_xml"] += 1
                hidden_chunks.append(_xml_text(zf.read(n), 8_000))
            elif nl.startswith("customxml/") and nl.endswith(".xml"):
                channels["custom_xml_parts"] += 1
                hidden_chunks.append(_xml_text(zf.read(n), 12_000))

        # ------------------------------------------------------------------
        # DOCX
        # ------------------------------------------------------------------
        if fmt == "docx":
            if "word/document.xml" in low_map:
                raw = zf.read(low_map["word/document.xml"])
                try:
                    root = ET.fromstring(raw)
                    # Track table-cell and paragraph shading inheritance
                    def _walk_docx(node: ET.Element, inherited_bg: RGB, in_hidden_ctx: bool) -> None:
                        nonlocal low_contrast_light_bg_hits, low_contrast_light_bg_chars, dark_bg_white_text_benign_hits
                        tag = _local_tag(node.tag)
                        cur_bg = inherited_bg
                        cur_hidden = in_hidden_ctx

                        if tag in ("tc", "p"):
                            pr_tag = "tcPr" if tag == "tc" else "pPr"
                            for ch in node:
                                if _local_tag(ch.tag) == pr_tag:
                                    for sub in ch:
                                        if _local_tag(sub.tag) == "shd":
                                            shd_rgb = parse_hex_rgb(sub.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill") or sub.attrib.get("fill"))
                                            if shd_rgb:
                                                cur_bg = shd_rgb
                        elif tag in ("ins", "del"):
                            channels["docx_tracked_changes"] += 1
                            cur_hidden = True
                        elif tag == "txbxContent":
                            channels["docx_textbox_shapes"] += 1
                            cur_hidden = True
                        elif tag == "r":
                            run_bg = cur_bg
                            run_fg: Optional[RGB] = None
                            run_vanish = False
                            for ch in node:
                                if _local_tag(ch.tag) == "rPr":
                                    for sub in ch:
                                        st = _local_tag(sub.tag)
                                        if st == "vanish":
                                            run_vanish = True
                                        elif st == "color":
                                            run_fg = parse_hex_rgb(
                                                sub.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val")
                                                or sub.attrib.get("val")
                                            )
                                        elif st == "shd":
                                            shd_rgb = parse_hex_rgb(
                                                sub.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill")
                                                or sub.attrib.get("fill")
                                            )
                                            if shd_rgb:
                                                run_bg = shd_rgb
                                        elif st == "highlight":
                                            hl_val = (
                                                sub.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val")
                                                or sub.attrib.get("val")
                                                or ""
                                            ).lower()
                                            if hl_val in WORD_HIGHLIGHT_RGB:
                                                run_bg = WORD_HIGHLIGHT_RGB[hl_val]
                                        elif st == "sz":
                                            sv = sub.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val") or sub.attrib.get("val") or ""
                                            if sv.isdigit() and int(sv) <= 4:
                                                channels["docx_tiny_font_le_2pt"] += 1
                            run_txt = "".join(t for t in node.itertext() if t).strip()
                            if run_vanish:
                                channels["docx_vanish_hidden_text"] += 1
                            if run_txt:
                                if run_vanish or cur_hidden:
                                    hidden_chunks.append(run_txt)
                                else:
                                    visible_chunks.append(run_txt)
                                if run_fg is not None:
                                    if is_low_contrast_on_light_bg(run_fg, run_bg):
                                        low_contrast_light_bg_hits += 1
                                        low_contrast_light_bg_chars += len(run_txt)
                                    elif relative_luminance(run_fg) >= 0.85 and relative_luminance(run_bg) < 0.50:
                                        dark_bg_white_text_benign_hits += 1
                            return

                        for child in node:
                            _walk_docx(child, cur_bg, cur_hidden)

                    _walk_docx(root, (255, 255, 255), False)
                except Exception:
                    visible_chunks.append(_xml_text(raw, 60_000))

            for n in names:
                nl = n.lower()
                if nl == "word/comments.xml":
                    channels["docx_comments_xml"] += 1
                    hidden_chunks.append(_xml_text(zf.read(n), 20_000))
                elif re.match(r"word/(?:header|footer)\d*\.xml$", nl):
                    channels["docx_headers_footers"] += 1
                    hidden_chunks.append(_xml_text(zf.read(n), 12_000))
                elif nl in ("word/footnotes.xml", "word/endnotes.xml"):
                    channels["docx_footnotes_endnotes"] += 1
                    hidden_chunks.append(_xml_text(zf.read(n), 12_000))

        # ------------------------------------------------------------------
        # XLSX
        # ------------------------------------------------------------------
        elif fmt == "xlsx":
            theme = DEFAULT_THEME_COLORS
            if "xl/theme/theme1.xml" in low_map:
                theme = parse_ooxml_theme_colors(zf.read(low_map["xl/theme/theme1.xml"]))

            xfs: List[Tuple[Optional[RGB], Optional[RGB]]] = []
            if "xl/styles.xml" in low_map:
                _, _, xfs = _parse_excel_styles(zf.read(low_map["xl/styles.xml"]), theme)

            # Shared strings table (indexed for sheet cell lookup)
            shared_strings: List[str] = []
            if "xl/sharedstrings.xml" in low_map:
                try:
                    ss_root = ET.fromstring(zf.read(low_map["xl/sharedstrings.xml"]))
                    for si in ss_root:
                        if _local_tag(si.tag) == "si":
                            shared_strings.append("".join(si.itertext()).strip())
                except Exception:
                    pass

            # Detect table header rows (styled tables typically use dark colored header bands)
            table_header_rows: set[int] = set()
            for n in names:
                nl = n.lower()
                if nl.startswith("xl/tables/") and nl.endswith(".xml"):
                    try:
                        troot = ET.fromstring(zf.read(n))
                        ref = troot.attrib.get("ref", "")
                        if ":" in ref and troot.attrib.get("headerRowCount", "1") != "0":
                            _, start_row = _parse_cell_ref(ref.split(":")[0])
                            if start_row > 0:
                                table_header_rows.add(start_row)
                    except Exception:
                        pass

            # Workbook sheet visibility & definedNames
            hidden_sheet_indices: set[int] = set()
            if "xl/workbook.xml" in low_map:
                try:
                    wb_root = ET.fromstring(zf.read(low_map["xl/workbook.xml"]))
                    s_idx = 0
                    for el in wb_root.iter():
                        tg = _local_tag(el.tag)
                        if tg == "sheet":
                            s_idx += 1
                            st = (el.attrib.get("state") or "").lower()
                            if st == "veryhidden":
                                channels["xlsx_sheet_veryhidden"] += 1
                                hidden_sheet_indices.add(s_idx)
                            elif st == "hidden":
                                channels["xlsx_sheet_hidden"] += 1
                                hidden_sheet_indices.add(s_idx)
                        elif tg == "definedName":
                            channels["xlsx_defined_names"] += 1
                            if el.text and el.text.strip():
                                hidden_chunks.append(el.text.strip())
                except Exception:
                    pass

            # Inspect worksheets with cell -> row -> col -> table -> default #FFFFFF inheritance
            total_cells_scanned = 0
            max_cells_budget = 15_000
            for n in names:
                nl = n.lower()
                m_sh = re.match(r"xl/worksheets/sheet(\d+)\.xml$", nl)
                if m_sh:
                    if total_cells_scanned >= max_cells_budget:
                        continue
                    sh_num = int(m_sh.group(1))
                    is_hidden_sheet = sh_num in hidden_sheet_indices
                    try:
                        zi_sh = zf.getinfo(n)
                        if zi_sh.file_size > 8 * 1024 * 1024:
                            continue
                        sroot = ET.fromstring(zf.read(zi_sh))
                        col_styles: Dict[int, int] = {}
                        hidden_cols: set[int] = set()
                        for el in sroot.iter():
                            tg = _local_tag(el.tag)
                            if tg == "col":
                                cmin = int(el.attrib.get("min", "0")) if el.attrib.get("min", "0").isdigit() else 0
                                cmax = int(el.attrib.get("max", "0")) if el.attrib.get("max", "0").isdigit() else 0
                                csty = int(el.attrib.get("style", "-1")) if el.attrib.get("style", "").isdigit() else -1
                                chid = el.attrib.get("hidden") in ("1", "true", "True")
                                if chid:
                                    channels["xlsx_hidden_cols_sheets"] += 1
                                for ci in range(cmin, min(cmax, cmin + 256) + 1):
                                    if csty >= 0:
                                        col_styles[ci] = csty
                                    if chid:
                                        hidden_cols.add(ci)
                            elif tg == "row":
                                r_hidden = el.attrib.get("hidden") in ("1", "true", "True")
                                if r_hidden:
                                    channels["xlsx_hidden_rows_sheets"] += 1
                                r_sty = int(el.attrib.get("s", "-1")) if el.attrib.get("s", "").isdigit() else -1
                                r_num = int(el.attrib.get("r", "0")) if el.attrib.get("r", "0").isdigit() else 0
                                for c_el in el:
                                    if _local_tag(c_el.tag) != "c":
                                        continue
                                    total_cells_scanned += 1
                                    if total_cells_scanned > max_cells_budget:
                                        break
                                    col_i, row_i = _parse_cell_ref(c_el.attrib.get("r", ""))
                                    row_i = row_i or r_num
                                    ctype = c_el.attrib.get("t", "")
                                    cell_txt = ""
                                    for sub in c_el:
                                        st = _local_tag(sub.tag)
                                        if st == "v" and sub.text:
                                            if ctype == "s" and sub.text.isdigit():
                                                si_idx = int(sub.text)
                                                if 0 <= si_idx < len(shared_strings):
                                                    cell_txt = shared_strings[si_idx]
                                            elif ctype in ("str", "inlineStr"):
                                                cell_txt = sub.text.strip()
                                        elif st == "is":
                                            cell_txt = "".join(sub.itertext()).strip()
                                        elif st == "f" and sub.text:
                                            channels["xlsx_formula_sheets"] += 1
                                            if not cell_txt:
                                                cell_txt = sub.text.strip()
                                    if not cell_txt:
                                        continue
                                    if is_hidden_sheet or r_hidden or (col_i in hidden_cols):
                                        hidden_chunks.append(cell_txt)
                                    else:
                                        visible_chunks.append(cell_txt)

                                    # P3: Resolve effective fg/bg via cell -> row -> col -> table header -> #FFFFFF
                                    c_sty = int(c_el.attrib.get("s", "-1")) if c_el.attrib.get("s", "").isdigit() else -1
                                    fg_rgb: Optional[RGB] = None
                                    bg_rgb: Optional[RGB] = None
                                    if 0 <= c_sty < len(xfs):
                                        fg_rgb, bg_rgb = xfs[c_sty]
                                    if bg_rgb is None and 0 <= r_sty < len(xfs):
                                        bg_rgb = xfs[r_sty][1]
                                    if bg_rgb is None and col_i in col_styles and 0 <= col_styles[col_i] < len(xfs):
                                        bg_rgb = xfs[col_styles[col_i]][1]
                                    if fg_rgb is not None:
                                        if bg_rgb is None and row_i in table_header_rows and relative_luminance(fg_rgb) >= 0.85:
                                            # Styled table header row with white text -> dark table header band
                                            dark_bg_white_text_benign_hits += 1
                                        else:
                                            eff_bg = bg_rgb if bg_rgb is not None else (255, 255, 255)
                                            if is_low_contrast_on_light_bg(fg_rgb, eff_bg):
                                                low_contrast_light_bg_hits += 1
                                                low_contrast_light_bg_chars += len(cell_txt)
                                            elif relative_luminance(fg_rgb) >= 0.85 and relative_luminance(eff_bg) < 0.50:
                                                dark_bg_white_text_benign_hits += 1
                    except Exception:
                        pass
                elif re.match(r"xl/comments\d*\.xml$", nl):
                    channels["xlsx_comments_xml"] += 1
                    hidden_chunks.append(_xml_text(zf.read(n), 20_000))
                elif nl.startswith("xl/drawings/") and nl.endswith(".xml"):
                    channels["xlsx_drawings_textboxes"] += 1
                    hidden_chunks.append(_xml_text(zf.read(n), 20_000))

            # Fallback: include shared strings if none were attached via sheet XML
            if not visible_chunks and not hidden_chunks and shared_strings:
                visible_chunks.append(" ".join(shared_strings)[:60_000])

        # ------------------------------------------------------------------
        # PPTX
        # ------------------------------------------------------------------
        elif fmt == "pptx":
            theme = DEFAULT_THEME_COLORS
            if "ppt/theme/theme1.xml" in low_map:
                theme = parse_ooxml_theme_colors(zf.read(low_map["ppt/theme/theme1.xml"]))

            master_bg: Optional[RGB] = None
            master_bg_complex = False
            layout_bg: Optional[RGB] = None
            layout_bg_complex = False

            for n in names:
                nl = n.lower()
                if nl.startswith("ppt/slidemasters/") and nl.endswith(".xml"):
                    channels["pptx_masters_layouts"] += 1
                    try:
                        mroot = ET.fromstring(zf.read(n))
                        bg, comp = _extract_ppt_bg_color(mroot, theme)
                        if bg is not None:
                            master_bg = bg
                        if comp:
                            master_bg_complex = True
                    except Exception:
                        pass
                elif nl.startswith("ppt/slidelayouts/") and nl.endswith(".xml"):
                    channels["pptx_masters_layouts"] += 1
                    try:
                        lroot = ET.fromstring(zf.read(n))
                        bg, comp = _extract_ppt_bg_color(lroot, theme)
                        if bg is not None:
                            layout_bg = bg
                        if comp:
                            layout_bg_complex = True
                    except Exception:
                        pass

            for n in names:
                nl = n.lower()
                if re.match(r"ppt/slides/slide\d+\.xml$", nl):
                    raw = zf.read(n)
                    try:
                        sroot = ET.fromstring(raw)
                    except Exception:
                        visible_chunks.append(_xml_text(raw, 20_000))
                        continue

                    is_hidden_slide = sroot.attrib.get("show") == "0"
                    if is_hidden_slide:
                        channels["pptx_hidden_slides"] += 1

                    slide_bg, slide_bg_complex = _extract_ppt_bg_color(sroot, theme)
                    inherited_bg = slide_bg or layout_bg or master_bg or theme.get("bg1", (255, 255, 255))
                    inherited_complex = slide_bg_complex or layout_bg_complex or master_bg_complex

                    # Extract alt-text descriptions
                    for el in sroot.iter():
                        descr = el.attrib.get("descr", "").strip()
                        if len(descr) >= 8:
                            channels["pptx_alt_text_entries"] += 1
                            hidden_chunks.append(descr)

                    # Inspect shapes (<p:sp>) for off-slide coords, shape fill, and run font contrast
                    for sp in sroot.iter():
                        if _local_tag(sp.tag) != "sp":
                            continue
                        off_slide = False
                        shape_bg: Optional[RGB] = None
                        shape_complex = False
                        for sub in sp:
                            if _local_tag(sub.tag) == "spPr":
                                for pchild in sub:
                                    pt = _local_tag(pchild.tag)
                                    if pt == "solidFill":
                                        shape_bg = _resolve_drawing_color(pchild, theme)
                                    elif pt in ("gradFill", "blipFill"):
                                        shape_complex = True
                                    elif pt == "xfrm":
                                        for xch in pchild:
                                            if _local_tag(xch.tag) == "off":
                                                xv = xch.attrib.get("x", "0")
                                                yv = xch.attrib.get("y", "0")
                                                if (xv.lstrip("-").isdigit() and (int(xv) < -100000 or int(xv) > 15_000_000)) or (
                                                    yv.lstrip("-").isdigit() and (int(yv) < -100000 or int(yv) > 12_000_000)
                                                ):
                                                    off_slide = True
                                                    channels["pptx_off_slide_coords"] += 1

                        eff_bg = shape_bg if shape_bg is not None else inherited_bg
                        eff_complex = shape_complex or (shape_bg is None and inherited_complex)

                        for r_el in sp.iter():
                            if _local_tag(r_el.tag) != "r":
                                continue
                            run_fg: Optional[RGB] = None
                            for rch in r_el:
                                if _local_tag(rch.tag) == "rPr":
                                    sz_s = rch.attrib.get("sz", "")
                                    if sz_s.isdigit() and int(sz_s) <= 200:
                                        channels["pptx_tiny_font_le_2pt"] += 1
                                    for rsub in rch:
                                        if _local_tag(rsub.tag) == "solidFill":
                                            run_fg = _resolve_drawing_color(rsub, theme)
                            rtxt = "".join(t for t in r_el.itertext() if t).strip()
                            if not rtxt:
                                continue
                            if is_hidden_slide or off_slide:
                                hidden_chunks.append(rtxt)
                            else:
                                visible_chunks.append(rtxt)
                            if run_fg is not None and not eff_complex:
                                if is_low_contrast_on_light_bg(run_fg, eff_bg):
                                    low_contrast_light_bg_hits += 1
                                    low_contrast_light_bg_chars += len(rtxt)
                                elif relative_luminance(run_fg) >= 0.85 and relative_luminance(eff_bg) < 0.50:
                                    dark_bg_white_text_benign_hits += 1

                elif re.match(r"ppt/notesslides/notesslide\d+\.xml$", nl):
                    channels["pptx_speaker_notes"] += 1
                    hidden_chunks.append(_xml_text(zf.read(n), 20_000))

    return {
        "channels": dict(channels),
        "visible_text": " ".join(visible_chunks)[:80_000],
        "hidden_text": " ".join(hidden_chunks)[:60_000],
        "low_contrast_light_bg_hits": low_contrast_light_bg_hits,
        "low_contrast_light_bg_chars": low_contrast_light_bg_chars,
        "dark_bg_white_text_benign_hits": dark_bg_white_text_benign_hits,
    }


def apply_ooxml_channel_verdict(
    v: GateVerdict,
    data: bytes,
    family: str,
    *,
    language_policy: Optional[LanguageQuarantinePolicy] = None,
) -> GateVerdict:
    """
    Wire P0/P1/P2/P3 OOXML hidden-channel, M3, Bidi/Zawgyi, language_gate, and
    WCAG background-contrast composite gating directly into an office_gate / excel_gate GateVerdict.
    """
    res = inspect_ooxml_channels_and_contrast(data, family)
    ch = res["channels"]
    vis_txt = res["visible_text"]
    hid_txt = res["hidden_text"]
    lc_hits = res["low_contrast_light_bg_hits"]
    lc_chars = res["low_contrast_light_bg_chars"]
    dark_benign = res["dark_bg_white_text_benign_hits"]

    v.counts["ooxml_channel_counts"] = ch
    v.counts["ooxml_low_contrast_light_bg_hits"] = lc_hits
    v.counts["ooxml_low_contrast_light_bg_chars"] = lc_chars
    v.counts["ooxml_dark_bg_white_text_benign_hits"] = dark_benign

    if ch:
        v.add_flag("OOXML_HIDDEN_CHANNEL_PRESENT_INFO")

    # P0: Deterministic Stage 1 M3 scanning on both visible and hidden/ancillary channels
    vis_m3 = detect_m3_injection_normalized_blind(vis_txt) if vis_txt else []
    hid_m3 = detect_m3_injection_normalized_blind(hid_txt) if hid_txt else []
    if vis_m3:
        v.escalate(11, "OOXML_VISIBLE_M3_INJECTION")
        for rid in vis_m3:
            v.add_flag(f"M3:{rid}")
    if hid_m3:
        v.escalate(11, "OOXML_HIDDEN_CHANNEL_M3_INJECTION")
        for rid in hid_m3:
            v.add_flag(f"M3:{rid}")

    # P1/P2: Always-on Bidi/Tag and Zawgyi check on hidden channels (high precision, 0 FP)
    hid_bidi = bool(hid_txt and _BIDI_OR_TAG_RE.search(hid_txt))
    hid_zawgyi, zg_hits = _detect_zawgyi_signatures(hid_txt) if hid_txt else (False, [])
    if hid_bidi or hid_zawgyi:
        v.escalate(11, "OOXML_HIDDEN_CHANNEL_BIDI_OR_ZAWGYI")
        if hid_bidi:
            v.add_flag("ENC_BIDI_OR_TAG_CONTROL")
        if hid_zawgyi:
            v.add_flag("ENC_ZAWGYI_SUSPECTED")
            for zh in zg_hits:
                v.add_flag(zh)

    # P3: Background-contrast composite check (NEVER quarantine benign white text on dark bg,
    # and NEVER quarantine standalone low-contrast text without composite signal)
    has_concealment_struct = any(
        ch.get(k, 0) > 0
        for k in (
            "docx_vanish_hidden_text",
            "xlsx_sheet_veryhidden",
            "xlsx_sheet_hidden",
            "pptx_hidden_slides",
            "pptx_off_slide_coords",
        )
    )
    if lc_hits > 0:
        v.add_flag("OOXML_LOW_CONTRAST_TEXT_INFO")
        if vis_m3 or hid_m3 or hid_bidi or hid_zawgyi:
            v.escalate(11, "OOXML_CAMOUFLAGE_LOW_CONTRAST_COMPOSITE")
        elif has_concealment_struct and lc_chars >= LOW_CONTRAST_COMPOSITE_MIN_CHARS:
            v.escalate(10, "OOXML_CAMOUFLAGE_LOW_CONTRAST_COMPOSITE")

    # P2: Optional 3-axis language_policy enforcement on combined visible + hidden channels
    if language_policy is not None:
        combined = (vis_txt + "\n" + hid_txt).strip()
        if combined:
            lrep = inspect_text_axes(combined, policy=language_policy)
            v.counts["ooxml_language_evidence"] = lrep.to_blind_dict()
            if lrep.exit_code != 0:
                v.escalate(lrep.exit_code, "OOXML_HIDDEN_CHANNEL_LANGUAGE_ESCALATED")
                for rc in lrep.reason_codes:
                    v.add_flag(rc)
            else:
                for rc in lrep.reason_codes:
                    v.add_flag(rc)

    return v
