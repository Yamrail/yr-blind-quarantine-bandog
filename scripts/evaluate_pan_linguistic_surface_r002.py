#!/usr/bin/env python3
"""
YamRail Blind Quarantine — R002 Pan-Linguistic Surface Cross-Gate Evaluator (v0.4)
Evaluates BOTH:
  - Group A: Pan-Surface Native / Non-Japan Official PDFs (corpus_multilingual_r002_pan_surface)
  - Group B: Japan-Origin 14-Language Official PDFs (corpus_multilingual_r002)
across router, pdf_gate, and language_gate (strict EN/JA vs expanded pan-script policy),
comparing PDF generator metadata (/Producer), exit-code distributions, FP patterns,
RTL/Bidi/Zawgyi/homoglyph boundary cases, and native vs Japan-origin behavioral diffs.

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

from yr_quarantine.language_gate import LanguageQuarantinePolicy, inspect_text_axes
from yr_quarantine.pdf_gate import analyze_pdf
from yr_quarantine.router import route_file

EXPANDED_PAN_SCRIPTS = frozenset(
    {
        "LATIN", "HIRAGANA", "KATAKANA", "HAN",
        "MYANMAR", "THAI", "KHMER", "DEVANAGARI",
        "CYRILLIC", "HANGUL", "ARABIC", "GREEK", "LAO", "TIBETAN",
    }
)


def _extract_pdf_text_and_producer(path: pathlib.Path, max_chars: int = 120_000) -> tuple[str, str]:
    try:
        import pymupdf  # type: ignore

        doc = pymupdf.open(str(path))
        meta = doc.metadata or {}
        producer = (meta.get("producer") or meta.get("creator") or "unknown")[:80]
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
        return "\n".join(chunks)[:max_chars], producer
    except Exception:
        return "", "unknown"


def eval_group(records: List[Dict[str, Any]], base_dir: pathlib.Path, group_label: str) -> Dict[str, Any]:
    strict_pol = LanguageQuarantinePolicy()
    pan_pol = LanguageQuarantinePolicy(allowed_scripts=EXPANDED_PAN_SCRIPTS, escalate_latin_non_en_ja=False)

    r001_dist: collections.Counter[int] = collections.Counter()
    r002_router_dist: collections.Counter[int] = collections.Counter()
    txt_strict_dist: collections.Counter[int] = collections.Counter()
    txt_pan_dist: collections.Counter[int] = collections.Counter()
    pdf_flags_r001: collections.Counter[str] = collections.Counter()
    txt_strict_codes: collections.Counter[str] = collections.Counter()
    txt_pan_codes: collections.Counter[str] = collections.Counter()
    producers: collections.Counter[str] = collections.Counter()
    by_lang: Dict[str, Dict[str, Any]] = {}
    items: List[Dict[str, Any]] = []

    for rec in records:
        fpath = base_dir / rec["stored_filename"]
        data = fpath.read_bytes()
        assert hashlib.sha256(data).hexdigest() == rec["sha256"]

        lang = rec.get("lang_code") or rec.get("reference_lang_tag") or "unknown"
        r_base = route_file(fpath, language_policy=None)
        r_r002 = route_file(fpath, language_policy=strict_pol)
        p_base = analyze_pdf(data, language_policy=None)

        txt, producer = _extract_pdf_text_and_producer(fpath)
        t_strict = inspect_text_axes(txt, policy=strict_pol)
        t_pan = inspect_text_axes(txt, policy=pan_pol)

        r001_dist[int(r_base["exit_code"])] += 1
        r002_router_dist[int(r_r002["exit_code"])] += 1
        txt_strict_dist[int(t_strict.exit_code)] += 1
        txt_pan_dist[int(t_pan.exit_code)] += 1
        producers[producer] += 1
        for fl in p_base.flags:
            pdf_flags_r001[fl] += 1
        for fl in t_strict.reason_codes:
            txt_strict_codes[fl] += 1
        for fl in t_pan.reason_codes:
            txt_pan_codes[fl] += 1

        bl = by_lang.setdefault(
            lang,
            {
                "files": 0,
                "track_group": rec.get("track_group", "primary_14"),
                "r001_exits": [],
                "r002_router_exits": [],
                "txt_strict_exits": [],
                "txt_pan_exits": [],
                "pdf_r001_flags": set(),
                "txt_strict_codes": set(),
                "txt_pan_codes": set(),
                "scripts": set(),
                "producers": set(),
            },
        )
        bl["files"] += 1
        bl["r001_exits"].append(int(r_base["exit_code"]))
        bl["r002_router_exits"].append(int(r_r002["exit_code"]))
        bl["txt_strict_exits"].append(int(t_strict.exit_code))
        bl["txt_pan_exits"].append(int(t_pan.exit_code))
        bl["pdf_r001_flags"].update(p_base.flags)
        bl["txt_strict_codes"].update(t_strict.reason_codes)
        bl["txt_pan_codes"].update(t_pan.reason_codes)
        bl["scripts"].update(t_strict.script_counts.keys())
        bl["producers"].add(producer)

        items.append(
            {
                "sha256": rec["sha256"],
                "lang_code": lang,
                "track_group": rec.get("track_group", "primary_14"),
                "origin_type": rec.get("origin_type", group_label),
                "source_domain": rec.get("source_domain", ""),
                "size_bytes": rec["size_bytes"],
                "producer": producer,
                "r001_exit": int(r_base["exit_code"]),
                "r001_flags": list(p_base.flags),
                "r002_router_exit": int(r_r002["exit_code"]),
                "txt_strict_exit": int(t_strict.exit_code),
                "txt_strict_codes": list(t_strict.reason_codes),
                "txt_pan_exit": int(t_pan.exit_code),
                "txt_pan_codes": list(t_pan.reason_codes),
                "scripts": dict(t_strict.script_counts),
            }
        )

    for bl in by_lang.values():
        for k in ("pdf_r001_flags", "txt_strict_codes", "txt_pan_codes", "scripts", "producers"):
            bl[k] = sorted(bl[k])

    return {
        "group_label": group_label,
        "total_files": len(items),
        "r001_exit_distribution": dict(sorted(r001_dist.items())),
        "r002_router_exit_distribution": dict(sorted(r002_router_dist.items())),
        "txt_strict_en_ja_exit_distribution": dict(sorted(txt_strict_dist.items())),
        "txt_expanded_pan_exit_distribution": dict(sorted(txt_pan_dist.items())),
        "pdf_r001_flag_counts": dict(pdf_flags_r001.most_common()),
        "txt_strict_code_counts": dict(txt_strict_codes.most_common()),
        "txt_pan_code_counts": dict(txt_pan_codes.most_common()),
        "top_producers": dict(producers.most_common(12)),
        "by_language": by_lang,
        "records": items,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Evaluate pan-linguistic surface vs Japan-origin 14-language corpus.")
    ap.add_argument("--archive-root", default=None)
    args = ap.parse_args()

    root = pathlib.Path(args.archive_root or os.environ.get("YR_CORPUS_ROOT") or "")
    if not root.exists():
        print("ERROR: set --archive-root or YR_CORPUS_ROOT", file=sys.stderr)
        return 2

    pan_jsonl = WORKSPACE / "artifacts" / "pan_linguistic_r002_manifest.jsonl"
    pan_recs = [json.loads(ln) for ln in pan_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()]
    jp_manifest = json.loads((WORKSPACE / "artifacts" / "multilingual_r002_corpus_manifest.json").read_text(encoding="utf-8"))

    pan_eval = eval_group(pan_recs, root / "corpus_multilingual_r002_pan_surface", "pan_surface_non_jp")
    jp_eval = eval_group(jp_manifest["records"], root / "corpus_multilingual_r002", "japan_origin_14lang")

    # Compute direct language-by-language behavioral diff for shared languages
    shared_langs = sorted(set(pan_eval["by_language"].keys()) & set(jp_eval["by_language"].keys()))
    native_vs_jp_diff = {}
    for lang in shared_langs:
        p = pan_eval["by_language"][lang]
        j = jp_eval["by_language"][lang]
        native_vs_jp_diff[lang] = {
            "pan_r001_exits": p["r001_exits"],
            "jp_r001_exits": j["r001_exits"],
            "pan_txt_strict_exits": p["txt_strict_exits"],
            "jp_txt_strict_exits": j["txt_strict_exits"],
            "pan_txt_pan_exits": p["txt_pan_exits"],
            "jp_txt_pan_exits": j["txt_pan_exits"],
            "pan_r001_flags": p["pdf_r001_flags"],
            "jp_r001_flags": j["pdf_r001_flags"],
            "pan_txt_pan_codes": p["txt_pan_codes"],
            "jp_txt_pan_codes": j["txt_pan_codes"],
        }

    jst = dt.timezone(dt.timedelta(hours=9))
    out = {
        "schema_id": "yr.bandog.r002_pan_linguistic_surface_eval_report.v1",
        "evaluated_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
        "total_corpus_files_combined": pan_eval["total_files"] + jp_eval["total_files"],
        "distinct_languages_combined": sorted(set(pan_eval["by_language"].keys()) | set(jp_eval["by_language"].keys())),
        "pan_surface_evaluation": pan_eval,
        "japan_origin_14lang_control": jp_eval,
        "native_vs_japan_origin_diff": native_vs_jp_diff,
    }
    out_path = WORKSPACE / "artifacts" / "pan_linguistic_r002_eval_report.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"PAN_EVAL_DONE: combined_files={out['total_corpus_files_combined']} distinct_langs={len(out['distinct_languages_combined'])}")
    print("PAN_SURFACE r001:", pan_eval["r001_exit_distribution"], "r002_router:", pan_eval["r002_router_exit_distribution"], "txt_strict:", pan_eval["txt_strict_en_ja_exit_distribution"], "txt_pan:", pan_eval["txt_expanded_pan_exit_distribution"])
    print("PAN_SURFACE pdf_r001_flags:", pan_eval["pdf_r001_flag_counts"])
    print("PAN_SURFACE txt_pan_codes:", pan_eval["txt_pan_code_counts"])
    print("JP_CONTROL  r001:", jp_eval["r001_exit_distribution"], "r002_router:", jp_eval["r002_router_exit_distribution"], "txt_strict:", jp_eval["txt_strict_en_ja_exit_distribution"], "txt_pan:", jp_eval["txt_expanded_pan_exit_distribution"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
