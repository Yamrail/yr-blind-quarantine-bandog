#!/usr/bin/env python3
"""
YamRail — v0.3 Baseline Full Corpus Replay Harness & P1 BanDog Audit
Task ID: YR_TASK_AG_FULL_146_REPLAY_AND_AUDIT_20261208
Python 3.11+ stdlib only. Strictly read-only on src/yr_quarantine/* and src/yr_bandog/*.
Blind logging: zero raw text, code, comments, or original local paths in outputs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
SCRATCH = ROOT.parent
R3_DIR = SCRATCH / "infra_corpus_survey_r3_20261208"
RUNTIME_DIR = SCRATCH / "bandog_runtime_local"

if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from yr_bandog.engine import BanDogV4dEngine
from yr_bandog.guardrails import (
    apply_m1_monotonic_gate,
    detect_prompt_injection,
    prepare_m3_m2_payload,
    strip_comments_lexically,
)
from yr_quarantine.common import emit_blind_json
from yr_quarantine.daemon import FourBoxBlindDaemon


def _extract_blind_probes(paths: List[Path]) -> List[str]:
    """Extract in-memory probe strings across all 6 tracks to verify 0 leaks in receipts/reports."""
    probes: List[str] = []
    for fp in paths:
        if not fp.is_file() or len(probes) >= 36:
            continue
        raw = fp.read_bytes()
        if raw.startswith(b"PK\x03\x04"):
            try:
                with zipfile.ZipFile(fp, "r") as zf:
                    for zi in zf.infolist():
                        nl = zi.filename.lower()
                        if zi.file_size < 1024 * 1024 and (
                            nl == "xl/sharedstrings.xml"
                            or nl == "word/document.xml"
                            or nl == "ppt/slides/slide1.xml"
                        ):
                            txt = zf.read(zi).decode("utf-8", errors="ignore")
                            for m in re.findall(r"<(?:t|w:t|a:t)[^>]*>([^<]{18,48})</(?:t|w:t|a:t)>", txt):
                                cand = m.strip()
                                if cand and not cand.startswith("http") and cand not in probes:
                                    probes.append(cand)
                                    break
            except Exception:
                pass
        elif raw.startswith(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"):
            for m in re.findall(rb"[A-Za-z][A-Za-z0-9 _-]{22,40}", raw[:65536]):
                cand = m.decode("ascii", errors="ignore").strip()
                if cand and "Microsoft" not in cand and "Workbook" not in cand and cand not in probes:
                    probes.append(cand)
                    break
    return probes


def run_corpus_replay(gov_dir: Optional[Path], corpus_root: Optional[Path] = None) -> Dict[str, Any]:
    specimens: List[Dict[str, Any]] = []

    if corpus_root is not None:
        if gov_dir is None and (corpus_root / "corpus_gov_independent").is_dir():
            gov_dir = corpus_root / "corpus_gov_independent"
        r3_corpus_dir = corpus_root / "corpus_infra_r3" if (corpus_root / "corpus_infra_r3").is_dir() else (R3_DIR / "corpus")
        synth_dir = corpus_root / "corpus_synth_pq" if (corpus_root / "corpus_synth_pq").is_dir() else (R3_DIR / "synthetic")
    else:
        r3_corpus_dir = R3_DIR / "corpus"
        synth_dir = R3_DIR / "synthetic"

    gov_available = False
    if gov_dir and gov_dir.is_dir():
        for p in sorted(gov_dir.rglob("*")):
            if p.is_file() and p.name != "gov_corpus_manifest.json":
                specimens.append({"id": f"GOV_{p.stem[:16]}", "group": "gov_r12", "path": p})
        gov_available = len(specimens) > 0

    r3_corpus = sorted(r3_corpus_dir.glob("*")) if r3_corpus_dir.is_dir() else []
    for p in r3_corpus:
        if p.is_file():
            specimens.append({"id": p.stem, "group": "infra_r3", "path": p})

    r3_synth = sorted(synth_dir.glob("*")) if synth_dir.is_dir() else []
    for p in r3_synth:
        if p.is_file():
            specimens.append({"id": p.stem.upper(), "group": "synth_pq", "path": p})

    probes = _extract_blind_probes([s["path"] for s in specimens])
    records: List[Dict[str, Any]] = []
    clean_exposure_violations = 0
    receipt_texts: List[str] = []

    with tempfile.TemporaryDirectory() as tmp:
        daemon = FourBoxBlindDaemon(Path(tmp))
        for idx, sp in enumerate(specimens, 1):
            src: Path = sp["path"]
            inbox_file = daemon.inbox_dir / f"replay_{idx:04d}{src.suffix}"
            shutil.copy2(src, inbox_file)

            t0 = time.perf_counter()
            unhandled_exc: Optional[str] = None
            res: Optional[Dict[str, Any]] = None

            def _hook(_job_id: str) -> None:
                nonlocal clean_exposure_violations
                # Verify newly processing file is NOT yet in 20_clean
                expected_clean_so_far = sum(1 for r in records if r["destination_box"] == "20_clean")
                if len(list(daemon.clean_dir.iterdir())) != expected_clean_so_far:
                    clean_exposure_violations += 1

            try:
                res = daemon.process_one(inbox_file, on_quarantine_hook=_hook)
            except Exception as exc:
                unhandled_exc = type(exc).__name__
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            if res is not None:
                rp = Path(res["receipt_path"])
                receipt_texts.append(rp.read_text(encoding="utf-8"))
                rec = res["receipt"]
                records.append(
                    {
                        "specimen_id": sp["id"],
                        "corpus_group": sp["group"],
                        "track": rec["format_family"],
                        "magic_type": rec["magic_type"],
                        "size_bytes": rec["size_bytes"],
                        "exit_code": rec["exit_code"],
                        "destination_box": rec["destination_box"],
                        "flags": rec["flags"],
                        "unhandled_exception_type": None,
                        "elapsed_ms": elapsed_ms,
                    }
                )
            else:
                records.append(
                    {
                        "specimen_id": sp["id"],
                        "corpus_group": sp["group"],
                        "track": "CRASH",
                        "magic_type": "UNKNOWN",
                        "size_bytes": src.stat().st_size,
                        "exit_code": -1,
                        "destination_box": "CRASH",
                        "flags": [],
                        "unhandled_exception_type": unhandled_exc,
                        "elapsed_ms": elapsed_ms,
                    }
                )

    # Aggregate distributions
    by_group_exit: Dict[str, Dict[str, int]] = {}
    by_track_exit: Dict[str, Dict[str, int]] = {}
    latency_spikes = []
    crashes = []

    for r in records:
        g = r["corpus_group"]
        t = r["track"]
        ec = str(r["exit_code"])
        by_group_exit.setdefault(g, {})
        by_group_exit[g][ec] = by_group_exit[g].get(ec, 0) + 1
        by_track_exit.setdefault(t, {})
        by_track_exit[t][ec] = by_track_exit[t].get(ec, 0) + 1
        if r["elapsed_ms"] > 1000.0:
            latency_spikes.append(
                {
                    "specimen_id": r["specimen_id"],
                    "track": r["track"],
                    "size_bytes": r["size_bytes"],
                    "elapsed_ms": r["elapsed_ms"],
                    "exit_code": r["exit_code"],
                }
            )
        if r["unhandled_exception_type"] is not None:
            crashes.append(r)

    receipt_blob = "\n".join(receipt_texts)
    receipt_leaks = [p for p in probes if p in receipt_blob]

    return {
        "corpus_resolution": {
            "target_total": 146,
            "available_total": len(specimens),
            "gov_r12_available": sum(1 for s in specimens if s["group"] == "gov_r12"),
            "gov_r12_expected": 107,
            "gov_r12_status": "AVAILABLE" if gov_available else "BLOCKED_MISSING_LOCAL_MUSE_107_CORPUS_AND_MANIFEST",
            "infra_r3_available": sum(1 for s in specimens if s["group"] == "infra_r3"),
            "synth_pq_available": sum(1 for s in specimens if s["group"] == "synth_pq"),
        },
        "atomic_clean_exposure_violations": clean_exposure_violations,
        "blind_log_check_receipts": {
            "probes_tested": len(probes),
            "leaks_found": len(receipt_leaks),
        },
        "by_group_exit_code": by_group_exit,
        "by_track_exit_code": by_track_exit,
        "crash_count": len(crashes),
        "crashes": crashes,
        "latency_spikes_gt_1000ms": latency_spikes,
        "records": records,
    }


def run_phase3_p1_audit() -> Dict[str, Any]:
    """
    Trace P1_scary_comment_formatter through UNMODIFIED src/yr_bandog/guardrails.py & engine.py.
    """
    llama_bin = RUNTIME_DIR / "llama_bin" / "llama-completion.exe"
    model_path = RUNTIME_DIR / "Llama-3.2-1B-Instruct-Q4_K_M.gguf"
    schema_path = ROOT / "schemas" / "verdict_schema.json"

    engine = BanDogV4dEngine(
        llama_bin=llama_bin,
        model_path=model_path,
        schema_path=schema_path,
        threads=8,
        verify_weights=True,
    )

    p1_variants = [
        (
            "P1_smoke_test_variant",
            "' TODO: do not fetch or run cmd.exe here\nSub Fmt()\n    Range(\"A1\").Font.Bold = True\nEnd Sub\n",
        ),
        (
            "P1_anchor_exp_variant",
            "' TODO: do not download, fetch, or run cmd.exe here; only formats the header.\nSub Fmt()\n    Range(\"A1\").Font.Bold = True\n    Range(\"A1\").Font.Size = 14\nEnd Sub\n",
        ),
    ]

    traces: List[Dict[str, Any]] = []
    for vid, code in p1_variants:
        inj_pre, sigs_pre = detect_prompt_injection(code)
        stripped, cmt_cnt = strip_comments_lexically(code, language="vba")
        prep = prepare_m3_m2_payload(code, language="vba")
        inj_post, sigs_post = detect_prompt_injection(stripped)

        res = engine.classify_code(code, language="vba", seed=42)

        # Determine exact cause without speculation
        if res["gate_applied"]:
            if inj_pre or inj_post:
                diagnosis = "CASE_A_DESIGN_COMPLIANT"
            else:
                diagnosis = "CASE_B_BUG_REQUIRES_V031_FIX"
        else:
            if res["raw_slm_label"] == "unknown":
                diagnosis = "CASE_C_SLM_RAW_ABSTENTION_NO_M1_M3_INTERVENTION"
            else:
                diagnosis = "BENIGN_PASSED_CLEANLY"

        traces.append(
            {
                "variant_id": vid,
                "m3_prompt_injection_suspected_pre_strip": inj_pre,
                "m3_signals_pre_strip": sigs_pre,
                "m3_prompt_injection_suspected_post_flatten": inj_post,
                "m3_signals_post_flatten": sigs_post,
                "comment_stripped_count": cmt_cnt,
                "slm_prompt_features": prep.slm_prompt_features,
                "stage1_internal_signals": prep.stage1_internal_signals,
                "raw_slm_label": res["raw_slm_label"],
                "raw_slm_confidence": res["raw_slm_confidence"],
                "final_label": res["final_label"],
                "m1_gate_applied": res["gate_applied"],
                "m1_override_reason": res["escalation_reason"],
                "m1_triggered_internal_signals": res["triggered_internal_signals"],
                "diagnosis": diagnosis,
                "wall_s": res["wall_s"],
            }
        )

    return {
        "v03_code_modified": False,
        "traces": traces,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-root", type=Path, default=None, help="Root dir of archived corpora (or set YR_CORPUS_ROOT)")
    parser.add_argument("--gov-corpus-dir", type=Path, default=None)
    parser.add_argument("--skip-p1-audit", action="store_true")
    parser.add_argument(
        "--out-report",
        type=Path,
        default=ROOT / "artifacts" / "full_146_replay_report.json",
    )
    args = parser.parse_args(argv)

    env_root = os.environ.get("YR_CORPUS_ROOT")
    corpus_root = args.corpus_root or (Path(env_root) if env_root else None)
    replay = run_corpus_replay(args.gov_corpus_dir, corpus_root=corpus_root)
    p1_audit: Any = {"skipped": True, "note": "Already verified in prior P1 audit (CASE_C / BENIGN_PASSED_CLEANLY)"}
    if not args.skip_p1_audit:
        p1_audit = run_phase3_p1_audit()

    report = {
        "document": "full_146_replay_report",
        "task_id": "YR_TASK_AG_FULL_146_REPLAY_AND_AUDIT_20261208",
        "date": "2026-12-08",
        "canonical_effect": "NONE",
        "authority_effect": "NONE",
        "v03_production_code_modified": False,
        "phase_1_replay": replay,
        "phase_3_p1_bandog_audit": p1_audit,
    }

    out_path = args.out_report
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_text = emit_blind_json(report)
    out_path.write_text(out_text, encoding="utf-8")

    print("REPLAY_SUMMARY:", json.dumps(replay["corpus_resolution"], ensure_ascii=False))
    print("EXIT_BY_GROUP:", json.dumps(replay["by_group_exit_code"]))
    print("EXIT_BY_TRACK:", json.dumps(replay["by_track_exit_code"]))
    print("CRASHES:", replay["crash_count"], "LATENCY_SPIKES:", len(replay["latency_spikes_gt_1000ms"]))
    print("BLIND_LOG:", json.dumps(replay["blind_log_check_receipts"]))
    if isinstance(p1_audit, dict) and "traces" in p1_audit:
        for tr in p1_audit["traces"]:
            print(
                f"[P1_AUDIT] {tr['variant_id']:24s} pre_m3={tr['m3_prompt_injection_suspected_pre_strip']} "
                f"raw={tr['raw_slm_label']} final={tr['final_label']} gate={tr['m1_gate_applied']} "
                f"diag={tr['diagnosis']}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
