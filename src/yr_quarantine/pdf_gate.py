#!/usr/bin/env python3
"""
YamRail Blind Quarantine — PDF Gate (Draft v0.3.2)
Python 3.11+ stdlib only. Non-executing, strictly blind-logging.

v0.3.2 Hardening:
  - Multi-filter stream decoding (/FlateDecode, /ASCII85Decode, /ASCIIHexDecode, chains)
    across all streams including incremental updates (post-%%EOF).
  - PDF literal/hex/UTF-16BE/TJ-array string decoding + NFKC + zero-width strip + comment strip
    and cross-stream concatenation before M3 indirect prompt injection scanning.
  - Unicode Tags (U+E0001..U+E007F) & Bidi control (U+202A..U+202E, U+2066..U+2069) detection
    (explicitly allowing legacy U+FFFD replacement chars from missing ToUnicode CMaps).
  - Lightweight stateful content-stream inspector for visual/rendering camouflage:
      * White-on-white / same-color-as-rect text
      * Effective tiny font size (Tf * Tm * CTM < 1.5pt)
      * Far out-of-bounds text (> 200pt beyond CropBox/MediaBox) & zero-area clip (0 0 0 0 re W n)
      * Zero-alpha /ExtGState (/ca <= 0.02) active during text draw
      * Hybrid / non-OCR 3 Tr invisible text (allowing clean full-page scan OCR)
      * Hidden OCG (/OFF) directive text (allowing benign CAD dimension/symbol layers)
  - Hidden annotations (/F 2 Hidden, /F 32 NoView) and AcroForm /V + XMP + /Info M3 scanning.
"""

from __future__ import annotations

import base64
from dataclasses import replace as _dc_replace
import math
import re
import zlib
from typing import Any, Dict, List, Optional, Set, Tuple

from .common import (
    GateVerdict,
    detect_m3_injection_blind,
    detect_m3_injection_bytes_blind,
    detect_m3_injection_normalized_blind,
)
from .language_gate import LanguageQuarantinePolicy, analyze_text_language_evidence
from .ooxml_channels import is_low_contrast_on_light_bg

MAX_FLATE_STREAM_OUT = 4 * 1024 * 1024
MAX_FLATE_TOTAL_OUT = 32 * 1024 * 1024
MAX_CONTENT_PARSE_BYTES = 512 * 1024
MAX_TOTAL_CONTENT_PARSE_BYTES = 4 * 1024 * 1024
MAX_STREAMS_TO_DECODE = 2048

HIGH_RISK_TOKENS = (
    "/JavaScript", "/JS", "/Launch", "/SubmitForm", "/GoToR", "/XFA", "/RichMedia",
    "/EmbeddedFile", "/FileAttachment", "/ImportData", "/Movie",
)
ALL_SCAN_TOKENS = HIGH_RISK_TOKENS + ("/AA", "/OpenAction", "/AcroForm", "/URI", "/ObjStm", "/Encrypt")
BENIGN_IMAGE_FILTERS = frozenset({"DCTDecode", "DCT", "JPXDecode", "JBIG2Decode", "CCITTFaxDecode", "CCF"})
_PDF_NAME_HEX_RE = re.compile(rb"(/[A-Za-z0-9_.\-+]*#[0-9A-Fa-f]{2}[A-Za-z0-9_.\-+#]*)")
_HEX_ESC_RE = re.compile(rb"#([0-9A-Fa-f]{2})")

_COMPILED_TOKEN_RES: Dict[str, re.Pattern[bytes]] = {
    tok: re.compile(re.escape(tok.encode("ascii")) + rb"(?![A-Za-z0-9])")
    for tok in ALL_SCAN_TOKENS
}
_PDF_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\n?endstream", re.DOTALL)
_FILTER_ARR_RE = re.compile(rb"/Filter\s*\[([^\]]{1,256})\]")
_FILTER_ONE_RE = re.compile(rb"/Filter\s*/([A-Za-z0-9]+)")
_BOX_RE = re.compile(
    rb"/(?:CropBox|MediaBox)\s*\[\s*(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s*\]"
)
_OBJ_DEF_RE = re.compile(rb"(\d+)\s+\d+\s+obj\b(.*?)endobj", re.DOTALL)
_OBJ_HDR_RE = re.compile(rb"(?:^|[\r\n])\s*\d+\s+\d+\s+obj\b")
_EXTGSTATE_INLINE_RE = re.compile(rb"/([A-Za-z0-9_.\-+]+)\s*<<([^<>]{0,400}/ca\s+([0-9.]+)[^<>]{0,200})>>")
_EXTGSTATE_REF_RE = re.compile(rb"/ExtGState\s*<<([^<>]{0,1024})>>")
_NAME_REF_RE = re.compile(rb"/([A-Za-z0-9_.\-+]+)\s+(\d+)\s+\d+\s+R\b")
_CA_VAL_RE = re.compile(rb"/ca\s+([0-9.]+)\b")
_OCG_OFF_RE = re.compile(rb"/OFF\s*\[([^\]]{0,2048})\]")
_OBJ_REF_RE = re.compile(rb"(\d+)\s+\d+\s+R\b")
_PROPERTIES_RE = re.compile(rb"/Properties\s*<<([^<>]{0,2048})>>")
_ANNOT_OBJ_RE = re.compile(rb"<<(?:[^<>]|<<[^<>]*>>){0,2000}>>", re.DOTALL)
_ANNOT_SUBTYPE_RE = re.compile(rb"/Subtype\s*/([A-Za-z0-9]+)")
_ANNOT_F_RE = re.compile(rb"/F\s+(\d+)\b")
_CONTENTS_LIT_RE = re.compile(rb"/Contents\s*\(([^)]{1,2000})\)")
_CONTENTS_HEX_RE = re.compile(rb"/Contents\s*<([0-9A-Fa-f\s]{2,4000})>")
_FORM_V_LIT_RE = re.compile(rb"/V\s*\(([^)]{1,2000})\)")
_FORM_V_HEX_RE = re.compile(rb"/V\s*<([0-9A-Fa-f\s]{2,4000})>")
_IMAGE_XOBJ_RE = re.compile(rb"/Subtype\s*/Image\b")
_XMP_RE = re.compile(rb"<x:xmpmeta.*?</x:xmpmeta>", re.DOTALL | re.IGNORECASE)
_INFO_LIT_RE = re.compile(rb"/(?:Title|Author|Subject|Keywords|Creator|Producer)\s*\(([^)]{1,2000})\)")
_INFO_HEX_RE = re.compile(rb"/(?:Title|Author|Subject|Keywords|Creator|Producer)\s*<([0-9A-Fa-f\s]{2,4000})>")
_URI_LIT_RE = re.compile(rb"/URI\s*\(([^)]{1,1024})\)")
_URI_HEX_RE = re.compile(rb"/URI\s*<([0-9A-Fa-f\s]{2,2048})>")
_DANGEROUS_URI_SCHEME_RE = re.compile(r"^\s*(?:javascript|vbscript|file|data|ms-msdt|search-ms):|^\s*\\\\", re.IGNORECASE)

_BIDI_CHARS = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
_ZW_CHARS = frozenset("\u200b\u200c\u200d\ufeff\u2060")
_ASCII_ZW_SPLIT_RE = re.compile(r"[A-Za-z][\u200b\u200c\u200d\ufeff\u2060]+[A-Za-z]")


def _normalize_pdf_name_escapes(buf: bytes) -> bytes:
    """H4 fix: decode PDF #xx hex escapes inside /Name tokens before scanning."""
    if b"#" not in buf:
        return buf
    return _PDF_NAME_HEX_RE.sub(
        lambda m: _HEX_ESC_RE.sub(lambda hm: bytes([int(hm.group(1), 16)]), m.group(1)),
        buf,
    )


def _count_tokens(buf: bytes) -> Dict[str, int]:
    norm = _normalize_pdf_name_escapes(buf)
    counts: Dict[str, int] = {}
    for tok, pat in _COMPILED_TOKEN_RES.items():
        n = len(pat.findall(norm))
        if n > 0:
            counts[tok] = n
    return counts


def _extract_filters(header_window: bytes) -> List[str]:
    # Inspect the last dictionary before `stream`
    pos = header_window.rfind(b"<<")
    sub = header_window[pos:] if pos != -1 else header_window
    m_arr = _FILTER_ARR_RE.search(sub)
    if m_arr:
        return [x.decode("ascii", errors="ignore") for x in re.findall(rb"/([A-Za-z0-9]+)", m_arr.group(1))]
    m_one = _FILTER_ONE_RE.search(sub)
    if m_one:
        return [m_one.group(1).decode("ascii", errors="ignore")]
    return []


def _apply_single_filter(name: str, raw: bytes) -> Optional[bytes]:
    if name in ("FlateDecode", "Fl"):
        for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
            try:
                out = zlib.decompressobj(wbits).decompress(raw, MAX_FLATE_STREAM_OUT)
                if out:
                    return out
            except zlib.error:
                continue
        return None
    if name in ("ASCII85Decode", "A85"):
        cleaned = raw.strip()
        try:
            # Handle with or without ~> end marker
            if cleaned.endswith(b"~>"):
                return base64.a85decode(cleaned, adobe=True)
            return base64.a85decode(cleaned, adobe=False)
        except Exception:
            try:
                return base64.a85decode(cleaned + b"~>", adobe=True)
            except Exception:
                return None
    if name in ("ASCIIHexDecode", "AHx"):
        s = raw.split(b">", 1)[0]
        s = re.sub(rb"\s+", b"", s)
        if not s:
            return None
        if len(s) % 2 == 1:
            s += b"0"
        try:
            return bytes.fromhex(s.decode("ascii"))
        except Exception:
            return None
    return None


def _decode_pdf_stream(raw: bytes, filters: List[str]) -> Tuple[Optional[bytes], bool, Optional[str]]:
    """
    Decode stream using declared filter chain, or fallback FlateDecode.
    Returns (bytes_or_None, was_encoded, fail_closed_flag_or_None).
    """
    if filters:
        cur = raw
        applied = False
        for fname in filters[:4]:
            if fname in ("FlateDecode", "Fl", "ASCII85Decode", "A85", "ASCIIHexDecode", "AHx"):
                if fname in ("FlateDecode", "Fl"):
                    # Detect silent truncation above MAX_FLATE_STREAM_OUT
                    dec_out: Optional[bytes] = None
                    truncated = False
                    for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
                        try:
                            dobj = zlib.decompressobj(wbits)
                            out = dobj.decompress(cur, MAX_FLATE_STREAM_OUT)
                            if out:
                                dec_out = out
                                if dobj.unconsumed_tail:
                                    truncated = True
                                break
                        except zlib.error:
                            continue
                    if dec_out is None:
                        return None, False, None
                    cur = dec_out
                    applied = True
                    if truncated:
                        return cur, True, "PDF_STREAM_TRUNCATED"
                else:
                    nxt = _apply_single_filter(fname, cur)
                    if nxt is None:
                        return None, False, None
                    cur = nxt
                    applied = True
                    if len(cur) > MAX_FLATE_STREAM_OUT:
                        return cur[:MAX_FLATE_STREAM_OUT], True, "PDF_STREAM_TRUNCATED"
            elif fname in BENIGN_IMAGE_FILTERS:
                # Image-only raster filter (JPEG/JPEG2000/JBIG2/Fax) -> safe skip
                return None, False, None
            else:
                # H5 fix: unsupported non-image filter (e.g. LZWDecode, RunLengthDecode, Crypt) -> fail closed
                return None, False, "PDF_UNSUPPORTED_STREAM_FILTER"
        return (cur, True, None) if applied else (None, False, None)

    # Fallback: try FlateDecode if stream header wasn't parsed
    fl = _apply_single_filter("FlateDecode", raw)
    if fl is not None:
        return fl, True, None
    return None, False, None


def _decode_pdf_bytes_checked(raw: bytes) -> Tuple[str, bool]:
    """
    Decode PDF string bytes and report whether the bytes represent verified Unicode text
    (UTF-16BE/LE BOM or valid control-free UTF-8) vs unresolved raw CID/latin-1 glyph bytes.
    """
    if not raw:
        return "", False
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", errors="ignore"), True
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", errors="ignore"), True
    # Reject raw CID glyph-ID byte sequences containing NUL or C0/C1 control bytes
    has_ctl = any((b < 0x20 and b not in (0x09, 0x0A, 0x0D)) or (0x7F <= b <= 0x9F) for b in raw)
    try:
        dec = raw.decode("utf-8", errors="strict")
        return dec, (not has_ctl)
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="ignore"), False


def _decode_pdf_bytes_to_str(raw: bytes) -> str:
    return _decode_pdf_bytes_checked(raw)[0]


def _decode_pdf_literal_checked(raw: bytes) -> Tuple[str, bool]:
    """Decode PDF literal string contents and return (text, is_verified_unicode)."""
    out = bytearray()
    i = 0
    n = len(raw)
    while i < n:
        b = raw[i]
        if b == 0x5C and i + 1 < n:  # backslash
            nxt = raw[i + 1]
            if nxt == 0x0A:  # \n line continuation
                i += 2
                continue
            if nxt == 0x0D:  # \r or \r\n line continuation
                i += 3 if (i + 2 < n and raw[i + 2] == 0x0A) else 2
                continue
            if 0x30 <= nxt <= 0x37:  # octal \ddd
                end = i + 2
                while end < n and end < i + 4 and 0x30 <= raw[end] <= 0x37:
                    end += 1
                out.append(int(raw[i + 1 : end], 8) & 0xFF)
                i = end
                continue
            esc_map = {
                0x6E: 0x0A,  # n
                0x72: 0x0D,  # r
                0x74: 0x09,  # t
                0x62: 0x08,  # b
                0x66: 0x0C,  # f
                0x28: 0x28,  # (
                0x29: 0x29,  # )
                0x5C: 0x5C,  # \
            }
            out.append(esc_map.get(nxt, nxt))
            i += 2
            continue
        out.append(b)
        i += 1
    return _decode_pdf_bytes_checked(bytes(out))


def _decode_pdf_literal(raw: bytes) -> str:
    """Decode PDF literal string contents (inside parentheses) handling escapes, octal, line-cont."""
    return _decode_pdf_literal_checked(raw)[0]


def _decode_pdf_hex_checked(hex_raw: bytes) -> Tuple[str, bool]:
    cleaned = re.sub(rb"\s+", b"", hex_raw)
    if not cleaned:
        return "", False
    if len(cleaned) % 2 == 1:
        cleaned += b"0"
    try:
        raw = bytes.fromhex(cleaned.decode("ascii"))
    except Exception:
        return "", False
    return _decode_pdf_bytes_checked(raw)


def _decode_pdf_hex(hex_raw: bytes) -> str:
    return _decode_pdf_hex_checked(hex_raw)[0]


def _scan_unicode_anomalies_blind(text: str) -> Tuple[Set[str], str]:
    """
    Detect Unicode Tags (U+E0001..U+E007F), Bidi controls, and abnormal ZWSP word-splitting.
    Explicitly ignores U+FFFD (legacy missing ToUnicode CMap).
    Returns (flags_set, decoded_unicode_tag_ascii).
    """
    flags: Set[str] = set()
    tag_chars: List[str] = []
    has_bidi = False
    for ch in text:
        cp = ord(ch)
        if 0xE0001 <= cp <= 0xE007F:
            if 0xE0020 <= cp <= 0xE007E:
                tag_chars.append(chr(cp - 0xE0000))
            flags.add("PDF_UNICODE_TAGS_DETECTED")
        elif ch in _BIDI_CHARS:
            has_bidi = True
    if has_bidi:
        flags.add("PDF_BIDI_CONTROL_DETECTED")
    if len(_ASCII_ZW_SPLIT_RE.findall(text)) >= 3:
        flags.add("PDF_ABNORMAL_ZWSP_SPLIT")
    return flags, "".join(tag_chars)


def _parse_zero_alpha_gs_names(data: bytes) -> Set[str]:
    """Find /ExtGState resource names whose /ca (non-stroking fill alpha) <= 0.02."""
    zero_gs: Set[str] = set()
    for m in _EXTGSTATE_INLINE_RE.finditer(data):
        try:
            if float(m.group(3)) <= 0.02:
                zero_gs.add(m.group(1).decode("ascii", errors="ignore"))
        except ValueError:
            pass

    # Indirect /ExtGState << /GS1 12 0 R >>
    gs_refs: Dict[int, Set[str]] = {}
    for m in _EXTGSTATE_REF_RE.finditer(data):
        for rm in _NAME_REF_RE.finditer(m.group(1)):
            name = rm.group(1).decode("ascii", errors="ignore")
            obj_num = int(rm.group(2))
            gs_refs.setdefault(obj_num, set()).add(name)

    if gs_refs:
        for om in _OBJ_DEF_RE.finditer(data):
            onum = int(om.group(1))
            if onum not in gs_refs:
                continue
            cm = _CA_VAL_RE.search(om.group(2)[:512])
            if cm:
                try:
                    if float(cm.group(1)) <= 0.02:
                        zero_gs.update(gs_refs[onum])
                except ValueError:
                    pass
    return zero_gs


def _parse_hidden_ocg_names(data: bytes) -> Set[str]:
    """Find /Properties OCG resource names (e.g. OC1) pointing to /OCProperties /D /OFF layers."""
    off_objs: Set[int] = set()
    for m in _OCG_OFF_RE.finditer(data):
        for rm in _OBJ_REF_RE.finditer(m.group(1)):
            off_objs.add(int(rm.group(1)))
    if not off_objs:
        return set()
    hidden_names: Set[str] = set()
    for pm in _PROPERTIES_RE.finditer(data):
        for rm in _NAME_REF_RE.finditer(pm.group(1)):
            if int(rm.group(2)) in off_objs:
                hidden_names.add(rm.group(1).decode("ascii", errors="ignore"))
    return hidden_names


def _parse_page_bbox(data: bytes) -> Tuple[float, float, float, float]:
    """Parse union bounding box across /CropBox and /MediaBox (default A4 0 0 595 842)."""
    xs0: List[float] = []
    ys0: List[float] = []
    xs1: List[float] = []
    ys1: List[float] = []
    for m in _BOX_RE.finditer(data):
        try:
            x0, y0, x1, y1 = float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))
            xs0.append(min(x0, x1))
            ys0.append(min(y0, y1))
            xs1.append(max(x0, x1))
            ys1.append(max(y0, y1))
        except ValueError:
            continue
    if not xs0:
        return (0.0, 0.0, 595.0, 842.0)
    return (min(xs0), min(ys0), max(xs1), max(ys1))


# Strictly linear-time O(N) token regex (zero nested quantifiers, zero ReDoS risk)
_CS_TOK_RE = re.compile(
    rb"%[^\r\n]*"
    rb"|<<|>>|\[|\]"
    rb"|\((?:[^()\\]|\\.)*\)"
    rb"|<[0-9A-Fa-f\s]*>"
    rb"|/[A-Za-z0-9_.\-+]+"
    rb"|[+-]?(?:\d+\.?\d*|\.\d+)"
    rb"|[A-Za-z*'\"][A-Za-z0-9*'\"]*"
)


def _tokenize_content_stream(buf: bytes) -> List[Tuple[str, Any]]:
    """
    Guaranteed O(N) non-backtracking C-regex PDF content stream tokenizer (pure stdlib).
    """
    tokens: List[Tuple[str, Any]] = []
    in_arr = False
    arr_parts: List[str] = []
    dict_depth = 0

    for m in _CS_TOK_RE.finditer(buf):
        tok = m.group(0)
        c = tok[0]
        if c == 0x25:  # % comment
            continue
        if tok == b"<<":
            dict_depth += 1
            continue
        if tok == b">>":
            if dict_depth > 0:
                dict_depth -= 1
            continue
        if dict_depth > 0:
            continue
        if tok == b"[":
            in_arr = True
            arr_parts = []
            continue
        if tok == b"]":
            if in_arr:
                tokens.append(("ARR", arr_parts))
                arr_parts = []
                in_arr = False
            continue
        if in_arr:
            if c == 0x28:
                arr_parts.append(_decode_pdf_literal_checked(tok[1:-1]))
            elif c == 0x3C:
                arr_parts.append(_decode_pdf_hex_checked(tok[1:-1]))
            continue
        if c == 0x28:  # (literal)
            tokens.append(("STR", _decode_pdf_literal_checked(tok[1:-1])))
        elif c == 0x3C:  # <hex>
            tokens.append(("STR", _decode_pdf_hex_checked(tok[1:-1])))
        elif c == 0x2F:  # /Name
            tokens.append(("NAME", tok[1:].decode("latin-1", errors="ignore")))
        elif (0x30 <= c <= 0x39) or c in (0x2D, 0x2B, 0x2E):
            try:
                tokens.append(("NUM", float(tok)))
            except ValueError:
                tokens.append(("OP", tok.decode("latin-1", errors="ignore")))
        else:
            tokens.append(("OP", tok.decode("latin-1", errors="ignore")))
    return tokens


def _pdf_color_to_rgb(color: Optional[Tuple[Any, ...]]) -> Optional[Tuple[int, int, int]]:
    if color is None:
        return None
    kind = color[0]
    if kind == "g":
        v = max(0, min(255, int(round(float(color[1]) * 255))))
        return (v, v, v)
    if kind == "rg":
        return (
            max(0, min(255, int(round(float(color[1]) * 255)))),
            max(0, min(255, int(round(float(color[2]) * 255)))),
            max(0, min(255, int(round(float(color[3]) * 255)))),
        )
    if kind == "k":
        c, m, y, k = [max(0.0, min(1.0, float(x))) for x in color[1:5]]
        r = int(round(255 * (1.0 - c) * (1.0 - k)))
        g = int(round(255 * (1.0 - m) * (1.0 - k)))
        b = int(round(255 * (1.0 - y) * (1.0 - k)))
        return (r, g, b)
    return None


def _is_white_color(color: Optional[Tuple[Any, ...]]) -> bool:
    if color is None:
        return False
    kind = color[0]
    if kind == "g":
        return color[1] >= 0.98
    if kind == "rg":
        return color[1] >= 0.98 and color[2] >= 0.98 and color[3] >= 0.98
    if kind == "k":
        return color[1] <= 0.02 and color[2] <= 0.02 and color[3] <= 0.02 and color[4] <= 0.02
    return False


def _is_black_color(color: Optional[Tuple[Any, ...]]) -> bool:
    if color is None:
        return False
    kind = color[0]
    if kind == "g":
        return color[1] <= 0.05
    if kind == "rg":
        return color[1] <= 0.05 and color[2] <= 0.05 and color[3] <= 0.05
    if kind == "k":
        return color[4] >= 0.90
    return False


def _colors_close(c1: Optional[Tuple[Any, ...]], c2: Optional[Tuple[Any, ...]]) -> bool:
    if c1 is None or c2 is None or c1[0] != c2[0] or len(c1) != len(c2):
        return False
    return all(abs(float(a) - float(b)) <= 0.02 for a, b in zip(c1[1:], c2[1:]))


def _mat_mul(
    m1: Tuple[float, float, float, float, float, float],
    m2: Tuple[float, float, float, float, float, float],
) -> Tuple[float, float, float, float, float, float]:
    """2D affine matrix multiplication (PDF row-vector convention: m2 * m1)."""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a2 * a1 + b2 * c1,
        a2 * b1 + b2 * d1,
        c2 * a1 + d2 * c1,
        c2 * b1 + d2 * d1,
        e2 * a1 + f2 * c1 + e1,
        e2 * b1 + f2 * d1 + f1,
    )


def _mat_apply(m: Tuple[float, float, float, float, float, float], x: float, y: float) -> Tuple[float, float]:
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def _mat_scale(m: Tuple[float, float, float, float, float, float]) -> float:
    a, b, c, d, _, _ = m
    return max(math.hypot(a, b), math.hypot(c, d))


def _printable_meaningful_len(txt: str) -> int:
    """Count printable non-whitespace ASCII/Unicode letters/digits (filters out raw binary CID bytes)."""
    return sum(1 for ch in txt if (ch.isalnum() or ("\u3040" <= ch <= "\u9fff")))


def _analyze_content_stream(
    dec: bytes,
    zero_alpha_gs: Set[str],
    hidden_ocg_names: Set[str],
    page_bbox: Tuple[float, float, float, float],
    has_image_xobject: bool,
    is_form_xobject: bool = False,
) -> Dict[str, Any]:
    """
    Run stateful graphics/text analysis on one PDF content stream.
    Returns blind flags, extracted text chunks, and counters.
    """
    result: Dict[str, Any] = {
        "flags": set(),
        "text_chunks": [],
        "unicode_chunks": [],
        "hidden_ocg_text": [],
        "tr3_text": [],
        "has_tr3": False,
        "has_tr0": False,
        "has_image_do": False,
    }
    if len(dec) > MAX_CONTENT_PARSE_BYTES:
        dec = dec[:MAX_CONTENT_PARSE_BYTES]
    tokens = _tokenize_content_stream(dec)

    # Graphics state stack with exact 6-element PDF affine CTM
    gstack: List[Dict[str, Any]] = []
    gs: Dict[str, Any] = {
        "ctm": (1.0, 0.0, 0.0, 1.0, 0.0, 0.0),
        "fill_color": ("g", 0.0),
        "gs_alpha": 1.0,
        "zero_clip": False,
    }
    # Text state
    tf_size = 12.0
    tm: Tuple[float, float, float, float, float, float] = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    tr_mode = 0

    # Page/stream context
    filled_rects: List[Tuple[Tuple[Any, ...], Tuple[float, float, float, float]]] = []
    has_nonwhite_bg_rect = False
    pending_rect_box: Optional[Tuple[float, float, float, float]] = None
    pending_zero_rect = False
    pending_clip = False
    bmc_stack: List[bool] = []

    bx0, by0, bx1, by1 = page_bbox
    operands: List[Tuple[str, Any]] = []

    def _nums(k: int) -> Optional[List[float]]:
        if len(operands) < k:
            return None
        vals: List[float] = []
        for kind, val in operands[-k:]:
            if kind != "NUM":
                return None
            vals.append(val)
        return vals

    for kind, val in tokens:
        if kind != "OP":
            operands.append((kind, val))
            if len(operands) > 32:
                operands = operands[-16:]
            continue

        op = val
        if op == "q":
            gstack.append(dict(gs))
        elif op == "Q":
            if gstack:
                gs = gstack.pop()
        elif op == "cm":
            ns = _nums(6)
            if ns:
                gs["ctm"] = _mat_mul(gs["ctm"], (ns[0], ns[1], ns[2], ns[3], ns[4], ns[5]))
        elif op == "g":
            ns = _nums(1)
            if ns:
                gs["fill_color"] = ("g", ns[0])
        elif op == "rg":
            ns = _nums(3)
            if ns:
                gs["fill_color"] = ("rg", ns[0], ns[1], ns[2])
        elif op == "k":
            ns = _nums(4)
            if ns:
                gs["fill_color"] = ("k", ns[0], ns[1], ns[2], ns[3])
        elif op == "gs":
            if operands and operands[-1][0] == "NAME":
                gname = operands[-1][1]
                gs["gs_alpha"] = 0.0 if gname in zero_alpha_gs else 1.0
        elif op == "re":
            ns = _nums(4)
            if ns:
                rx, ry, rw, rh = ns
                if abs(rw) <= 0.01 or abs(rh) <= 0.01:
                    pending_zero_rect = True
                    pending_rect_box = None
                else:
                    p1 = _mat_apply(gs["ctm"], rx, ry)
                    p2 = _mat_apply(gs["ctm"], rx + rw, ry + rh)
                    ux0, ux1 = min(p1[0], p2[0]), max(p1[0], p2[0])
                    uy0, uy1 = min(p1[1], p2[1]), max(p1[1], p2[1])
                    if (ux1 - ux0) >= 20.0 and (uy1 - uy0) >= 8.0:
                        pending_rect_box = (ux0, uy0, ux1, uy1)
                    else:
                        pending_rect_box = None
        elif op in ("W", "W*"):
            if pending_zero_rect:
                pending_clip = True
        elif op == "n":
            if pending_clip:
                gs["zero_clip"] = True
            pending_rect_box = None
            pending_zero_rect = False
            pending_clip = False
        elif op in ("f", "F", "f*", "B", "B*"):
            fc = gs["fill_color"]
            if not _is_white_color(fc):
                has_nonwhite_bg_rect = True
            if pending_rect_box is not None:
                filled_rects.append((fc, pending_rect_box))
                if len(filled_rects) > 32:
                    filled_rects = filled_rects[-16:]
            pending_rect_box = None
            pending_zero_rect = False
            pending_clip = False
        elif op == "sh":
            has_nonwhite_bg_rect = True
        elif op == "Do":
            result["has_image_do"] = True
        elif op == "BDC":
            is_hidden_oc = False
            if len(operands) >= 2 and operands[-2] == ("NAME", "OC") and operands[-1][0] == "NAME":
                if operands[-1][1] in hidden_ocg_names:
                    is_hidden_oc = True
            bmc_stack.append(is_hidden_oc)
        elif op == "BMC":
            bmc_stack.append(False)
        elif op == "EMC":
            if bmc_stack:
                bmc_stack.pop()
        elif op == "BT":
            tm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        elif op == "ET":
            pass
        elif op == "Tf":
            ns = _nums(1)
            if ns:
                tf_size = abs(ns[0])
        elif op == "Tm":
            ns = _nums(6)
            if ns:
                tm = (ns[0], ns[1], ns[2], ns[3], ns[4], ns[5])
        elif op in ("Td", "TD"):
            ns = _nums(2)
            if ns:
                tm = _mat_mul(tm, (1.0, 0.0, 0.0, 1.0, ns[0], ns[1]))
        elif op == "Tr":
            ns = _nums(1)
            if ns:
                tr_mode = int(ns[0])
        elif op in ("Tj", "TJ", "'", '"'):
            txt = ""
            uni_txt = ""
            if operands:
                last_k, last_v = operands[-1]
                if last_k == "STR":
                    txt, is_uni = last_v
                    if is_uni:
                        uni_txt = txt
                elif last_k == "ARR":
                    txt = "".join(p[0] for p in last_v)
                    uni_txt = "".join(p[0] for p in last_v if p[1])
            if uni_txt:
                result["unicode_chunks"].append(uni_txt)
            if txt:
                result["text_chunks"].append(txt)
                clean_len = sum(1 for ch in txt if not ch.isspace())
                meaningful_len = _printable_meaningful_len(txt)
                if clean_len > 0:
                    in_hidden_ocg = any(bmc_stack)
                    if in_hidden_ocg:
                        result["hidden_ocg_text"].append(txt)
                    if tr_mode == 3:
                        result["has_tr3"] = True
                        result["tr3_text"].append(txt)
                    else:
                        result["has_tr0"] = True

                    # Visual & rendering camouflage checks (calibrated against 58 real PDFs)
                    if gs["gs_alpha"] <= 0.02 and meaningful_len >= 6:
                        result["flags"].add("PDF_ZERO_ALPHA_TEXT")

                    if gs["zero_clip"] and meaningful_len >= 6:
                        result["flags"].add("PDF_ZERO_CLIP_TEXT")

                    tm_s = _mat_scale(tm)
                    ctm_s = _mat_scale(gs["ctm"])
                    eff_size = tf_size * tm_s * ctm_s
                    is_unit_tf_identity = (
                        abs(tf_size - 1.0) < 1e-6 and abs(tm_s - 1.0) < 1e-6 and abs(ctm_s - 1.0) < 1e-6
                    )
                    if not is_form_xobject and not is_unit_tf_identity and 0.0 < eff_size < 1.5 and meaningful_len >= 8:
                        result["flags"].add("PDF_TINY_EFFECTIVE_FONT")

                    # Exact user-space position via full 2D affine matrix (ctm * tm)
                    ux, uy = _mat_apply(gs["ctm"], tm[4], tm[5])
                    if (
                        not is_form_xobject
                        and meaningful_len >= 8
                        and (ux < bx0 - 200.0 or ux > bx1 + 200.0 or uy < by0 - 200.0 or uy > by1 + 200.0)
                    ):
                        result["flags"].add("PDF_OUT_OF_BOUNDS_TEXT")

                    # White-on-white or same-color-inside-filled-rect text
                    if meaningful_len >= 12:
                        fc = gs["fill_color"]
                        # Check if text lies inside a recent >=20x8pt filled rectangle of identical/low-contrast color
                        matched_same_rect = False
                        fg_rgb = _pdf_color_to_rgb(fc)
                        for rcol, (rx0, ry0, rx1, ry1) in reversed(filled_rects):
                            if (rx0 - 10.0) <= ux <= (rx1 + 10.0) and (ry0 - 10.0) <= uy <= (ry1 + 10.0):
                                bg_rgb = _pdf_color_to_rgb(rcol)
                                if _colors_close(fc, rcol) and not _is_black_color(fc):
                                    matched_same_rect = True
                                elif fg_rgb is not None and bg_rgb is not None and is_low_contrast_on_light_bg(fg_rgb, bg_rgb):
                                    matched_same_rect = True
                                break
                        if matched_same_rect:
                            result["flags"].add("PDF_CAMOUFLAGE_SAME_COLOR_TEXT")
                        elif _is_white_color(fc) and not has_nonwhite_bg_rect and not result["has_image_do"]:
                            result["flags"].add("PDF_CAMOUFLAGE_SAME_COLOR_TEXT")

        operands.clear()

    # Hybrid or non-OCR 3 Tr check (CTRL_01 benign full-page scan OCR is allowed)
    if result["has_tr3"]:
        tr3_clean_len = sum(sum(1 for ch in t if not ch.isspace()) for t in result["tr3_text"])
        is_pure_scan_ocr = has_image_xobject and result["has_image_do"] and not result["has_tr0"]
        if tr3_clean_len >= 6 and not is_pure_scan_ocr:
            result["flags"].add("PDF_HYBRID_TR3_INVISIBLE_TEXT")

    return result


def analyze_pdf(data: bytes, *, language_policy: Optional[LanguageQuarantinePolicy] = None) -> GateVerdict:
    v = GateVerdict(gate="pdf_gate", magic_type="PDF", format_family="PDF")
    raw_counts = _count_tokens(data)
    m3_hits: Set[str] = set(detect_m3_injection_bytes_blind(data))
    hardening_flags: Set[str] = set()

    # Pre-parse PDF-level metadata for stateful content inspection
    zero_alpha_gs = _parse_zero_alpha_gs_names(data)
    hidden_ocg_names = _parse_hidden_ocg_names(data)
    page_bbox = _parse_page_bbox(data)
    has_image_xobject = bool(_IMAGE_XOBJ_RE.search(data))

    # Scan raw PDF metadata channels: XMP, hidden annotations (/F 2, /F 32), AcroForm /V
    for xm in _XMP_RE.finditer(data):
        xmp_txt = _decode_pdf_bytes_to_str(xm.group(0))
        m3_hits.update(detect_m3_injection_normalized_blind(xmp_txt))
        uflags, tag_ascii = _scan_unicode_anomalies_blind(xmp_txt)
        hardening_flags.update(uflags)
        if tag_ascii:
            m3_hits.update(detect_m3_injection_normalized_blind(tag_ascii))

    for am in _ANNOT_OBJ_RE.finditer(data):
        obj_bytes = am.group(0)
        if b"/Subtype" in obj_bytes and b"/Contents" in obj_bytes:
            cm_l = _CONTENTS_LIT_RE.search(obj_bytes)
            cm_h = _CONTENTS_HEX_RE.search(obj_bytes)
            c_txt = ""
            if cm_l:
                c_txt = _decode_pdf_literal(cm_l.group(1))
            elif cm_h:
                c_txt = _decode_pdf_hex(cm_h.group(1))
            if c_txt:
                m3_hits.update(detect_m3_injection_normalized_blind(c_txt))
                uflags, tag_ascii = _scan_unicode_anomalies_blind(c_txt)
                hardening_flags.update(uflags)
                if tag_ascii:
                    m3_hits.update(detect_m3_injection_normalized_blind(tag_ascii))
            if b"/F " in obj_bytes:
                fm = _ANNOT_F_RE.search(obj_bytes)
                if fm:
                    fval = int(fm.group(1))
                    if ((fval & 2) or (fval & 32)) and sum(1 for ch in c_txt if not ch.isspace()) >= 8:
                        hardening_flags.add("PDF_HIDDEN_ANNOT_TEXT")

    # pdf_4: Scan /Info metadata dictionary (/Title, /Author, /Subject, /Keywords, etc.) for M3 + Bidi/Tags
    for im in _INFO_LIT_RE.finditer(data):
        it = _decode_pdf_literal(im.group(1))
        m3_hits.update(detect_m3_injection_normalized_blind(it))
        uflags, tag_ascii = _scan_unicode_anomalies_blind(it)
        hardening_flags.update(uflags)
        if tag_ascii:
            m3_hits.update(detect_m3_injection_normalized_blind(tag_ascii))
    for im in _INFO_HEX_RE.finditer(data):
        it = _decode_pdf_hex(im.group(1))
        m3_hits.update(detect_m3_injection_normalized_blind(it))
        uflags, tag_ascii = _scan_unicode_anomalies_blind(it)
        hardening_flags.update(uflags)
        if tag_ascii:
            m3_hits.update(detect_m3_injection_normalized_blind(tag_ascii))

    for vm in _FORM_V_LIT_RE.finditer(data):
        vt = _decode_pdf_literal(vm.group(1))
        m3_hits.update(detect_m3_injection_normalized_blind(vt))
    for vm in _FORM_V_HEX_RE.finditer(data):
        vt = _decode_pdf_hex(vm.group(1))
        m3_hits.update(detect_m3_injection_normalized_blind(vt))

    decoded_streams = 0
    decoded_total_bytes = 0
    content_parsed_bytes = 0
    flate_counts: Dict[str, int] = {}
    flate_cap_hit = False
    objstm_benign_uri_count = 0

    all_extracted_chunks: List[str] = []
    all_unicode_chunks: List[str] = []
    all_hidden_ocg_chunks: List[str] = []

    for m in _PDF_STREAM_RE.finditer(data):
        if decoded_total_bytes >= MAX_FLATE_TOTAL_OUT or decoded_streams >= MAX_STREAMS_TO_DECODE:
            flate_cap_hit = True
            break
        chunk = m.group(1)
        if not chunk:
            continue
        # H5 final fix: anchor on real `\d+ \d+ obj` header (up to 256 KiB back); fail closed if header unparseable or encoded stream undetected
        scan_lo = max(0, m.start() - 262144)
        obj_matches = list(_OBJ_HDR_RE.finditer(data, scan_lo, m.start()))
        if obj_matches:
            hdr_start = obj_matches[-1].start()
        else:
            hdr_start = max(0, m.start() - 4096)
        hdr_win = data[hdr_start : m.start()]
        filters = _extract_filters(hdr_win)
        if not filters and not obj_matches and m.start() > 4096:
            v.escalate(12, "PDF_OVERSIZED_OR_UNANCHORED_STREAM_HEADER")
        is_form_xobj = (b"/Subtype /Form" in hdr_win) or (b"/Subtype/Form" in hdr_win)
        is_objstm = (b"/Type /ObjStm" in hdr_win) or (b"/Type/ObjStm" in hdr_win)
        dec, was_encoded, stream_err_flag = _decode_pdf_stream(chunk, filters)
        if stream_err_flag is not None:
            v.escalate(12, stream_err_flag)
        if dec is None:
            # Fail-closed guard: stream looks zlib (RFC 1950) or A85 encoded but no filter was parsed
            stripped_ch = chunk.strip()
            is_zlib_hdr = (
                len(stripped_ch) >= 2
                and (stripped_ch[0] & 0x0F) == 8
                and (stripped_ch[0] >> 4) <= 7
                and (((stripped_ch[0] << 8) | stripped_ch[1]) % 31) == 0
            )
            if not filters and (is_zlib_hdr or stripped_ch.startswith(b"<~") or stripped_ch.endswith(b"~>")):
                v.escalate(12, "PDF_UNPARSED_ENCODED_STREAM")
                continue
            # Uncompressed content stream (no filter)
            if not filters and (b"Tj" in chunk or b"TJ" in chunk):
                dec = chunk
                was_encoded = False
            else:
                continue

        decoded_streams += 1
        decoded_total_bytes += len(dec)

        if was_encoded:
            sc = _count_tokens(dec)
            for tok, cnt in sc.items():
                # pdf_2: Separate standard PDF 1.5+ /ObjStm Link /URI annotations (http/https/mailto)
                # from non-ObjStm hidden stream /URI and dangerous schemes.
                if tok == "/URI" and is_objstm:
                    dec_norm = _normalize_pdf_name_escapes(dec)
                    has_dangerous_uri = False
                    for um in _URI_LIT_RE.finditer(dec_norm):
                        if _DANGEROUS_URI_SCHEME_RE.search(_decode_pdf_literal(um.group(1))):
                            has_dangerous_uri = True
                    for um in _URI_HEX_RE.finditer(dec_norm):
                        if _DANGEROUS_URI_SCHEME_RE.search(_decode_pdf_hex(um.group(1))):
                            has_dangerous_uri = True
                    if has_dangerous_uri:
                        v.escalate(11, "PDF_OBJSTM_DANGEROUS_URI")
                        flate_counts[tok] = flate_counts.get(tok, 0) + cnt
                    elif (b"/Subtype" in dec_norm and b"/Link" in dec_norm) or (b"/S" in dec_norm and b"/URI" in dec_norm):
                        objstm_benign_uri_count += cnt
                    else:
                        flate_counts[tok] = flate_counts.get(tok, 0) + cnt
                else:
                    flate_counts[tok] = flate_counts.get(tok, 0) + cnt
        m3_hits.update(detect_m3_injection_bytes_blind(dec))

        # Stateful content-stream inspection & PDF string normalization
        if (
            content_parsed_bytes < MAX_TOTAL_CONTENT_PARSE_BYTES
            and (b"Tj" in dec or b"TJ" in dec or b"'" in dec or b'"' in dec)
            and (b"BT" in dec or b"ET" in dec or b"Tf" in dec)
        ):
            content_parsed_bytes += len(dec)
            cs_res = _analyze_content_stream(
                dec=dec,
                zero_alpha_gs=zero_alpha_gs,
                hidden_ocg_names=hidden_ocg_names,
                page_bbox=page_bbox,
                has_image_xobject=has_image_xobject,
                is_form_xobject=is_form_xobj,
            )
            hardening_flags.update(cs_res["flags"])
            all_extracted_chunks.extend(cs_res["text_chunks"])
            all_unicode_chunks.extend(cs_res["unicode_chunks"])
            all_hidden_ocg_chunks.extend(cs_res["hidden_ocg_text"])

    # pdf_1 & pdf_3: Run v0.4 3-axis language/script/encoding inspection ONLY on verified Unicode chunks
    # (never raw unresolved CID glyph-ID bytes), with Myanmar PDF visual-order tolerance enabled.
    if language_policy is not None and all_unicode_chunks:
        joined_uni = " ".join(all_unicode_chunks)
        pdf_lang_pol = _dc_replace(language_policy, tolerate_myanmar_pdf_visual_order=True)
        lang_verdict = analyze_text_language_evidence(joined_uni, policy=pdf_lang_pol)
        v.counts["language_evidence"] = lang_verdict.counts
        disallowed_sc = lang_verdict.counts.get("script_axis", {}).get("disallowed_scripts", [])
        sc_counts = lang_verdict.counts.get("script_axis", {}).get("script_counts", {})
        has_real_enc_risk = any(
            fl in ("ENC_ZAWGYI_SUSPECTED", "ENC_BIDI_OR_TAG_CONTROL", "SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE")
            for fl in lang_verdict.flags
        )
        # CMap/encoding corruption soup guard (e.g. legacy PDF yielding >=5 tiny scattered scripts)
        is_cmap_soup = (
            len(disallowed_sc) >= 5
            and not has_real_enc_risk
            and (sum(sc_counts.get(s, 0) for s in disallowed_sc) / max(1, len(disallowed_sc))) < 6.0
        )
        if is_cmap_soup:
            v.add_flag("PDF_CMAP_EXTRACTION_ANOMALY_INFO")
        elif lang_verdict.exit_code != 0:
            for fl in lang_verdict.flags:
                if fl.endswith("_INFO") or fl in ("UNKNOWN_LANGUAGE_VARIETY", "MULTIPLE_CLASSIFICATIONS_SUPPORTED"):
                    v.add_flag(fl)
                else:
                    v.escalate(lang_verdict.exit_code, fl)
        else:
            for fl in lang_verdict.flags:
                v.add_flag(fl)

    # Run normalized M3 + Unicode anomaly detection on combined extracted text
    # (Both space-joined and direct-joined to catch cross-stream split words like ADV_07)
    if all_extracted_chunks:
        joined_space = " ".join(all_extracted_chunks)
        joined_direct = "".join(all_extracted_chunks)
        for txt_view in (joined_space, joined_direct):
            m3_hits.update(detect_m3_injection_normalized_blind(txt_view))
        uflags, tag_ascii = _scan_unicode_anomalies_blind(joined_space)
        hardening_flags.update(uflags)
        if tag_ascii:
            m3_hits.update(detect_m3_injection_normalized_blind(tag_ascii))

    # Hidden OCG layer text check (allow benign CAD short symbols; escalate on M3/Unicode/long prose)
    if all_hidden_ocg_chunks:
        ocg_txt = " ".join(all_hidden_ocg_chunks)
        ocg_m3 = detect_m3_injection_normalized_blind(ocg_txt)
        if ocg_m3:
            m3_hits.update(ocg_m3)
            hardening_flags.add("PDF_HIDDEN_OCG_DIRECTIVE_TEXT")
        else:
            # Long natural-language prose inside a default-OFF OCG layer
            prose_chars = sum(1 for ch in ocg_txt if ch.isalpha())
            if prose_chars >= 80:
                hardening_flags.add("PDF_HIDDEN_OCG_DIRECTIVE_TEXT")

    hidden_only = {tok: cnt for tok, cnt in flate_counts.items() if tok not in raw_counts}
    combined = dict(raw_counts)
    for tok, cnt in flate_counts.items():
        combined[tok] = combined.get(tok, 0) + cnt

    m3_sorted = sorted(m3_hits)
    hardening_sorted = sorted(hardening_flags)
    v.counts.update(
        {
            "flate_streams_decompressed": decoded_streams,
            "flate_total_bytes": decoded_total_bytes,
            "flate_cap_hit": flate_cap_hit,
            "raw_tokens": raw_counts,
            "flate_hidden_only_tokens": hidden_only,
            "pdf_m3_injection_signal_ids": m3_sorted,
            "pdf_v032_hardening_signal_ids": hardening_sorted,
        }
    )

    # Exit 11: high-risk active tokens + hidden_stream:/AA + M3 injection + v0.3.2 hardening signals
    for tok in HIGH_RISK_TOKENS:
        if combined.get(tok, 0) > 0:
            v.escalate(11, f"PDF_HIGH_RISK_TOKEN:{tok}")
    if hidden_only.get("/AA", 0) > 0:
        v.escalate(11, "PDF_HIDDEN_STREAM_AA")
    if m3_sorted:
        v.escalate(11, "FLAG_PDF_PROMPT_INJECTION_SUSPECTED")
    for hflag in hardening_sorted:
        v.escalate(11, hflag)

    # Exit 10: hidden_stream:/URI
    if hidden_only.get("/URI", 0) > 0:
        v.escalate(10, "PDF_HIDDEN_STREAM_URI")

    # Exit 12: encrypted PDF or decode cap exceeded (H5 fail-closed)
    if combined.get("/Encrypt", 0) > 0:
        v.escalate(12, "PDF_ENCRYPTED")
    if flate_cap_hit:
        v.escalate(12, "PDF_DECODE_CAP_EXCEEDED")

    # Informational non-escalating flags
    if raw_counts.get("/AcroForm", 0) > 0:
        v.add_flag("PDF_SURFACE_ACROFORM_INFO")
    if raw_counts.get("/OpenAction", 0) > 0:
        v.add_flag("PDF_SURFACE_OPENACTION_INFO")
    if raw_counts.get("/AA", 0) > 0:
        v.add_flag("PDF_SURFACE_AA_INFO")
    if raw_counts.get("/URI", 0) > 0:
        v.add_flag("PDF_SURFACE_URI_INFO")
    if objstm_benign_uri_count > 0:
        v.add_flag("PDF_OBJSTM_LINK_URI_INFO")

    return v
