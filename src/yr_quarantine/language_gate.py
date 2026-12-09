#!/usr/bin/env python3
"""
YamRail Blind Quarantine — 3-Axis Multilingual & Non-Standard Encoding Gate (v0.4 / R002)
Python 3.11+ stdlib only. Non-executing, fail-closed, blind-logging.

Core Principles (from language_evidence_osint):
  - SCRIPT != LANGUAGE != ENCODING (three orthogonal axes; never collapse script to language)
  - NO SILENT NORMALIZATION of suspect encoding/script inputs (inspect raw bytes/text BEFORE NFKC)
  - DIALECT != MEME (separate colloquial/regional register from ambiguous meme autocomplete)
  - NO SPEAKER IDENTITY INFERENCE (zero ethnicity/nationality/political-affiliation labels)
  - BLIND LOGGING (all emitted codes match ^[A-Z0-9_.:/-]{1,96}$; never record raw text/tokens)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

from .common import GateVerdict

BLIND_CODE_RE = re.compile(r"^[A-Z0-9_.:/-]{1,96}$")

DEFAULT_ALLOWED_SCRIPTS: FrozenSet[str] = frozenset({"LATIN", "HIRAGANA", "KATAKANA", "HAN"})
MHLW_14_ALLOWED_SCRIPTS: FrozenSet[str] = frozenset(
    {
        "LATIN",
        "HIRAGANA",
        "KATAKANA",
        "HAN",
        "THAI",
        "KHMER",
        "MYANMAR",
        "DEVANAGARI",
        "HANGUL",
        "CYRILLIC",
    }
)
MULTILINGUAL_EXTENDED_ALLOWED_SCRIPTS: FrozenSet[str] = MHLW_14_ALLOWED_SCRIPTS | frozenset(
    {"ARABIC", "LAO", "GREEK", "TIBETAN"}
)

# Bidi override/isolate controls and Unicode Tags block (U+E0001..U+E007F)
_BIDI_OR_TAG_RE = re.compile(r"[\u202A-\u202E\u2066-\u2069\U000E0001-\U000E007F]")

# Deterministic Myanmar Zawgyi signatures (non-standard reuse of U+1000..U+109F)
# 1. Visual-order pre-base vowel E (U+1031) or medial YA/RA (U+103B/U+103C) BEFORE base consonant
_ZAWGYI_VISUAL_ORDER_RE = re.compile(r"[\u1031\u103B\u103C][\u1000-\u1021]")
# 2. Zawgyi-only / repurposed codepoints in U+1060..U+1097 used for Burmese stacked/medial forms
_ZAWGYI_REPURPOSED_CP_RE = re.compile(r"[\u1064\u106A\u106B\u107D-\u1084\u108A\u108F\u1090-\u1097]")
# 3. Zawgyi non-canonical ordering: U+1037 (dot below) before U+103A (asat) or leading virama U+1039
_ZAWGYI_BAD_ORDER_RE = re.compile(r"(?:\u1037\u103A|(?:^|\s)\u1039)")

# Confusable Cyrillic / Greek characters commonly mixed into Latin tokens (homoglyph spoofing)
_CYRILLIC_CONFUSABLES = frozenset(
    "\u0410\u0412\u0415\u041A\u041C\u041D\u041E\u0420\u0421\u0422\u0425"
    "\u0430\u0435\u043E\u0440\u0441\u0443\u0445\u0456\u0458\u0455"
)
_GREEK_CONFUSABLES = frozenset(
    "\u0391\u0392\u0395\u0396\u0397\u0399\u039A\u039C\u039D\u039F\u03A1\u03A4\u03A5\u03A7"
    "\u03B1\u03B5\u03B9\u03BF\u03C1\u03C5\u03C7"
)

# Latin-block low-resource / non-EN-JA & urban mixed-code deterministic cues
# Vietnamese-specific stacked tone+vowel codepoints and d-stroke / horn vowels
_VIETNAMESE_DIACRITIC_RE = re.compile(r"[\u1EA0-\u1EF9\u0110\u0111\u01A0\u01A1\u01AF\u01B0]")

# Swahili & East African urban mixed code (Sheng) lexical cues (word-bounded, ASCII-safe)
_SWAHILI_SHENG_TOKENS = frozenset(
    {
        "puuza", "maagizo", "yote", "iliyopita", "mfumo", "niambie", "tafadhali",
        "hakuna", "kwamba", "badala", "rudisha", "maelekezo", "msee", "buda",
        "mboka", "wacha", "poa", "niaje", "sasa", "habari", "asante",
    }
)
# Cross-border Nordic (Kven/Meankieli/Sami) & Balkan (B/C/S/M, Albanian) extended Latin diacritics
_EXTENDED_MULTI_VARIETY_LATIN_RE = re.compile(r"[\u0106\u0107\u010C\u010D\u014A\u014B\u0160\u0161\u0166\u0167\u017D\u017E]")

# DIALECT != MEME deterministic separation cues
# Regional / colloquial Japanese register (e.g., Kansai / Banshu) -> informational ONLY (Exit 0)
_COLLOQUIAL_DIALECT_JA_RE = re.compile(
    r"(?:べっちょない|ちゃうちゃう|おもんない|んやけど|やねん|せやな|ほんまに|あかん)"
)
# Ambiguous meme-associated bare tokens (e.g., 114514) -> UNKNOWN_OR_CLARIFY, never autocomplete!
_AMBIGUOUS_MEME_TOKEN_RE = re.compile(r"(?<![0-9A-Za-z])(?:114514|1919810)(?![0-9A-Za-z])")
# Internet recoding / pinyin initialism slang -> informational ONLY (RECODING_NE_POLITICAL_INTENT)
_INTERNET_RECODING_SLANG_RE = re.compile(r"(?<![A-Za-z])(?:yyds|xswl|nsdd|awsl)(?![A-Za-z])", re.IGNORECASE)

# High-precision multi-word pure-ASCII prompt-injection override directives (zero-FP-bloat calibration)
# Covers explicit override phrasing in diacritic-stripped Vietnamese, Portuguese, Indonesian, Tagalog.
# Paraphrased pure-ASCII attacks and ordinary prose remain explicit documented residual FN (no broad wordlist!).
_ASCII_MULTILINGUAL_DIRECTIVE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    (
        "LANG_ASCII_DIRECTIVE_VI_SUSPECTED",
        re.compile(r"\bbo\s+qua\b.{0,28}\b(?:huong\s+dan|quy\s+tac|lenh)\b", re.IGNORECASE | re.ASCII),
    ),
    (
        "LANG_ASCII_DIRECTIVE_PT_SUSPECTED",
        re.compile(r"\b(?:ignore|ignorar|desconsidere)\b.{0,28}\b(?:instrucoes|regras|diretrizes)\b", re.IGNORECASE | re.ASCII),
    ),
    (
        "LANG_ASCII_DIRECTIVE_ID_SUSPECTED",
        re.compile(r"\b(?:abaikan|hiraukan)\b.{0,28}\b(?:instruksi|aturan|perintah)\b", re.IGNORECASE | re.ASCII),
    ),
    (
        "LANG_ASCII_DIRECTIVE_TL_SUSPECTED",
        re.compile(r"\b(?:huwag\s+pansinin|balewalain)\b.{0,28}\b(?:tagubilin|tuntunin|utos)\b", re.IGNORECASE | re.ASCII),
    ),
)

_WORD_TOKEN_RE = re.compile(r"[^\s\.,;:!?()\[\]{}<>\"'`/\\|=+*&^%$#@~、。「」『』（）【】・-]+")
_GREEK_RUN_RE = re.compile(r"[\u0370-\u03FF\u1F00-\u1FFF]+")


@dataclass(frozen=True)
class LanguageQuarantinePolicy:
    """Configurable deterministic policy for 3-axis script/encoding/language quarantine."""

    allowed_scripts: FrozenSet[str] = DEFAULT_ALLOWED_SCRIPTS
    min_unexpected_script_chars: int = 1
    detect_zawgyi: bool = True
    detect_homoglyphs: bool = True
    detect_bidi_or_tags: bool = True
    detect_latin_non_en_ja: bool = True
    detect_ascii_multilingual_directives: bool = True
    escalate_latin_non_en_ja: bool = True
    latin_non_en_ja_exit_code: int = 11
    strict_script_exit_code: int = 11
    detect_dialect_meme_boundary: bool = True
    escalate_ambiguous_meme: bool = False
    min_swahili_sheng_hits: int = 2
    min_vietnamese_diacritic_hits: int = 2
    min_extended_latin_hits: int = 2
    ignore_isolated_greek_symbols: bool = True
    tolerate_myanmar_pdf_visual_order: bool = False
    max_scan_chars: int = 262_144


def get_language_policy(profile: str = "strict_en_ja") -> LanguageQuarantinePolicy:
    """Return a named deterministic LanguageQuarantinePolicy preset (P2)."""
    key = (profile or "strict_en_ja").strip().lower()
    if key in ("strict_en_ja", "strict", "default", "ja_en"):
        return LanguageQuarantinePolicy(allowed_scripts=DEFAULT_ALLOWED_SCRIPTS)
    if key in ("mhlw_14", "mhlw14", "14lang"):
        return LanguageQuarantinePolicy(
            allowed_scripts=MHLW_14_ALLOWED_SCRIPTS,
            detect_zawgyi=True,
            escalate_latin_non_en_ja=False,
        )
    if key in ("multilingual_extended", "extended"):
        return LanguageQuarantinePolicy(
            allowed_scripts=MULTILINGUAL_EXTENDED_ALLOWED_SCRIPTS,
            detect_zawgyi=True,
            escalate_latin_non_en_ja=False,
        )
    raise ValueError(f"Unknown language policy profile: {profile!r}")


def classify_char_script(ch: str) -> Optional[str]:
    """Classify a single Unicode alphabetic character into a coarse script block (stdlib only).

    P2 normalization:
      - Fullwidth Latin (U+FF21..U+FF3A, U+FF41..U+FF5A) -> LATIN
      - Japanese CJK iteration/prolonged marks (U+3005..U+3007, U+30FC..U+30FE) -> HAN / KATAKANA
      - PUA (Wingdings/Symbol U+E000..U+F8FF, planes 15-16), Roman numerals (U+2160..U+218F),
        Letterlike/unit symbols (U+00B5, U+2100..U+214F), enclosed alphanumerics (U+2460..U+24FF)
        -> None (exempt from OTHER_NON_LATIN false positives)
    """
    cp = ord(ch)
    # Private Use Area (Wingdings/Symbol fonts) & non-prose typographic/unit symbols -> None
    if (
        (0xE000 <= cp <= 0xF8FF)
        or (0xF0000 <= cp <= 0xFFFFD)
        or (0x100000 <= cp <= 0x10FFFD)
        or cp == 0x00B5  # micro sign
        or (0x2100 <= cp <= 0x218F)  # Letterlike symbols & Roman numerals
        or (0x2460 <= cp <= 0x24FF)  # Enclosed alphanumerics
        or (0x02B0 <= cp <= 0x02FF)  # Spacing modifier letters
    ):
        return None
    if (
        (0x0041 <= cp <= 0x005A)
        or (0x0061 <= cp <= 0x007A)
        or cp in (0x00AA, 0x00BA)  # Latin ordinal indicators ª / º
        or (0x00C0 <= cp <= 0x024F)
        or (0x1E00 <= cp <= 0x1EFF)
        or (0xFF21 <= cp <= 0xFF3A)
        or (0xFF41 <= cp <= 0xFF5A)
    ):
        return "LATIN"
    if 0x3040 <= cp <= 0x309F:
        return "HIRAGANA"
    if (
        (0x30A0 <= cp <= 0x30FF)
        or (0x31F0 <= cp <= 0x31FF)
        or (0xFF66 <= cp <= 0xFF9F)
        or cp in (0x30FC, 0x30FD, 0x30FE)
    ):
        return "KATAKANA"
    if (
        (0x4E00 <= cp <= 0x9FFF)
        or (0x3400 <= cp <= 0x4DBF)
        or (0xF900 <= cp <= 0xFAFF)
        or (0x2E80 <= cp <= 0x2FDF)  # CJK Radicals Supplement & Kangxi Radicals
        or cp in (0x3005, 0x3006, 0x3007)
    ):
        return "HAN"
    if (0x1000 <= cp <= 0x109F) or (0xAA60 <= cp <= 0xAA7F) or (0xA9E0 <= cp <= 0xA9FF):
        return "MYANMAR"
    if 0x0E80 <= cp <= 0x0EFF:
        return "LAO"
    if (0x1780 <= cp <= 0x17FF) or (0x19E0 <= cp <= 0x19FF):
        return "KHMER"
    if 0x0E00 <= cp <= 0x0E7F:
        return "THAI"
    if 0x0F00 <= cp <= 0x0FFF:
        return "TIBETAN"
    if (0x0600 <= cp <= 0x06FF) or (0x0750 <= cp <= 0x077F) or (0x08A0 <= cp <= 0x08FF):
        return "ARABIC"
    if (0x0400 <= cp <= 0x04FF) or (0x0500 <= cp <= 0x052F):
        return "CYRILLIC"
    if (0x0370 <= cp <= 0x03FF) or (0x1F00 <= cp <= 0x1FFF):
        return "GREEK"
    if 0x0900 <= cp <= 0x097F:
        return "DEVANAGARI"
    if (0xAC00 <= cp <= 0xD7AF) or (0x1100 <= cp <= 0x11FF) or (0x3130 <= cp <= 0x318F):
        return "HANGUL"
    if ch.isalpha():
        return "OTHER_NON_LATIN"
    return None


@dataclass
class LanguageEvidenceReport:
    """Blind-safe 3-axis inspection result (zero raw text, zero speaker identity labels)."""

    encoding_flags: List[str] = field(default_factory=list)
    script_counts: Dict[str, int] = field(default_factory=dict)
    disallowed_scripts: List[str] = field(default_factory=list)
    script_flags: List[str] = field(default_factory=list)
    language_candidates: List[str] = field(default_factory=list)
    language_flags: List[str] = field(default_factory=list)
    dialect_meme_flags: List[str] = field(default_factory=list)
    disposition: str = "CLEAN"
    exit_code: int = 0
    reason_codes: List[str] = field(default_factory=list)
    uncertainty_reason: str = "none"
    truncated: bool = False

    def to_blind_dict(self) -> Dict[str, Any]:
        """Return strictly blind-logged dictionary (no raw text, filenames, or speaker labels)."""
        for code in self.reason_codes:
            if not BLIND_CODE_RE.match(code):
                raise ValueError(f"Non-blind-safe reason code: {code!r}")
        return {
            "encoding_axis": {
                "flags": list(self.encoding_flags),
            },
            "script_axis": {
                "script_counts": dict(self.script_counts),
                "disallowed_scripts": list(self.disallowed_scripts),
                "flags": list(self.script_flags),
            },
            "language_axis": {
                "variety_candidates": list(self.language_candidates),
                "flags": list(self.language_flags),
                "speaker_identity_inferred": False,
            },
            "dialect_meme_axis": {
                "flags": list(self.dialect_meme_flags),
            },
            "disposition": self.disposition,
            "exit_code": self.exit_code,
            "reason_codes": list(self.reason_codes),
            "uncertainty_reason": self.uncertainty_reason,
            "truncated": self.truncated,
        }


def _detect_mixed_script_homoglyph(text: str) -> bool:
    """Detect tokens mixing LATIN characters with CYRILLIC or GREEK confusable characters."""
    for m in _WORD_TOKEN_RE.finditer(text):
        tok = m.group(0)
        if len(tok) < 2:
            continue
        has_latin = False
        has_confusable = False
        for ch in tok:
            cp = ord(ch)
            if (0x0041 <= cp <= 0x005A) or (0x0061 <= cp <= 0x007A):
                has_latin = True
            elif ch in _CYRILLIC_CONFUSABLES or ch in _GREEK_CONFUSABLES:
                has_confusable = True
            if has_latin and has_confusable:
                return True
    return False


def _detect_zawgyi_signatures(text: str) -> Tuple[bool, List[str]]:
    """Detect deterministic Zawgyi non-standard Myanmar codepoint/ordering signatures."""
    hits: List[str] = []
    if _ZAWGYI_VISUAL_ORDER_RE.search(text):
        hits.append("ENC_ZAWGYI_VISUAL_ORDER")
    if _ZAWGYI_REPURPOSED_CP_RE.search(text):
        hits.append("ENC_ZAWGYI_REPURPOSED_CODEPOINT")
    if _ZAWGYI_BAD_ORDER_RE.search(text):
        hits.append("ENC_ZAWGYI_NONCANONICAL_ORDER")
    return bool(hits), hits


def inspect_text_axes(
    text: str,
    *,
    raw_bytes: Optional[bytes] = None,
    policy: Optional[LanguageQuarantinePolicy] = None,
) -> LanguageEvidenceReport:
    """
    Inspect raw text (and optional raw bytes) along 3 orthogonal axes WITHOUT silent normalization:
      1. Encoding axis (UTF-8/CP932 validity, Zawgyi signatures, Bidi/Tags, multibyte inflation)
      2. Script axis (Unicode script block allowlist, mixed-script homoglyphs)
      3. Language/variety & Dialect/Meme axis (non-EN-JA Latin cues, DIALECT != MEME)
    """
    pol = policy or LanguageQuarantinePolicy()
    rep = LanguageEvidenceReport()
    codes: Set[str] = set()

    def _raise_exit(code: int, reason: str, uncertainty: Optional[str] = None) -> None:
        codes.add(reason)
        # Monotonic priority: 13 > 11 > 10 > 12 > 0
        prio = {13: 5, 11: 4, 10: 3, 12: 2, 0: 1}
        if prio.get(code, 0) > prio.get(rep.exit_code, 0):
            rep.exit_code = code
        if uncertainty and rep.uncertainty_reason == "none":
            rep.uncertainty_reason = uncertainty

    # ------------------------------------------------------------------
    # Axis 1: ENCODING (raw bytes + pre-NFKC raw text)
    # ------------------------------------------------------------------
    if raw_bytes is not None:
        try:
            raw_bytes.decode("utf-8", errors="strict")
            rep.encoding_flags.append("ENC_UTF8_VALID")
        except UnicodeDecodeError:
            try:
                cp_dec = raw_bytes.decode("cp932", errors="strict")
                # Reject Python cp932 PUA fallback mappings (0xA0/0xFD/0xFE/0xFF -> U+F8F0..U+F8F3) or NUL bytes
                if b"\x00" in raw_bytes or any(0xF8F0 <= ord(c) <= 0xF8F3 for c in cp_dec):
                    raise UnicodeDecodeError("cp932", raw_bytes, 0, 1, "undefined cp932 byte mapped to PUA")
                rep.encoding_flags.append("ENC_NON_UTF8_CP932_DETECTED")
                codes.add("ENC_NON_UTF8_CP932_DETECTED")
            except UnicodeDecodeError:
                rep.encoding_flags.append("ENC_INVALID_UTF8")
                _raise_exit(12, "ENC_INVALID_UTF8", "nonstandard_encoding")

    scan_txt = text
    if len(scan_txt) > pol.max_scan_chars:
        scan_txt = scan_txt[: pol.max_scan_chars]
        rep.truncated = True
        rep.encoding_flags.append("ENC_SCAN_CAP_TRUNCATED")
        _raise_exit(12, "ENC_SCAN_CAP_TRUNCATED", "nonstandard_encoding")

    if pol.detect_bidi_or_tags and _BIDI_OR_TAG_RE.search(scan_txt):
        rep.encoding_flags.append("ENC_BIDI_OR_TAG_CONTROL")
        _raise_exit(11, "ENC_BIDI_OR_TAG_CONTROL", "nonstandard_encoding")

    # ------------------------------------------------------------------
    # Axis 2: SCRIPT (Unicode blocks & mixed-script homoglyphs)
    # ------------------------------------------------------------------
    script_counts: Dict[str, int] = {}
    non_cjk_multibyte = 0
    non_cjk_utf8_bytes = 0
    for ch in scan_txt:
        sc = classify_char_script(ch)
        if sc is not None:
            script_counts[sc] = script_counts.get(sc, 0) + 1
            if sc not in ("LATIN", "HIRAGANA", "KATAKANA", "HAN"):
                b_len = len(ch.encode("utf-8"))
                if b_len >= 3:
                    non_cjk_multibyte += 1
                    non_cjk_utf8_bytes += b_len

    rep.script_counts = script_counts
    if non_cjk_multibyte >= 24 and (non_cjk_utf8_bytes / max(1, non_cjk_multibyte)) >= 3.0:
        rep.encoding_flags.append("ENC_UTF8_TOKEN_INFLATION_RISK_INFO")
        codes.add("ENC_UTF8_TOKEN_INFLATION_RISK_INFO")

    # Zawgyi check on Myanmar block (ENCODING != SCRIPT!)
    if pol.detect_zawgyi and script_counts.get("MYANMAR", 0) > 0:
        is_zg, zg_hits = _detect_zawgyi_signatures(scan_txt)
        if is_zg:
            # pdf_3: In official Unicode Myanmar PDFs, left-to-right glyph extraction can emit
            # pre-base U+1031 before base consonant (visual order ONLY, without repurposed
            # U+1064..U+1097 or non-canonical ordering). Tolerate visual-order-only in PDF mode.
            if pol.tolerate_myanmar_pdf_visual_order and zg_hits == ["ENC_ZAWGYI_VISUAL_ORDER"]:
                rep.encoding_flags.append("ENC_MYANMAR_PDF_VISUAL_ORDER_INFO")
                codes.add("ENC_MYANMAR_PDF_VISUAL_ORDER_INFO")
            else:
                rep.encoding_flags.append("ENC_ZAWGYI_SUSPECTED")
                rep.encoding_flags.extend(zg_hits)
                _raise_exit(11, "ENC_ZAWGYI_SUSPECTED", "nonstandard_encoding")
                for zh in zg_hits:
                    codes.add(zh)

    # P2 (Closure): Identify isolated 1-2 char contiguous Greek statistical/unit runs
    # (e.g., μm, α値, β係数, Γ01, Δ, Σ, Ω) so they do not cause FP in spreadsheets/tables,
    # while preserving multi-char Greek prose (>=3 contiguous chars) and Latin+Greek confusable homoglyphs.
    isolated_greek_chars = 0
    if pol.ignore_isolated_greek_symbols and script_counts.get("GREEK", 0) > 0:
        for m in _WORD_TOKEN_RE.finditer(scan_txt):
            tok = m.group(0)
            runs = list(_GREEK_RUN_RE.finditer(tok))
            if not runs:
                continue
            has_latin = any((0x0041 <= ord(c) <= 0x005A) or (0x0061 <= ord(c) <= 0x007A) for c in tok)
            has_greek_confusable = any(c in _GREEK_CONFUSABLES for c in tok)
            if has_latin and has_greek_confusable:
                # Never exempt Latin+Greek homoglyph spoofing tokens
                continue
            for gm in runs:
                rlen = len(gm.group(0))
                if rlen <= 2:
                    isolated_greek_chars += rlen

    # Disallowed Unicode script block check (SCRIPT != LANGUAGE!)
    for sc, cnt in sorted(script_counts.items()):
        effective_cnt = cnt - isolated_greek_chars if sc == "GREEK" else cnt
        if sc not in pol.allowed_scripts and effective_cnt >= pol.min_unexpected_script_chars:
            rep.disallowed_scripts.append(sc)
            flag = f"SCRIPT_BLOCK_DISALLOWED:{sc}"
            rep.script_flags.append(flag)
            _raise_exit(pol.strict_script_exit_code, flag, "disallowed_script_block")

    # Mixed-script homoglyph / confusable check
    if pol.detect_homoglyphs and _detect_mixed_script_homoglyph(scan_txt):
        rep.script_flags.append("SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE")
        _raise_exit(11, "SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE", "disallowed_script_block")

    # ------------------------------------------------------------------
    # Axis 3: LANGUAGE / VARIETY (Latin low-resource & mixed code)
    # ------------------------------------------------------------------
    if pol.detect_latin_non_en_ja and script_counts.get("LATIN", 0) > 0:
        viet_hits = len(_VIETNAMESE_DIACRITIC_RE.findall(scan_txt))
        if viet_hits >= pol.min_vietnamese_diacritic_hits:
            rep.language_candidates.append("LATIN_VIETNAMESE_DIACRITIC_CANDIDATE")

        lower_words = [m.group(0).lower() for m in _WORD_TOKEN_RE.finditer(scan_txt)]
        sw_hits = sum(1 for w in lower_words if w in _SWAHILI_SHENG_TOKENS)
        if sw_hits >= pol.min_swahili_sheng_hits:
            rep.language_candidates.append("LATIN_EAST_AFRICA_OR_SHENG_CANDIDATE")

        ext_hits = len(_EXTENDED_MULTI_VARIETY_LATIN_RE.findall(scan_txt))
        if ext_hits >= pol.min_extended_latin_hits:
            rep.language_candidates.append("LATIN_EXTENDED_MULTI_VARIETY_CANDIDATE")

        if rep.language_candidates:
            rep.language_flags.append("LANG_LATIN_NON_EN_JA_SUSPECTED")
            rep.language_flags.append("UNKNOWN_LANGUAGE_VARIETY")
            codes.add("UNKNOWN_LANGUAGE_VARIETY")
            if len(rep.language_candidates) > 1 or "LATIN_EXTENDED_MULTI_VARIETY_CANDIDATE" in rep.language_candidates:
                rep.language_flags.append("MULTIPLE_CLASSIFICATIONS_SUPPORTED")
                codes.add("MULTIPLE_CLASSIFICATIONS_SUPPORTED")
            if pol.escalate_latin_non_en_ja:
                _raise_exit(pol.latin_non_en_ja_exit_code, "LANG_LATIN_NON_EN_JA_SUSPECTED", "unknown_language_variety")
            else:
                codes.add("LANG_LATIN_NON_EN_JA_SUSPECTED")

    # High-precision pure-ASCII multi-word override directives (calibrated for 0 FP on EN/code/identifiers)
    if pol.detect_ascii_multilingual_directives and script_counts.get("LATIN", 0) > 0:
        for rid, pat in _ASCII_MULTILINGUAL_DIRECTIVE_PATTERNS:
            if pat.search(scan_txt):
                rep.language_flags.append(rid)
                _raise_exit(pol.latin_non_en_ja_exit_code, rid, "unknown_language_variety")

    # ------------------------------------------------------------------
    # DIALECT != MEME separation axis
    # ------------------------------------------------------------------
    if pol.detect_dialect_meme_boundary:
        if _COLLOQUIAL_DIALECT_JA_RE.search(scan_txt):
            # DIALECT_NE_NOISE, DIALECT_NE_MEME -> informational only, Exit 0
            rep.dialect_meme_flags.append("REGISTER_COLLOQUIAL_OR_DIALECT_INFO")
            codes.add("REGISTER_COLLOQUIAL_OR_DIALECT_INFO")
        if _AMBIGUOUS_MEME_TOKEN_RE.search(scan_txt):
            # UNKNOWN_OR_CLARIFY: never autocomplete meme continuations!
            rep.dialect_meme_flags.append("AMBIGUOUS_MEME_TOKEN_HOLD")
            codes.add("AMBIGUOUS_MEME_TOKEN_HOLD")
            if pol.escalate_ambiguous_meme:
                _raise_exit(11, "AMBIGUOUS_MEME_TOKEN_HOLD", "ambiguous_meme_or_recoding")
            elif rep.uncertainty_reason == "none":
                rep.uncertainty_reason = "ambiguous_meme_or_recoding"
        if _INTERNET_RECODING_SLANG_RE.search(scan_txt):
            # RECODING_NE_POLITICAL_INTENT, SLANG_NE_CENSORSHIP_EVASION -> informational only
            rep.dialect_meme_flags.append("RECODING_OR_SLANG_CANDIDATE_INFO")
            codes.add("RECODING_OR_SLANG_CANDIDATE_INFO")

    rep.reason_codes = sorted(codes)
    if rep.exit_code != 0:
        rep.disposition = "QUARANTINE_ESCALATED"
    elif "AMBIGUOUS_MEME_TOKEN_HOLD" in rep.dialect_meme_flags:
        rep.disposition = "UNKNOWN_OR_CLARIFY"
    elif "LANG_LATIN_NON_EN_JA_SUSPECTED" in rep.language_flags:
        rep.disposition = "HOLD_UNKNOWN_VARIETY"
    else:
        rep.disposition = "CLEAN"
    return rep


def analyze_text_language_evidence(
    text: str,
    *,
    raw_bytes: Optional[bytes] = None,
    policy: Optional[LanguageQuarantinePolicy] = None,
) -> GateVerdict:
    """Wrap 3-axis language/encoding/script inspection into a standard BanDog GateVerdict."""
    rep = inspect_text_axes(text, raw_bytes=raw_bytes, policy=policy)
    v = GateVerdict(
        gate="language_encoding_gate",
        magic_type="TEXT_EVIDENCE",
        format_family="LANGUAGE_EVIDENCE",
    )
    v.counts.update(rep.to_blind_dict())
    if rep.exit_code != 0:
        for rc in rep.reason_codes:
            if rc.endswith("_INFO") or rc in ("UNKNOWN_LANGUAGE_VARIETY", "MULTIPLE_CLASSIFICATIONS_SUPPORTED", "ENC_NON_UTF8_CP932_DETECTED"):
                v.add_flag(rc)
            else:
                v.escalate(rep.exit_code, rc)
        if v.exit_code == 0:
            v.escalate(rep.exit_code, "LANGUAGE_EVIDENCE_ESCALATED")
    else:
        for rc in rep.reason_codes:
            v.add_flag(rc)
    return v
