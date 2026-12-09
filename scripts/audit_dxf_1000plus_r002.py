#!/usr/bin/env python3
"""Blind forensic auditor across all 1,000+ harvested real DXF drawings (default / strict_en_ja / mhlw_14)."""

from __future__ import annotations

import collections
import datetime as dt
import json
import pathlib
import sys
import unicodedata
from typing import Any, Dict, List

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE / "src"))

from yr_quarantine.language_gate import classify_char_script, get_language_policy
from yr_quarantine.router import route_file


def main() -> int:
    root = pathlib.Path(r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf_1000plus")
    manifest = root / "MANIFEST.jsonl"
    pol_st = get_language_policy("strict_en_ja")
    pol_mh = get_language_policy("mhlw_14")

    c_def, c_st, c_mh = collections.Counter(), collections.Counter(), collections.Counter()
    ch_prev = collections.Counter()
    flags_mh = collections.Counter()
    non_zero: List[Dict[str, Any]] = []
    crashes = 0
    total = 0

    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        fp = root / rec["archive_relpath"]
        if not fp.exists():
            continue
        total += 1
        try:
            r0 = route_file(fp)
            rs = route_file(fp, language_policy=pol_st)
            rm = route_file(fp, language_policy=pol_mh)
            e0, es, em = r0["exit_code"], rs["exit_code"], rm["exit_code"]
            c_def[str(e0)] += 1
            c_st[str(es)] += 1
            c_mh[str(em)] += 1
            for ck in r0.get("counts", {}).get("dxf_channel_counts", {}):
                ch_prev[ck] += 1
            for f in rm["flags"]:
                flags_mh[f] += 1
            if e0 != 0 or es != 0 or em != 0:
                non_zero.append({
                    "sha256_prefix": rec["sha256"][:16],
                    "track": rec["track"],
                    "dxf_kind": rec["dxf_kind"],
                    "acadver": rec["acadver"],
                    "encoding": rec["encoding"],
                    "size_bytes": rec["size_bytes"],
                    "exits": {"default": e0, "strict_en_ja": es, "mhlw_14": em},
                    "flags_default": [f for f in sorted(r0["flags"]) if not f.endswith("_INFO")],
                    "flags_strict": [f for f in sorted(rs["flags"]) if not f.endswith("_INFO")],
                    "flags_mhlw14": [f for f in sorted(rm["flags"]) if not f.endswith("_INFO")],
                    "language_evidence_mhlw14": rm.get("counts", {}).get("dxf_language_evidence", {}).get("script_axis", {}),
                })
        except Exception:
            crashes += 1

    out = {
        "schema_id": "yr.bandog.r002_dxf_1000plus_finale_audit.v1",
        "evaluated_at_jst": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
        "total_dxf_files": total,
        "crashes": crashes,
        "exits_default": dict(c_def),
        "exits_strict_en_ja": dict(c_st),
        "exits_mhlw_14": dict(c_mh),
        "channel_prevalence": dict(ch_prev.most_common()),
        "top_mhlw14_flags": dict(flags_mh.most_common(15)),
        "non_zero_count_any_mode": len(non_zero),
        "non_zero_cases": non_zero,
    }
    out_path = WORKSPACE / "artifacts" / "dxf_1000plus_finale_audit.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps({
        "total_dxf_files": total,
        "crashes": crashes,
        "exits_default": dict(c_def),
        "exits_strict_en_ja": dict(c_st),
        "exits_mhlw_14": dict(c_mh),
        "channel_prevalence": dict(ch_prev.most_common()),
        "non_zero_count_any_mode": len(non_zero),
    }, indent=2, ensure_ascii=False))
    for c in non_zero[:40]:
        print(
            f"{c['sha256_prefix']} {c['acadver']:7s} {c['encoding']:15s} "
            f"ex={c['exits']['default']}/{c['exits']['strict_en_ja']}/{c['exits']['mhlw_14']} "
            f"mhlw={c['flags_mhlw14']} str={c['flags_strict']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
