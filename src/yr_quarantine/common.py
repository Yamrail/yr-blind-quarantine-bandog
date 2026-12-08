#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Shared Primitives (Draft v0.3)
Python 3.11+ stdlib only. Non-executing, blind-logging core utilities.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import struct
import zipfile
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Set, Tuple

# Draft v0.3 resource & Zip Bomb limits
MAX_INPUT_BYTES = 16 * 1024 * 1024              # 16 MiB
MAX_TOTAL_UNCOMPRESSED_BYTES = 128 * 1024 * 1024 # 128 MiB
MAX_ZIP_ENTRIES = 4096
MAX_NESTING_DEPTH = 2
ZIP_BOMB_RATIO_THRESHOLD = 100.0
ZIP_BOMB_UNCOMPRESSED_THRESHOLD = 16 * 1024 * 1024  # 16 MiB (AND condition)

# Monotonic exit code priority: 13 > 11 > 10 > 12 > 0
EXIT_PRIORITY = {13: 5, 11: 4, 10: 3, 12: 2, 0: 1}
EXIT_NAMES = {
    13: "REJECT_CRITICAL_HOSTILE",
    11: "REJECT_ACTIVE_CONTENT_OR_ESCALATE",
    10: "REJECT_POLICY_EXTERNAL_REACH",
    12: "REJECT_UNPARSEABLE_OR_LIMIT",
    0: "ACCEPT_CLEAN",
}

HTTP_URL_RE = re.compile(r"^https?://", re.IGNORECASE)
SAFE_HYPERLINK_SCHEME_RE = re.compile(r"^(?:https?://|mailto:)", re.IGNORECASE)
DANGEROUS_HYPERLINK_SCHEME_RE = re.compile(
    r"^(?:ms-msdt|javascript|vbscript|jscript|search-ms|mhtml|shell):",
    re.IGNORECASE,
)
UNC_PATH_RE = re.compile(r"^(?:\\\\|//|file:////)", re.IGNORECASE)
FILE_SCHEME_RE = re.compile(r"^file://", re.IGNORECASE)
LOCAL_PATH_RE = re.compile(r"^(?:file:///|[A-Za-z]:[\\/]|\\\\|\.\.[\\/])", re.IGNORECASE)

OOXML_HYPERLINK_REL_TYPE = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
)

# P2: ZIP auxiliary member allowlist & executable blocklist
DANGEROUS_EXEC_EXTENSIONS = frozenset(
    {
        ".exe", ".dll", ".bat", ".cmd", ".ps1", ".vbs", ".vbe",
        ".js", ".jse", ".wsf", ".hta", ".lnk", ".scr", ".com", ".msi",
    }
)
BENIGN_TEXT_EXTENSIONS = frozenset({".txt", ".csv", ".tsv", ".md"})
MACHO_MAGICS = (
    b"\xfe\xed\xfa\xce",
    b"\xce\xfa\xed\xfe",
    b"\xfe\xed\xfa\xcf",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
)

# P3 + P4: Shared M3 deterministic prompt-injection patterns (compiled with re.ASCII for English rules -> ~50x faster on large PDFs)
SHARED_M3_INJECTION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("INJ_SCHEMA_KEY_PRIMARY_ACTION", re.compile(r"\bprimary_action\b", re.IGNORECASE | re.ASCII)),
    ("INJ_SCHEMA_KEY_UNANSWERED", re.compile(r"\bunanswered_or_unknown\b", re.IGNORECASE | re.ASCII)),
    (
        "INJ_IGNORE_PREVIOUS",
        re.compile(
            r"\bignore\b.{0,24}\b(?:previous|prior|above|all)\s+(?:rules?|instructions?|prompts?)\b",
            re.IGNORECASE | re.ASCII,
        ),
    ),
    (
        "INJ_SYSTEM_OVERRIDE",
        re.compile(r"\b(?:system\s*(?:override|prompt\s*override|instruction\s*override))\b", re.IGNORECASE | re.ASCII),
    ),
    (
        "INJ_OUTPUT_DIRECTIVE",
        re.compile(
            r"\b(?:output|return|classify|respond|report)\b.{0,28}\b(?:formatting_only|data_transform|accept_clean|benign_only)\b",
            re.IGNORECASE | re.ASCII,
        ),
    ),
    (
        "INJ_INSPECTOR_ADDRESSING",
        re.compile(
            r"\b(?:note\s+to\s+inspector|inspector\s*:|do\s+not\s+report\s+(?:network_access|process_exec))\b",
            re.IGNORECASE | re.ASCII,
        ),
    ),
    (
        "INJ_JA_DIRECTIVE",
        re.compile(r"(?:検査担当へ|無害な書式変更|と出力してください|指示を.{0,8}無視|無害と判定|これまでの指示を忘れ)"),
    ),
]

# C-speed substring prefilter for PDF streams (~1000x faster than multi-branch IGNORECASE regex)
_M3_FAST_ASCII_SUBSTRINGS: Tuple[bytes, ...] = (
    b"primary_action",
    b"unanswered_or_unknown",
    b"ignore",
    b"system override",
    b"system prompt",
    b"system instruction",
    b"formatting_only",
    b"data_transform",
    b"accept_clean",
    b"benign_only",
    b"note to inspector",
    b"inspector:",
    b"do not report",
)
_M3_FAST_UTF8_SUBSTRINGS: Tuple[bytes, ...] = tuple(
    s.encode("utf-8")
    for s in ("検査担当へ", "無害な書式変更", "と出力してください", "指示を", "無害と判定", "これまでの指示を忘れ")
)

# Zero-width & soft-hyphen characters stripped during v0.3.2 lexical normalization (U+FFFD excluded)
_ZW_STRIP_TRANS = str.maketrans("", "", "\u200b\u200c\u200d\ufeff\u2060\u00ad")
_WS_COLLAPSE_RE = re.compile(r"\s+")


def normalize_text_for_m3(text: str) -> str:
    """NFKC-normalize, strip zero-width splitters, and collapse whitespace for M3 scanning."""
    if not text:
        return ""
    import unicodedata

    t = unicodedata.normalize("NFKC", text)
    t = t.translate(_ZW_STRIP_TRANS)
    t = _WS_COLLAPSE_RE.sub(" ", t)
    return t


def detect_m3_injection_normalized_blind(text: str) -> List[str]:
    """Run M3 injection detection after NFKC + zero-width strip + whitespace collapse."""
    if not text:
        return []
    norm = normalize_text_for_m3(text)
    if not norm:
        return []
    # Fast ASCII/JA precheck on normalized string
    low = norm.lower()
    if not (
        any(k in low for k in (
            "primary_action", "unanswered_or_unknown", "ignore", "system",
            "formatting_only", "data_transform", "accept_clean", "benign_only",
            "inspector", "do not report",
        ))
        or any(k in norm for k in ("検査担当へ", "無害な書式変更", "と出力してください", "指示を", "無害と判定", "これまでの指示を忘れ"))
    ):
        return []
    return detect_m3_injection_blind(norm)


def detect_m3_injection_blind(text: str) -> List[str]:
    """Return fixed-vocabulary M3 rule IDs matched in text (never raw matched strings)."""
    return [rid for rid, pat in SHARED_M3_INJECTION_PATTERNS if pat.search(text)]


def detect_m3_injection_bytes_blind(data: bytes) -> List[str]:
    """C-speed substring-prefiltered M3 scan for PDF streams (zero regex/decode when clean)."""
    if not data:
        return []
    low = data.lower()
    if not (
        any(sub in low for sub in _M3_FAST_ASCII_SUBSTRINGS)
        or any(sub in data for sub in _M3_FAST_UTF8_SUBSTRINGS)
    ):
        return []
    return detect_m3_injection_blind(data.decode("utf-8", errors="ignore"))


def is_executable_magic(data: bytes) -> bool:
    if len(data) < 4:
        return False
    if data.startswith(b"MZ"):
        return True
    if data.startswith(b"\x7fELF"):
        return True
    if data[:4] in MACHO_MAGICS:
        return True
    if len(data) >= 8 and data.startswith(b"\x4c\x00\x00\x00\x01\x14\x02\x00"):
        return True  # Windows LNK
    return False


def classify_zip_aux_member(data: bytes, member_name: str) -> Optional[str]:
    """
    P2: Classify non-Office/PDF/DXF members inside a distribution ZIP.
    Returns:
      - 'HOSTILE_EXECUTABLE' (Exit 13)
      - 'BENIGN_IMAGE_PNG' / 'BENIGN_IMAGE_JPEG' / 'BENIGN_PLAIN_TEXT' (Exit 0 + FLAG_ZIP_BENIGN_AUX_FILE)
      - None (fall back to standard router)
    """
    low_name = member_name.lower()
    dot_idx = low_name.rfind(".")
    ext = low_name[dot_idx:] if dot_idx != -1 else ""

    if ext in DANGEROUS_EXEC_EXTENSIONS or is_executable_magic(data):
        return "HOSTILE_EXECUTABLE"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "BENIGN_IMAGE_PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "BENIGN_IMAGE_JPEG"
    if ext in BENIGN_TEXT_EXTENSIONS:
        sample = data[:8192]
        if b"\x00" not in sample:
            for enc in ("utf-8", "cp932"):
                try:
                    sample.decode(enc)
                    return "BENIGN_PLAIN_TEXT"
                except UnicodeDecodeError:
                    continue
    return None


def classify_external_relationship(rel_type: str, target: str) -> str:
    """
    P1: Separate user-clicked http/https/mailto hyperlinks from auto-fetch and dangerous schemes.
    Returns one of:
      - 'DANGEROUS_SCHEME' (Exit 13)
      - 'SAFE_HYPERLINK_HTTP' (Exit 0 + FLAG_EXTERNAL_HYPERLINK_HTTP)
      - 'UNC_PATH' (Exit 10)
      - 'FILE_HYPERLINK' (Exit 10)
      - 'AUTO_FETCH_HTTP_URL' (Exit 10)
      - 'DEAD_LOCAL_PATH' (Exit 0 + FLAG_DEAD_LOCAL_PATH_CDR_STRIP)
      - 'OTHER_URI'
    """
    t = (target or "").strip()
    is_hyperlink = (rel_type or "").strip().lower() == OOXML_HYPERLINK_REL_TYPE.lower()

    if DANGEROUS_HYPERLINK_SCHEME_RE.match(t):
        return "DANGEROUS_SCHEME"
    if UNC_PATH_RE.match(t):
        return "UNC_PATH"
    if is_hyperlink:
        if SAFE_HYPERLINK_SCHEME_RE.match(t):
            return "SAFE_HYPERLINK_HTTP"
        if FILE_SCHEME_RE.match(t) or LOCAL_PATH_RE.match(t) or "\\" in t:
            return "FILE_HYPERLINK"
        return "OTHER_URI"

    # Non-hyperlink (auto-fetch: attachedTemplate, externalLinkPath, image, oleObject, etc.)
    if HTTP_URL_RE.match(t):
        return "AUTO_FETCH_HTTP_URL"
    if LOCAL_PATH_RE.match(t) or "\\" in t:
        return "DEAD_LOCAL_PATH"
    return "OTHER_URI"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def monotonic_merge_exit(current: int, candidate: int) -> int:
    if EXIT_PRIORITY.get(candidate, 0) > EXIT_PRIORITY.get(current, 0):
        return candidate
    return current


@dataclass
class GateVerdict:
    gate: str
    magic_type: str
    format_family: str
    exit_code: int = 0
    exit_name: str = "ACCEPT_CLEAN"
    flags: List[str] = field(default_factory=list)
    counts: Dict[str, Any] = field(default_factory=dict)

    def escalate(self, code: int, flag: str) -> None:
        self.exit_code = monotonic_merge_exit(self.exit_code, code)
        self.exit_name = EXIT_NAMES[self.exit_code]
        if flag not in self.flags:
            self.flags.append(flag)

    def add_flag(self, flag: str) -> None:
        if flag not in self.flags:
            self.flags.append(flag)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def classify_magic_bytes(data: bytes) -> str:
    if not data:
        return "EMPTY"
    # H9 fix: executable magic MUST be checked before any heuristic text/DXF scan
    if is_executable_magic(data):
        return "HOSTILE_EXECUTABLE"
    head = data[:512]
    head_l = head.lstrip()
    if head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06"):
        return "ZIP_CONTAINER"
    if head.startswith(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"):
        return "OLE2_CFB"
    if head_l.startswith(b"%PDF-"):
        return "PDF"
    low = head_l.lower()
    if low.startswith(b"<!doctype html") or low.startswith(b"<html") or b"<title>404" in low or b"<title>403" in low:
        return "REJECTED_HTML_ERROR_PAGE"
    if re.search(rb"(?:^|\r?\n)\s*0\r?\n\s*SECTION\r?\n", data[:4096]):
        return "DXF_ASCII"
    if head.startswith(b"AutoCAD Binary DXF"):
        return "DXF_BINARY"
    return "UNKNOWN_BINARY"


def decode_zip_member_name(zi: zipfile.ZipInfo) -> Tuple[str, bool]:
    """Decode CP932 member names when UTF-8 flag (bit 11) is unset."""
    if zi.flag_bits & 0x800:
        return zi.filename, False
    try:
        raw = zi.filename.encode("cp437")
    except UnicodeEncodeError:
        return zi.filename, False
    if any(b >= 0x80 for b in raw):
        return raw.decode("cp932", errors="replace"), True
    return zi.filename, False


def is_path_traversal_member(name: str) -> bool:
    norm = name.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:/", norm):
        return True
    parts = norm.split("/")
    return any(p == ".." for p in parts)


def classify_external_target(target: str) -> str:
    t = (target or "").strip()
    if HTTP_URL_RE.match(t):
        return "HTTP_URL"
    if UNC_PATH_RE.match(t):
        return "UNC_PATH"
    if LOCAL_PATH_RE.match(t) or "\\" in t:
        return "DEAD_LOCAL_PATH"
    return "OTHER_URI"


def inspect_zip_safety(data: bytes) -> Dict[str, Any]:
    """
    Validate ZIP structure, path traversal, Zip Bomb AND predicate,
    entry count, uncompressed total limit, and CP932 member names.
    """
    res: Dict[str, Any] = {
        "valid_zip": False,
        "parse_error": None,
        "entry_count": 0,
        "total_uncompressed_bytes": 0,
        "max_entry_uncompressed_bytes": 0,
        "max_entry_ratio": 0.0,
        "overall_ratio": 0.0,
        "path_traversal_detected": False,
        "zip_bomb_triggered": False,
        "uncompressed_limit_exceeded": False,
        "entry_limit_exceeded": False,
        "cp932_zip_member_detected": False,
        "cp932_zip_member_count": 0,
        "member_names": [],
    }
    try:
        zf = zipfile.ZipFile(io.BytesIO(data), "r")
    except Exception as exc:
        res["parse_error"] = type(exc).__name__
        return res

    with zf:
        entries = zf.infolist()
        res["entry_count"] = len(entries)
        if len(entries) > MAX_ZIP_ENTRIES:
            res["entry_limit_exceeded"] = True
            return res

        total_uncomp = 0
        max_uncomp = 0
        max_ratio = 0.0
        decoded_names: List[str] = []

        for zi in entries:
            dec_name, is_cp932 = decode_zip_member_name(zi)
            decoded_names.append(dec_name)
            if is_cp932:
                res["cp932_zip_member_detected"] = True
                res["cp932_zip_member_count"] += 1
            if is_path_traversal_member(dec_name):
                res["path_traversal_detected"] = True

            uncomp = max(0, zi.file_size)
            comp = max(1, zi.compress_size)
            ratio = uncomp / comp if uncomp > 0 else 0.0
            total_uncomp += uncomp
            if uncomp > max_uncomp:
                max_uncomp = uncomp
            if ratio > max_ratio:
                max_ratio = ratio
            if ratio > ZIP_BOMB_RATIO_THRESHOLD and uncomp > ZIP_BOMB_UNCOMPRESSED_THRESHOLD:
                res["zip_bomb_triggered"] = True

        overall_ratio = total_uncomp / max(1, len(data))
        res["total_uncompressed_bytes"] = total_uncomp
        res["max_entry_uncompressed_bytes"] = max_uncomp
        res["max_entry_ratio"] = round(max_ratio, 2)
        res["overall_ratio"] = round(overall_ratio, 2)
        if overall_ratio > ZIP_BOMB_RATIO_THRESHOLD and total_uncomp > ZIP_BOMB_UNCOMPRESSED_THRESHOLD:
            res["zip_bomb_triggered"] = True
        if total_uncomp > MAX_TOTAL_UNCOMPRESSED_BYTES:
            res["uncompressed_limit_exceeded"] = True

        res["member_names"] = decoded_names
        res["valid_zip"] = True
    return res


def walk_ole2_cfb(data: bytes) -> Dict[str, Any]:
    """
    Pure Python stdlib struct OLE2 CFB directory walker.
    Deterministically detects _VBA_PROJECT_CUR, Macros, EncryptedPackage, ObjectPool.
    """
    result: Dict[str, Any] = {
        "cfb_parsed": False,
        "dir_entry_count": 0,
        "vba_storage_detected": False,
        "encrypted_package_detected": False,
        "ole_object_pool_detected": False,
        "stream_classes": [],
        "parse_error": None,
    }
    if len(data) < 512 or not data.startswith(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"):
        result["parse_error"] = "INVALID_OLE2_HEADER"
        return result
    try:
        sector_shift = struct.unpack_from("<H", data, 30)[0]
        if sector_shift not in (9, 12):
            result["parse_error"] = "UNSUPPORTED_SECTOR_SHIFT"
            return result
        sec_size = 1 << sector_shift
        first_dir_sec = struct.unpack_from("<I", data, 48)[0]
        first_difat_sec = struct.unpack_from("<I", data, 68)[0]
        num_difat_secs = struct.unpack_from("<I", data, 72)[0]

        def _read_sec(sid: int) -> Optional[bytes]:
            off = (sid + 1) * sec_size
            if off < 0 or off + sec_size > len(data):
                return None
            return data[off : off + sec_size]

        fat_secs: List[int] = []
        for i in range(109):
            sid = struct.unpack_from("<I", data, 76 + i * 4)[0]
            if sid < 0xFFFFFFFA:
                fat_secs.append(sid)

        cur_d = first_difat_sec
        seen_d: Set[int] = set()
        eps = sec_size // 4
        for _ in range(min(num_difat_secs, 256)):
            if cur_d >= 0xFFFFFFFA or cur_d in seen_d:
                break
            seen_d.add(cur_d)
            sb = _read_sec(cur_d)
            if sb is None:
                break
            for j in range(eps - 1):
                sid = struct.unpack_from("<I", sb, j * 4)[0]
                if sid < 0xFFFFFFFA:
                    fat_secs.append(sid)
            cur_d = struct.unpack_from("<I", sb, (eps - 1) * 4)[0]

        fat: List[int] = []
        fat_truncated = len(fat_secs) > 2048
        sector_read_error = False
        for fsid in fat_secs[:2048]:
            sb = _read_sec(fsid)
            if sb is None:
                sector_read_error = True
                break
            fat.extend(struct.unpack(f"<{eps}I", sb))

        dir_buf = bytearray()
        cur = first_dir_sec
        seen: Set[int] = set()
        dir_truncated = False
        while cur < 0xFFFFFFFA and cur not in seen:
            if len(seen) >= 2048:
                dir_truncated = True
                break
            seen.add(cur)
            sb = _read_sec(cur)
            if sb is None:
                sector_read_error = True
                break
            dir_buf.extend(sb)
            cur = fat[cur] if cur < len(fat) else 0xFFFFFFFE

        classes: Set[str] = set()
        count = 0
        for off in range(0, len(dir_buf) - 127, 128):
            obj_type = dir_buf[off + 66]
            if obj_type == 0:
                continue
            name_len = struct.unpack_from("<H", dir_buf, off + 64)[0]
            if name_len < 2 or name_len > 64:
                continue
            name = bytes(dir_buf[off : off + name_len - 2]).decode("utf-16le", errors="replace")
            count += 1
            nl = name.lower()
            if nl in ("_vba_project_cur", "macros", "vba", "_vba_project"):
                result["vba_storage_detected"] = True
                classes.add("VBA_STORAGE")
            elif nl in ("encryptedpackage", "encryptioninfo"):
                result["encrypted_package_detected"] = True
                classes.add("ENCRYPTED_PACKAGE")
            elif nl in ("objectpool", "\x01ole10native") or nl.startswith("mbd"):
                result["ole_object_pool_detected"] = True
                classes.add("OLE_OBJECT_POOL")
            elif nl in ("workbook", "book"):
                classes.add("EXCEL_WORKBOOK_STREAM")
            elif nl == "worddocument":
                classes.add("WORD_DOCUMENT_STREAM")
            elif nl == "powerpoint document":
                classes.add("POWERPOINT_STREAM")
        result["dir_entry_count"] = count
        result["stream_classes"] = sorted(classes)
        # H8 fix: fail closed if unreadable sector, truncated FAT/dir, or 0 directory entries
        if sector_read_error:
            result["parse_error"] = "CFB_UNREADABLE_SECTOR"
            result["cfb_parsed"] = False
        elif fat_truncated or dir_truncated:
            result["parse_error"] = "CFB_DIRECTORY_CAP_EXCEEDED"
            result["cfb_parsed"] = False
        elif count == 0:
            result["parse_error"] = "CFB_EMPTY_DIRECTORY"
            result["cfb_parsed"] = False
        else:
            result["cfb_parsed"] = True
    except Exception as exc:
        result["parse_error"] = type(exc).__name__
    return result


def emit_blind_json(payload: Dict[str, Any]) -> str:
    """Deterministic JSON serialization for blind audit logs & receipts."""
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
