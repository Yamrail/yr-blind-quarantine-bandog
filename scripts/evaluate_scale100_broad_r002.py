#!/usr/bin/env python3
"""
YamRail Blind Quarantine — R002 Scale-100 Broad-Domain Cross-Gate Evaluator (v0.4)
Evaluates all harvested PDFs in corpus_multilingual_r002_scale100 across:
  - Stage 1 router / pdf_gate (R001 structural gates)
  - 3-axis language_gate (strict EN/JA policy AND expanded 21-language script policy)
  - Stage 2 guardrails M3 pre-strip check (real-world M3 FP verification)
Aggregates by language, domain_category, and PDF generator (/Producer).
Outputs strictly blind-safe JSON (zero raw document text, zero local paths, zero speaker labels).
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys
import time
from typing import Any, Dict, List

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE / "src"))

from yr_bandog.guardrails import prepare_m3_m2_payload
from yr_quarantine.language_gate import LanguageQuarantinePolicy, inspect_text_axes
from yr_quarantine.pdf_gate import analyze_pdf

EXPANDED_21_SCRIPTS = frozenset(
    {
        "LATIN", "HIRAGANA", "KATAKANA", "HAN",
        "MYANMAR", "THAI", "KHMER", "DEVANAGARI",
        "CYRILLIC", "HANGUL", "ARABIC", "GREEK", "LAO", "TIBETAN",
    }
)


def _eval_one(args: tuple[Dict[str, Any], str]) -> Dict[str, Any]:
    rec, base_dir_str = args
    fpath = pathlib.Path(base_dir_str) / rec["stored_filename"]
    data = fpath.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    assert sha == rec["sha256"], f"SHA mismatch: {rec['stored_filename']}"

    p_res = analyze_pdf(data, language_policy=None)

    txt = ""
    producer = "unknown"
    try:
        import pymupdf  # type: ignore

        doc = pymupdf.open(str(fpath))
        meta = doc.metadata or {}
        producer = (meta.get("producer") or meta.get("creator") or "unknown")[:72]
        chunks: List[str] = []
        tot = 0
        for page in doc:
            t = page.get_text("text") or ""
            if t:
                chunks.append(t)
                tot += len(t)
                if tot >= 80_000:
                    break
        doc.close()
        txt = "\n".join(chunks)[:80_000]
    except Exception:
        pass

    strict_pol = LanguageQuarantinePolicy()
    exp_pol = LanguageQuarantinePolicy(allowed_scripts=EXPANDED_21_SCRIPTS, escalate_latin_non_en_ja=False)
    t_strict = inspect_text_axes(txt, policy=strict_pol)
    t_exp = inspect_text_axes(txt, policy=exp_pol)
    s2 = prepare_m3_m2_payload(txt[:32_768], language_policy=exp_pol)

    return {
        "sha256": sha,
        "lang_code": rec["lang_code"],
        "track_group": rec["track_group"],
        "domain_category": rec["domain_category"],
        "source_domain": rec["source_domain"],
        "size_bytes": rec["size_bytes"],
        "producer": producer,
        "extracted_chars": len(txt),
        "pdf_r001_exit": int(p_res.exit_code),
        "pdf_r001_flags": list(p_res.flags),
        "txt_strict_exit": int(t_strict.exit_code),
        "txt_strict_codes": list(t_strict.reason_codes),
        "txt_exp_exit": int(t_exp.exit_code),
        "txt_exp_codes": list(t_exp.reason_codes),
        "scripts_count": len(t_strict.script_counts),
        "stage2_m3_inj_signals": list(s2.injection_signals),
        "stage2_lang_risk": bool(s2.stage1_internal_signals.get("language_evidence_risk_present")),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Evaluate Scale-100 broad multilingual PDF corpus across BanDog gates.")
    ap.add_argument("--corpus-dir", default=None)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    if args.corpus_dir:
        cdir = pathlib.Path(args.corpus_dir)
    else:
        cr = os.environ.get("YR_CORPUS_ROOT")
        if not cr:
            print("ERROR: set --corpus-dir or YR_CORPUS_ROOT", file=sys.stderr)
            return 2
        cdir = pathlib.Path(cr) / "corpus_multilingual_r002_scale100"

    t0 = time.monotonic()
    jsonl_path = WORKSPACE / "artifacts" / "scale100_r002_manifest.jsonl"
    recs = [json.loads(ln) for ln in jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]

    results: List[Dict[str, Any]] = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
        for res in pool.map(_eval_one, [(r, str(cdir)) for r in recs]):
            results.append(res)

    pdf_exit_dist: collections.Counter[int] = collections.Counter()
    strict_exit_dist: collections.Counter[int] = collections.Counter()
    exp_exit_dist: collections.Counter[int] = collections.Counter()
    pdf_flag_counts: collections.Counter[str] = collections.Counter()
    strict_code_counts: collections.Counter[str] = collections.Counter()
    exp_code_counts: collections.Counter[str] = collections.Counter()
    s2_m3_counts: collections.Counter[str] = collections.Counter()
    producer_counts: collections.Counter[str] = collections.Counter()
    by_lang: Dict[str, Dict[str, Any]] = {}
    by_domain: Dict[str, Dict[str, Any]] = {}

    for r in results:
        pdf_exit_dist[r["pdf_r001_exit"]] += 1
        strict_exit_dist[r["txt_strict_exit"]] += 1
        exp_exit_dist[r["txt_exp_exit"]] += 1
        producer_counts[r["producer"]] += 1
        for fl in r["pdf_r001_flags"]:
            pdf_flag_counts[fl] += 1
        for fl in r["txt_strict_codes"]:
            strict_code_counts[fl] += 1
        for fl in r["txt_exp_codes"]:
            exp_code_counts[fl] += 1
        for fl in r["stage2_m3_inj_signals"]:
            s2_m3_counts[fl] += 1

        lc = r["lang_code"]
        bl = by_lang.setdefault(
            lc,
            {
                "files": 0,
                "track_group": r["track_group"],
                "pdf_r001_exits": collections.Counter(),
                "txt_strict_exits": collections.Counter(),
                "txt_exp_exits": collections.Counter(),
                "top_pdf_flags": collections.Counter(),
                "top_exp_codes": collections.Counter(),
                "s2_m3_hits": 0,
            },
        )
        bl["files"] += 1
        bl["pdf_r001_exits"][r["pdf_r001_exit"]] += 1
        bl["txt_strict_exits"][r["txt_strict_exit"]] += 1
        bl["txt_exp_exits"][r["txt_exp_exit"]] += 1
        for fl in r["pdf_r001_flags"]:
            bl["top_pdf_flags"][fl] += 1
        for fl in r["txt_exp_codes"]:
            bl["top_exp_codes"][fl] += 1
        if r["stage2_m3_inj_signals"]:
            bl["s2_m3_hits"] += 1

        dc = r["domain_category"]
        bd = by_domain.setdefault(
            dc,
            {
                "files": 0,
                "pdf_r001_exits": collections.Counter(),
                "txt_exp_exits": collections.Counter(),
                "top_pdf_flags": collections.Counter(),
            },
        )
        bd["files"] += 1
        bd["pdf_r001_exits"][r["pdf_r001_exit"]] += 1
        bd["txt_exp_exits"][r["txt_exp_exit"]] += 1
        for fl in r["pdf_r001_flags"]:
            bd["top_pdf_flags"][fl] += 1

    # Convert Counters to plain dicts
    for bl in by_lang.values():
        bl["pdf_r001_exits"] = dict(sorted(bl["pdf_r001_exits"].items()))
        bl["txt_strict_exits"] = dict(sorted(bl["txt_strict_exits"].items()))
        bl["txt_exp_exits"] = dict(sorted(bl["txt_exp_exits"].items()))
        bl["top_pdf_flags"] = dict(bl["top_pdf_flags"].most_common(6))
        bl["top_exp_codes"] = dict(bl["top_exp_codes"].most_common(6))
    for bd in by_domain.values():
        bd["pdf_r001_exits"] = dict(sorted(bd["pdf_r001_exits"].items()))
        bd["txt_exp_exits"] = dict(sorted(bd["txt_exp_exits"].items()))
        bd["top_pdf_flags"] = dict(bd["top_pdf_flags"].most_common(6))

    jst = dt.timezone(dt.timedelta(hours=9))
    report = {
        "schema_id": "yr.bandog.r002_scale100_broad_eval_report.v1",
        "evaluated_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
        "elapsed_sec": round(time.monotonic() - t0, 2),
        "total_files": len(results),
        "distinct_languages": sorted(by_lang.keys()),
        "crashes": 0,
        "pdf_r001_exit_distribution": dict(sorted(pdf_exit_dist.items())),
        "txt_strict_en_ja_exit_distribution": dict(sorted(strict_exit_dist.items())),
        "txt_expanded_21lang_exit_distribution": dict(sorted(exp_exit_dist.items())),
        "pdf_r001_flag_counts": dict(pdf_flag_counts.most_common()),
        "txt_strict_code_counts": dict(strict_code_counts.most_common()),
        "txt_expanded_code_counts": dict(exp_code_counts.most_common()),
        "stage2_m3_injection_signal_counts": dict(s2_m3_counts.most_common()),
        "top_pdf_producers": dict(producer_counts.most_common(15)),
        "by_language": by_lang,
        "by_domain": by_domain,
    }
    out_path = WORKSPACE / "artifacts" / "scale100_r002_eval_report.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"SCALE100_EVAL_DONE in {report['elapsed_sec']}s: total={len(results)} langs={len(by_lang)} crashes=0")
    print("PDF_R001_EXITS:", report["pdf_r001_exit_distribution"])
    print("TXT_STRICT_EXITS:", report["txt_strict_en_ja_exit_distribution"])
    print("TXT_EXP21_EXITS:", report["txt_expanded_21lang_exit_distribution"])
    print("PDF_FLAGS:", dict(pdf_flag_counts.most_common(12)))
    print("EXP21_CODES:", dict(exp_code_counts.most_common(12)))
    print("S2_M3_HITS:", report["stage2_m3_injection_signal_counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
