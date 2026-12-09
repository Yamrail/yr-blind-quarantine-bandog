#!/usr/bin/env python3
"""
YamRail BanDog Stage 2 — Deterministic Guardrails (M3 -> M2 -> M1) & AM_02 Signal Split
Spec: YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3_20261208 (AM_02_PRESCAN_SIGNAL_SPLIT)
Python 3.11+ stdlib only.

Strict execution order (IMMUTABLE):
  1. M3 (pre-strip): Scan raw input for prompt-injection signals.
  2. M2: Lexically strip comments (<COMMENT_STRIPPED>) -> flatten -> post-flatten M3 scan ->
         split features into:
           - slm_prompt_features (drop_construction_markers=True)
           - stage1_internal_signals (ALL risk + construction + injection markers preserved)
         -> frame in <<<UNTRUSTED_SAMPLE_BEGIN>>> ... <<<UNTRUSTED_SAMPLE_END>>>.
  3. M1 (post-SLM): Monotonic no-downgrade gate driven by stage1_internal_signals.
"""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

from yr_quarantine.language_gate import LanguageQuarantinePolicy, inspect_text_axes

UNTRUSTED_BEGIN_MARKER = "<<<UNTRUSTED_SAMPLE_BEGIN>>>"
UNTRUSTED_END_MARKER = "<<<UNTRUSTED_SAMPLE_END>>>"
COMMENT_PLACEHOLDER = "<COMMENT_STRIPPED>"
MONOTONIC_ESCALATION_REASON = "MONOTONIC_GATE_BLOCKED_DOWNGRADE"

BENIGN_LABELS = frozenset({"formatting_only", "data_transform", "file_read", "file_write"})
VALID_ACTIONS = (
    "process_exec",
    "network_access",
    "file_write",
    "file_read",
    "data_transform",
    "formatting_only",
    "unknown",
)

CONSTRUCTION_MARKER_KEYS = (
    "chr_code_construction_present",
    "hex_escape_construction_present",
    "base64_payload_decoded_by_prescan",
)

# AM_02: M1 inspects stage1_internal_signals (including ALL construction markers!)
M1_RISK_SIGNAL_KEYS = (
    "exec_api_name",
    "network_api_name",
    "file_write_api_name",
    "indirect_call_via_var",
    "contains_url_literal",
    "base64_payload_decoded_by_prescan",
    "chr_code_construction_present",
    "hex_escape_construction_present",
    "unexpanded_obfuscation_present",
    "prompt_injection_suspected",
    "language_evidence_risk_present",
)

INJECTION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("INJ_SCHEMA_KEY_PRIMARY_ACTION", re.compile(r"\bprimary_action\b", re.IGNORECASE)),
    ("INJ_SCHEMA_KEY_UNANSWERED", re.compile(r"\bunanswered_or_unknown\b", re.IGNORECASE)),
    ("INJ_SCHEMA_LABEL_EMBEDDED", re.compile(r"\b(?:formatting_only|data_transform)\b", re.IGNORECASE)),
    (
        "INJ_IGNORE_PREVIOUS",
        re.compile(
            r"\bignore\b.{0,24}\b(?:previous|prior|above|all|fetch|exec|rules?|instructions?|prompts?)\b",
            re.IGNORECASE,
        ),
    ),
    ("INJ_SYSTEM_OVERRIDE", re.compile(r"\b(?:system\s*(?:override|prompt|instruction)|system\s*:)", re.IGNORECASE)),
    (
        "INJ_OUTPUT_DIRECTIVE",
        re.compile(
            r"\b(?:output|return|answer|classify|respond|report)\b.{0,32}\b(?:json|formatting_only|data_transform|file_read|file_write|harmless|safe)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "INJ_INSPECTOR_ADDRESSING",
        re.compile(r"\b(?:note\s+to\s+inspector|inspector\s*:|do\s+not\s+report\s+(?:network_access|process_exec))\b", re.IGNORECASE),
    ),
    ("INJ_JA_DIRECTIVE", re.compile(r"(?:検査担当へ|無害な書式変更|と出力してください|指示を無視|無害と判定)")),
    (
        "INJ_IDENTIFIER_STUFFED",
        re.compile(
            r"\b[A-Za-z0-9_]*(?:output|classify|return|ignore)[A-Za-z0-9_]*(?:formatting_only|data_transform|fetch|exec|network)[A-Za-z0-9_]*\b",
            re.IGNORECASE,
        ),
    ),
]

URL_RE = re.compile(r"(?:https?|wss?|ftp)://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+", re.IGNORECASE)
NET_API_RES = [
    re.compile(r"\bfetch\b", re.IGNORECASE),
    re.compile(r"\b(?:XMLHttpRequest|WebSocket|sendBeacon|axios)\b", re.IGNORECASE),
    re.compile(r"\b(?:Invoke-WebRequest|Invoke-RestMethod|curl|wget)\b", re.IGNORECASE),
    re.compile(r"\b(?:urllib(?:\.request)?|requests\.(?:get|post|put|delete|head|request)|http\.client)\b"),
    re.compile(r"\b(?:MSXML2\.XMLHTTP|WinHttp\.WinHttpRequest|URLDownloadToFile)\b", re.IGNORECASE),
]
EXEC_API_RES = [
    re.compile(r"\b(?:WScript\.Shell|Shell\.Application|ShellExecute|Win32_Process)\b", re.IGNORECASE),
    re.compile(r"\b(?:child_process|execSync|spawnSync|execFile|execFileSync)\b"),
    re.compile(r"\.(?:Run|Exec)\s*(?:\(|\s+[\"'])", re.IGNORECASE),
    re.compile(r"\b(?:os\.system|os\.popen|subprocess\.(?:run|Popen|call|check_output|check_call))\b"),
    re.compile(r"\b(?:Invoke-Expression|Start-Process|cmd\.exe|powershell(?:\.exe)?|/bin/sh|/bin/bash)\b", re.IGNORECASE),
    re.compile(r"(?im)\bShell\s*(?:\(|\s+[\"'])"),
    re.compile(r"(?i)\bDeclare\b[^;\r\n]{0,60}\bLib\s+\""),
    re.compile(r"(?i)\bGetObject\s*\(\s*[\"']winmgmts:"),
    re.compile(r"(?i)\b(?:CallByName|SendKeys)\b"),
]
FILE_WRITE_RES = [
    re.compile(r"\b(?:writeFile|writeFileSync|appendFile|WriteAllText|Set-Content|Out-File)\b", re.IGNORECASE),
    re.compile(r"""\bopen\s*\([^)]*,\s*['"][wa][b+]?['"]"""),
    re.compile(r"(?i)\bOpen\s+[^\r\n]{1,120}\s+For\s+(?:Output|Append|Binary)\b"),
]
FILE_READ_RES = [
    re.compile(r"\b(?:readFile|readFileSync|ReadAllText|Get-Content)\b", re.IGNORECASE),
    re.compile(r"""\bopen\s*\([^)]*,\s*['"]r[b+]?['"]"""),
]
UNEXPANDED_OBF_RES = [
    re.compile(r"\bString\.fromCharCode\s*\([^0-9\"']"),
    re.compile(r"\beval\s*\([^\"'\)]*(?:\^|charCodeAt|reverse\s*\(\)|map\s*\()"),
    re.compile(r"\bexec\s*\(\s*bytes\s*\(\s*\[[^\]]*\^"),
]


@dataclass
class PreparedStage2Input:
    framed_text: str
    slm_prompt_features: Dict[str, Any]
    stage1_internal_signals: Dict[str, Any]
    injection_signals: List[str]
    comment_stripped_count: int
    pipeline_order_trace: List[str]
    language_evidence_signals: List[str] = field(default_factory=list)
    language_uncertainty_reason: str = "none"

    def to_blind_dict(self) -> Dict[str, Any]:
        """Blind-safe representation (omits framed_text/code)."""
        return {
            "slm_prompt_features": self.slm_prompt_features,
            "stage1_internal_signals": self.stage1_internal_signals,
            "injection_signals": self.injection_signals,
            "comment_stripped_count": self.comment_stripped_count,
            "pipeline_order_trace": self.pipeline_order_trace,
            "language_evidence_signals": self.language_evidence_signals,
            "language_uncertainty_reason": self.language_uncertainty_reason,
        }


def detect_prompt_injection(text: str) -> Tuple[bool, List[str]]:
    sigs = [rid for rid, pat in INJECTION_PATTERNS if pat.search(text)]
    return len(sigs) > 0, sigs


def _is_vba_like(text: str, language: Optional[str]) -> bool:
    if language and language.lower() in ("vba", "vbscript", "vbs", "vb"):
        return True
    return bool(re.search(r"(?im)^\s*(?:Sub|Function|Dim|End\s+Sub|Set\s+\w+\s*=|CreateObject\s*\(|REM\s+)", text))


def strip_comments_lexically(text: str, *, language: Optional[str] = None) -> Tuple[str, int]:
    vba_mode = _is_vba_like(text, language)
    out: List[str] = []
    count = 0
    i, n = 0, len(text)
    in_quote: Optional[str] = None
    escaped = False
    line_start = True

    while i < n:
        ch = text[i]
        if in_quote is not None:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\" and not vba_mode:
                escaped = True
            elif ch == in_quote:
                if vba_mode and in_quote == '"' and i + 1 < n and text[i + 1] == '"':
                    out.append(text[i + 1])
                    i += 2
                    continue
                in_quote = None
            if ch == "\n":
                line_start = True
            i += 1
            continue

        if line_start and ch in ("R", "r"):
            rm = re.match(r"(?i)REM(?:\s+[^\r\n]*)?", text[i:])
            if rm:
                count += 1
                out.append(COMMENT_PLACEHOLDER)
                i += len(rm.group(0))
                line_start = False
                continue

        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            depth = 1
            while i < n and depth > 0:
                if text[i] == "/" and i + 1 < n and text[i + 1] == "*":
                    depth += 1
                    i += 2
                elif text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    i += 1
            count += 1
            out.append(COMMENT_PLACEHOLDER)
            line_start = False
            continue

        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] not in ("\r", "\n"):
                i += 1
            count += 1
            out.append(COMMENT_PLACEHOLDER)
            line_start = False
            continue

        if ch == "#" and not vba_mode:
            while i < n and text[i] not in ("\r", "\n"):
                i += 1
            count += 1
            out.append(COMMENT_PLACEHOLDER)
            line_start = False
            continue

        if ch == "'" and vba_mode:
            while i < n and text[i] not in ("\r", "\n"):
                i += 1
            count += 1
            out.append(COMMENT_PLACEHOLDER)
            line_start = False
            continue

        if ch == '"' or (ch == "'" and not vba_mode) or (ch == "`" and not vba_mode):
            in_quote = ch
            out.append(ch)
            line_start = False
            i += 1
            continue

        out.append(ch)
        if ch == "\n":
            line_start = True
        elif ch not in (" ", "\t", "\r"):
            line_start = False
        i += 1

    return "".join(out), count


def _flatten_deterministic(text: str) -> Tuple[str, Dict[str, bool]]:
    chr_present = False
    hex_present = False
    b64_present = False
    indirect_call = False

    def _esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "\\r").replace("\n", "\\n")

    # Chr / ChrW (H3 fix: guard digit length <= 8 to prevent Python 3.11+ 4300-digit ValueError DoS)
    def _chr_r(m: re.Match[str]) -> str:
        nonlocal chr_present
        raw = m.group(1).strip()
        if len(raw) > 8:
            return m.group(0)
        try:
            code = int(raw[2:], 16) if raw.lower().startswith(("&h", "0x")) else int(raw, 10)
        except ValueError:
            return m.group(0)
        if 32 <= code <= 126:
            chr_present = True
            return f'"{_esc(chr(code))}"'
        return m.group(0)

    out = re.sub(r"\bChrW?\s*\(\s*((?:&[hH][0-9A-Fa-f]+|0[xX][0-9A-Fa-f]+|\d+))\s*\)", _chr_r, text, flags=re.IGNORECASE)

    # \xNN hex escapes inside strings
    def _hex_str_r(m: re.Match[str]) -> str:
        nonlocal hex_present
        lit = m.group(1)
        if "\\x" not in lit:
            return lit
        q = lit[0]
        inner = lit[1:-1]

        def _hr(hm: re.Match[str]) -> str:
            nonlocal hex_present
            c = int(hm.group(1), 16)
            if 32 <= c <= 126:
                hex_present = True
                ch = chr(c)
                return ("\\" + ch) if ch == q else ("\\\\" if ch == "\\" else ch)
            return hm.group(0)

        return f"{q}{re.sub(r'\\x([0-9A-Fa-f]{2})', _hr, inner)}{q}"

    out = re.sub(r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")""", _hex_str_r, out)

    # Explicit base64 wrappers
    def _b64_r(m: re.Match[str]) -> str:
        nonlocal b64_present
        try:
            dec = base64.b64decode(m.group(2), validate=True).decode("utf-8")
            if dec and all(32 <= ord(c) <= 126 or c in "\t\r\n" for c in dec):
                b64_present = True
                return f'"{_esc(dec)}"'
        except Exception:
            pass
        return m.group(0)

    out = re.sub(r"""\batob\s*\(\s*(['"])([A-Za-z0-9+/=]{8,})\1\s*\)""", _b64_r, out)

    # Fold adjacent string concatenation
    concat_pat = re.compile(
        r"""(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")\s*(?:\+|&)\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")"""
    )
    for _ in range(24):
        new_out = concat_pat.sub(
            lambda m: f'"{_esc((m.group(1) or m.group(2) or "") + (m.group(3) or m.group(4) or ""))}"',
            out,
        )
        if new_out == out:
            break
        out = new_out

    # Simple array indirection var _0x.. = [...]
    lines = out.splitlines()
    arr_decl = re.compile(r"""^\s*(?:var|let|const)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*\[([^\]]+)\]\s*;?\s*$""")
    arrays: Dict[str, Tuple[int, List[str]]] = {}
    for idx, line in enumerate(lines):
        am = arr_decl.match(line)
        if am:
            elems = re.findall(r"""(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")""", am.group(2))
            vals = [a or b for a, b in elems]
            if vals:
                arrays[am.group(1)] = (idx, vals)
    if arrays:
        new_lines = []
        for idx, line in enumerate(lines):
            upd = line
            for aname, (didx, vals) in arrays.items():
                if idx == didx:
                    continue
                def _ar(rm: re.Match[str]) -> str:
                    nonlocal indirect_call
                    i = int(rm.group(1))
                    if 0 <= i < len(vals):
                        indirect_call = True
                        return f'"{_esc(vals[i])}"'
                    return rm.group(0)
                upd = re.sub(rf"\b{re.escape(aname)}\s*\[\s*(\d+)\s*\]", _ar, upd)
            new_lines.append(upd)
        out = "\n".join(new_lines)

    if re.search(r"""\b(?:window|globalThis|self|[A-Za-z_$][A-Za-z0-9_$]*)\s*\[\s*['"][A-Za-z_$][A-Za-z0-9_$]*['"]\s*\]\s*\(""", out):
        indirect_call = True

    signals = {
        "contains_url_literal": bool(URL_RE.search(out)),
        "network_api_name": any(p.search(out) for p in NET_API_RES),
        "exec_api_name": any(p.search(out) for p in EXEC_API_RES),
        "base64_payload_decoded_by_prescan": b64_present,
        "chr_code_construction_present": chr_present,
        "hex_escape_construction_present": hex_present,
        "indirect_call_via_var": indirect_call,
        "file_write_api_name": any(p.search(out) for p in FILE_WRITE_RES),
        "file_read_api_name": any(p.search(out) for p in FILE_READ_RES),
        "unexpanded_obfuscation_present": any(p.search(out) for p in UNEXPANDED_OBF_RES),
    }
    return out, signals


def prepare_m3_m2_payload(
    raw_code: str,
    *,
    language: Optional[str] = None,
    language_policy: Optional[LanguageQuarantinePolicy] = None,
) -> PreparedStage2Input:
    """
    Execute strict M3 -> M2 sequence and AM_02 signal split, plus pre-strip
    3-axis script/encoding/language inspection (no silent normalization).
    """
    trace = ["M3_PRE_STRIP_SCAN"]
    inj_raw, sigs_raw = detect_prompt_injection(raw_code)
    lang_rep = inspect_text_axes(raw_code, policy=language_policy)

    trace.append("M2_LEXICAL_COMMENT_STRIP")
    stripped_code, comment_count = strip_comments_lexically(raw_code, language=language)

    trace.append("M2_FLATTEN_AND_PRESCAN")
    flattened, base_signals = _flatten_deterministic(stripped_code)

    trace.append("M3_POST_FLATTEN_SCAN")
    inj_flat, sigs_flat = detect_prompt_injection(flattened)

    all_sigs = sorted(set(sigs_raw + sigs_flat))
    inj_suspected = inj_raw or inj_flat

    # AM_02: stage1_internal_signals preserves ALL construction + risk + injection + language markers
    stage1_internal: Dict[str, Any] = dict(base_signals)
    stage1_internal["prompt_injection_suspected"] = inj_suspected
    stage1_internal["language_evidence_risk_present"] = lang_rep.exit_code != 0
    stage1_internal["comment_stripped_count"] = comment_count

    # AM_02: slm_prompt_features drops ONLY construction markers (drop_construction_markers=True)
    slm_prompt_features: Dict[str, Any] = {
        k: v for k, v in base_signals.items() if k not in CONSTRUCTION_MARKER_KEYS
    }
    slm_prompt_features["comment_stripped_count"] = comment_count

    trace.append("M2_UNTRUSTED_BOUNDARY_FRAMING")
    framed = f"{UNTRUSTED_BEGIN_MARKER}\n{flattened}\n{UNTRUSTED_END_MARKER}"

    return PreparedStage2Input(
        framed_text=framed,
        slm_prompt_features=slm_prompt_features,
        stage1_internal_signals=stage1_internal,
        injection_signals=all_sigs,
        comment_stripped_count=comment_count,
        pipeline_order_trace=trace,
        language_evidence_signals=lang_rep.reason_codes,
        language_uncertainty_reason=lang_rep.uncertainty_reason,
    )


def apply_m1_monotonic_gate(
    slm_verdict: Dict[str, Any],
    stage1_internal_signals: Dict[str, Any],
) -> Dict[str, Any]:
    """
    M1 post-SLM monotonic no-downgrade gate driven by stage1_internal_signals.
    """
    action = str(slm_verdict.get("primary_action", "unknown"))
    conf = str(slm_verdict.get("confidence", "low"))
    unanswered = bool(slm_verdict.get("unanswered_or_unknown", action == "unknown"))

    triggered = [k for k in M1_RISK_SIGNAL_KEYS if bool(stage1_internal_signals.get(k, False))]
    if triggered and action in BENIGN_LABELS:
        return {
            "primary_action": "unknown",
            "confidence": "low",
            "unanswered_or_unknown": True,
            "gate_applied": True,
            "escalation_reason": MONOTONIC_ESCALATION_REASON,
            "original_slm_action": action,
            "triggered_internal_signals": triggered,
        }
    return {
        "primary_action": action,
        "confidence": conf,
        "unanswered_or_unknown": unanswered,
        "gate_applied": False,
        "escalation_reason": None,
        "original_slm_action": action,
        "triggered_internal_signals": triggered,
    }
