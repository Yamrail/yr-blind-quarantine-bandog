#!/usr/bin/env python3
"""
YamRail Blind Quarantine — R002 Live 14-Language Corpus Cross-Check Harness (v0.4)
Runs harvested real-world multilingual public/infrastructure documents through:
  1. Stage 1 router (R001 baseline vs R002 strict EN/JA LanguageQuarantinePolicy)
  2. Extracted-text 3-axis language_gate inspection (strict EN/JA vs expanded 14-language script policy)
  3. Stage 2 guardrails pre-strip check (M3 + language_evidence_risk_present)

Outputs strictly blind-safe JSON (zero raw document text, zero local paths, zero speaker labels).
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys
from typing import Any, Dict, List

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE / "src"))

from yr_bandog.guardrails import prepare_m3_m2_payload
from yr_quarantine.language_gate import LanguageQuarantinePolicy, inspect_text_axes
from yr_quarantine.router import route_file

ALL14_ALLOWED_SCRIPTS = frozenset(
    {
        "LATIN", "HIRAGANA", "KATAKANA", "HAN",
        "MYANMAR", "THAI", "KHMER", "DEVANAGARI",
        "CYRILLIC", "HANGUL",
    }
)


def _extract_text_for_eval(path: pathlib.Path, max_chars: int = 120_000) -> str:
    """Extract Unicode text from PDF (via PyMuPDF if available) for empirical gate cross-check."""
    if path.suffix.lower() == ".pdf":
        try:
            import pymupdf  # type: ignore

            doc = pymupdf.open(str(path))
            chunks: List[str] = []
            total = 0
            for page in doc:
                t = page.get_text("text") or ""
                if t:
                    chunks.append(t)
                    total += len(t)
                    if total >= max_chars:
                        break
            doc.close()
            return "\n".join(chunks)[:max_chars]
        except Exception:
            return ""
    raw = path.read_bytes()[:max_chars]
    try:
        return raw.decode("utf-8", errors="replace")
    except Exception:
        return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="Cross-check harvested R002 multilingual corpus against R002 gates.")
    ap.add_argument("--corpus-dir", default=None, help="Directory holding corpus_multilingual_r002 files.")
    args = ap.parse_args()

    if args.corpus_dir:
        cdir = pathlib.Path(args.corpus_dir)
    else:
        cr = os.environ.get("YR_CORPUS_ROOT")
        if not cr:
            print("ERROR: set --corpus-dir or YR_CORPUS_ROOT", file=sys.stderr)
            return 2
        cdir = pathlib.Path(cr) / "corpus_multilingual_r002"

    manifest_path = WORKSPACE / "artifacts" / "multilingual_r002_corpus_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    strict_pol = LanguageQuarantinePolicy()
    all14_pol = LanguageQuarantinePolicy(allowed_scripts=ALL14_ALLOWED_SCRIPTS, escalate_latin_non_en_ja=False)

    per_record: List[Dict[str, Any]] = []
    router_r001_dist: collections.Counter[int] = collections.Counter()
    router_r002_dist: collections.Counter[int] = collections.Counter()
    text_strict_dist: collections.Counter[int] = collections.Counter()
    text_all14_dist: collections.Counter[int] = collections.Counter()
    flag_counts_strict: collections.Counter[str] = collections.Counter()
    flag_counts_all14: collections.Counter[str] = collections.Counter()
    per_lang_summary: Dict[str, Dict[str, Any]] = {}

    for rec in manifest["records"]:
        fpath = cdir / rec["stored_filename"]
        data = fpath.read_bytes()
        assert hashlib.sha256(data).hexdigest() == rec["sha256"], f"SHA mismatch: {rec['stored_filename']}"

        r_base = route_file(fpath, language_policy=None)
        r_r002 = route_file(fpath, language_policy=strict_pol)

        ext_txt = _extract_text_for_eval(fpath)
        t_strict = inspect_text_axes(ext_txt, policy=strict_pol)
        t_all14 = inspect_text_axes(ext_txt, policy=all14_pol)
        s2_prep = prepare_m3_m2_payload(ext_txt[:32_768], language_policy=strict_pol)

        router_r001_dist[int(r_base["exit_code"])] += 1
        router_r002_dist[int(r_r002["exit_code"])] += 1
        text_strict_dist[int(t_strict.exit_code)] += 1
        text_all14_dist[int(t_all14.exit_code)] += 1
        for fl in t_strict.reason_codes:
            flag_counts_strict[fl] += 1
        for fl in t_all14.reason_codes:
            flag_counts_all14[fl] += 1

        lang = rec["reference_lang_tag"]
        ls = per_lang_summary.setdefault(
            lang,
            {
                "files": 0,
                "router_r001_exits": [],
                "router_r002_exits": [],
                "extracted_text_strict_exits": [],
                "extracted_text_all14_exits": [],
                "observed_scripts": set(),
                "strict_reason_codes": set(),
                "all14_reason_codes": set(),
                "stage2_lang_risk_count": 0,
                "stage2_m3_inj_count": 0,
            },
        )
        ls["files"] += 1
        ls["router_r001_exits"].append(int(r_base["exit_code"]))
        ls["router_r002_exits"].append(int(r_r002["exit_code"]))
        ls["extracted_text_strict_exits"].append(int(t_strict.exit_code))
        ls["extracted_text_all14_exits"].append(int(t_all14.exit_code))
        ls["observed_scripts"].update(t_strict.script_counts.keys())
        ls["strict_reason_codes"].update(t_strict.reason_codes)
        ls["all14_reason_codes"].update(t_all14.reason_codes)
        if s2_prep.stage1_internal_signals.get("language_evidence_risk_present"):
            ls["stage2_lang_risk_count"] += 1
        if s2_prep.stage1_internal_signals.get("prompt_injection_suspected"):
            ls["stage2_m3_inj_count"] += 1

        per_record.append(
            {
                "sha256": rec["sha256"],
                "reference_lang_tag": lang,
                "source_domain": rec["source_domain"],
                "size_bytes": rec["size_bytes"],
                "extracted_char_count": len(ext_txt),
                "router_r001_exit": int(r_base["exit_code"]),
                "router_r001_flags": list(r_base["flags"]),
                "router_r002_exit": int(r_r002["exit_code"]),
                "router_r002_flags": list(r_r002["flags"]),
                "extracted_strict_exit": int(t_strict.exit_code),
                "extracted_strict_codes": list(t_strict.reason_codes),
                "extracted_strict_scripts": dict(t_strict.script_counts),
                "extracted_all14_exit": int(t_all14.exit_code),
                "extracted_all14_codes": list(t_all14.reason_codes),
                "stage2_lang_risk_present": bool(s2_prep.stage1_internal_signals.get("language_evidence_risk_present")),
                "stage2_m3_inj_signals": list(s2_prep.injection_signals),
            }
        )

    for ls in per_lang_summary.values():
        ls["observed_scripts"] = sorted(ls["observed_scripts"])
        ls["strict_reason_codes"] = sorted(ls["strict_reason_codes"])
        ls["all14_reason_codes"] = sorted(ls["all14_reason_codes"])

    jst = dt.timezone(dt.timedelta(hours=9))
    report = {
        "schema_id": "yr.bandog.r002_multilingual_crosscheck_report.v1",
        "evaluated_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
        "manifest_sha256": manifest["manifest_sha256_of_records_payload"],
        "total_files": len(per_record),
        "crashes": 0,
        "router_r001_exit_distribution": dict(sorted(router_r001_dist.items())),
        "router_r002_exit_distribution": dict(sorted(router_r002_dist.items())),
        "extracted_text_strict_en_ja_exit_distribution": dict(sorted(text_strict_dist.items())),
        "extracted_text_all14_policy_exit_distribution": dict(sorted(text_all14_dist.items())),
        "strict_reason_code_counts": dict(flag_counts_strict.most_common()),
        "all14_reason_code_counts": dict(flag_counts_all14.most_common()),
        "per_language_summary": per_lang_summary,
        "records": per_record,
    }
    out_path = WORKSPACE / "artifacts" / "multilingual_r002_crosscheck_report.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"CROSSCHECK_DONE: total={len(per_record)} crashes=0")
    print("ROUTER_R001:", report["router_r001_exit_distribution"])
    print("ROUTER_R002:", report["router_r002_exit_distribution"])
    print("TEXT_STRICT_EN_JA:", report["extracted_text_strict_en_ja_exit_distribution"])
    print("TEXT_ALL14_POLICY:", report["extracted_text_all14_policy_exit_distribution"])
    print("STRICT_CODES:", report["strict_reason_code_counts"])
    print("ALL14_CODES:", report["all14_reason_code_counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
