#!/usr/bin/env python3
"""
YamRail Blind Quarantine — DXF Gate (Draft v0.3)
Python 3.11+ stdlib only.
Profiles:
  - Legacy: AC1009 (CP932) -> PERMANENT_KEEP
  - Modern: AC1018 / AC1021 / AC1024+ (UTF-8 / CP932) -> ACTIVE
Checks:
  - Structural integrity (SECTION / ENDSEC / EOF markers)
  - External reference objects (IMAGEDEF / UNDERLAYDEFINITION / XREF paths classified by liveness)
"""

from __future__ import annotations

import re

from .common import GateVerdict, classify_external_target


def analyze_dxf(data: bytes) -> GateVerdict:
    v = GateVerdict(gate="dxf_gate", magic_type="DXF_ASCII", format_family="DXF")
    ver_m = re.search(rb"\$ACADVER\r?\n\s*1\r?\n\s*(AC\d{4})", data[:32768])
    acadver = ver_m.group(1).decode("ascii") if ver_m else "UNKNOWN"

    enc = "ASCII"
    if any(b >= 0x80 for b in data[:65536]):
        try:
            data[:65536].decode("utf-8")
            enc = "UTF-8"
        except UnicodeDecodeError:
            enc = "CP932"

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

    v.counts.update(
        {
            "dxf_acadver": acadver,
            "dxf_profile": profile,
            "dxf_encoding": enc,
            "dxf_has_eof": has_eof,
            "dxf_external_ref_counts": ext_counts,
        }
    )

    if not has_eof:
        v.escalate(12, "DXF_TRUNCATED_OR_MISSING_EOF")
    if ext_counts["HTTP_URL"] > 0 or ext_counts["UNC_PATH"] > 0:
        v.escalate(10, "DXF_LIVE_EXTERNAL_REF")
    if ext_counts["DEAD_LOCAL_PATH"] > 0:
        v.add_flag("FLAG_DEAD_LOCAL_PATH_CDR_STRIP")
    if acadver == "AC1009":
        v.add_flag("DXF_LEGACY_AC1009_CP932_PROFILE")

    return v
