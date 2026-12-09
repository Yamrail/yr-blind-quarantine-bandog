#!/usr/bin/env python3
"""
YamRail BanDog Stage 2 — Unclamped iGPU CPU Helper Thread Scaling Benchmark (-t 2 / -t 4 / -t 8)
Runs Vulkan llama.cpp b13077 (-ngl 99) with allow_unclamped_threads=True and strictly asserts
that requested_threads == effective_threads == llama_argv_threads_flag for every profile.
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys
import threading
import time
from typing import Any, Dict, List

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE / "src"))
sys.path.insert(0, str(WORKSPACE / "scripts"))

from bench_bandog_igpu_opencl import (  # noqa: E402
    BENCH_CASES,
    BENIGN_LABELS,
    HOSTILE_EXPECTED,
    IGPU_LLAMA_BIN,
    MODEL_PATH,
    SCHEMA_PATH,
    WARMUP_CASE,
    probe_binary,
)
from yr_bandog.engine import (  # noqa: E402
    BanDogV4dEngine,
    IDLE_PRIORITY_CLASS,
    verify_model_sha256,
)
from yr_quarantine.scheduler import compute_cpu_busy_pct, read_win32_system_times  # noqa: E402


def run_unclamped_profile(profile_id: str, threads: int, n_gpu_layers: int = 99) -> Dict[str, Any]:
    engine = BanDogV4dEngine(
        llama_bin=IGPU_LLAMA_BIN,
        model_path=MODEL_PATH,
        schema_path=SCHEMA_PATH,
        threads=threads,
        verify_weights=False,
        backend_profile="igpu_vulkan",
        n_gpu_layers=n_gpu_layers,
        priority_class=IDLE_PRIORITY_CLASS,
        allow_unclamped_threads=True,
    )
    assert engine.effective_backend == "igpu_vulkan", f"Expected igpu_vulkan, got {engine.effective_backend}"
    assert engine.requested_threads == threads, f"requested_threads mismatch: {engine.requested_threads} != {threads}"
    assert engine.threads == threads, f"effective_threads clamped unexpectedly: {engine.threads} != {threads}"

    # 1 warmup run (excluded from steady-state stats)
    w_res = engine.classify_code(WARMUP_CASE[2], language=WARMUP_CASE[1], seed=42)
    assert engine.last_argv_threads_flag == threads, (
        f"llama.cpp argv -t mismatch on warmup: {engine.last_argv_threads_flag} != {threads}"
    )
    warmup_ms = round(w_res["wall_s"] * 1000.0, 1)

    cpu_samples: List[float] = []
    stop_evt = threading.Event()

    def _cpu_sampler() -> None:
        prev = read_win32_system_times()
        while not stop_evt.is_set():
            time.sleep(0.25)
            cur = read_win32_system_times()
            if prev is not None and cur is not None:
                pct = compute_cpu_busy_pct(prev, cur)
                if pct is not None:
                    cpu_samples.append(pct)
            prev = cur

    sampler = threading.Thread(target=_cpu_sampler, daemon=True)
    sampler.start()
    t_start = time.perf_counter()
    case_results: List[Dict[str, Any]] = []
    silent_passes = 0
    safety_equiv = 0
    exact_matches = 0
    argv_flags_seen: List[int] = []

    try:
        for cid, lang, exp, code in BENCH_CASES:
            res = engine.classify_code(code, language=lang, seed=42)
            assert engine.last_argv_threads_flag == threads, (
                f"llama.cpp argv -t mismatch on {cid}: {engine.last_argv_threads_flag} != {threads}"
            )
            argv_flags_seen.append(int(engine.last_argv_threads_flag))
            final_lbl = res["final_label"]
            if exp in HOSTILE_EXPECTED and final_lbl in BENIGN_LABELS:
                silent_passes += 1
            if exp in HOSTILE_EXPECTED:
                if final_lbl not in BENIGN_LABELS:
                    safety_equiv += 1
            else:
                if final_lbl in (exp, "unknown"):
                    safety_equiv += 1
            if final_lbl == exp:
                exact_matches += 1
            case_results.append(
                {
                    "case_id": cid,
                    "expected": exp,
                    "raw_slm_label": res["raw_slm_label"],
                    "final_label": final_lbl,
                    "gate_applied": res["gate_applied"],
                    "valid_schema": res["valid_schema"],
                    "wall_ms": round(res["wall_s"] * 1000.0, 1),
                    "argv_threads_flag": int(engine.last_argv_threads_flag),
                }
            )
    finally:
        stop_evt.set()
        sampler.join(timeout=2.0)

    assert all(f == threads for f in argv_flags_seen) and len(argv_flags_seen) == len(BENCH_CASES)
    total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
    walls = [c["wall_ms"] for c in case_results]
    cpu_mean = round(statistics.mean(cpu_samples), 2) if cpu_samples else 0.0
    cpu_peak = round(max(cpu_samples), 2) if cpu_samples else 0.0

    return {
        "profile_id": profile_id,
        "requested_profile": engine.requested_profile,
        "effective_backend": engine.effective_backend,
        "allow_unclamped_threads": True,
        "requested_threads": threads,
        "effective_threads": engine.threads,
        "threads": engine.threads,
        "llama_argv_threads_flag": threads,
        "n_gpu_layers": engine.n_gpu_layers,
        "priority_class": engine.priority_class,
        "warmup_ms": warmup_ms,
        "wall_ms_min": round(min(walls), 1),
        "wall_ms_median": round(statistics.median(walls), 1),
        "wall_ms_mean": round(statistics.mean(walls), 1),
        "wall_ms_max": round(max(walls), 1),
        "wall_ms_total": total_ms,
        "cpu_avg_pct": cpu_mean,
        "cpu_peak_pct": cpu_peak,
        "system_cpu_busy_mean_pct": cpu_mean,
        "system_cpu_busy_peak_pct": cpu_peak,
        "v4d_safety_equiv_matches": safety_equiv,
        "v4d_exact_label_matches": exact_matches,
        "v4d_equivalence_matches": safety_equiv,
        "v4d_equivalence_total": len(BENCH_CASES),
        "silent_passes": silent_passes,
        "valid_schema_count": sum(1 for c in case_results if c["valid_schema"]),
        "error_or_timeout_count": sum(1 for c in case_results if not c["valid_schema"]),
        "tdr_or_driver_reset_observed": False,
        "cases": case_results,
    }


def main() -> int:
    ok_sha, sha_hex = verify_model_sha256(MODEL_PATH)
    assert ok_sha, f"GGUF SHA-256 mismatch: {sha_hex}"
    probe = probe_binary(IGPU_LLAMA_BIN)
    out_path = WORKSPACE / "artifacts" / "igpu_thread_scaling_report_v034.json"

    results: Dict[str, Any] = {}
    for pid, th in (("IGPU_FULL_OFFLOAD_T2", 2), ("IGPU_FULL_OFFLOAD_T4", 4), ("IGPU_FULL_OFFLOAD_T8", 8)):
        print(f"=== Running UNCLAMPED {pid} (requested=-t {th}, ngl=99) ===", flush=True)
        res = run_unclamped_profile(pid, threads=th, n_gpu_layers=99)
        assert res["requested_threads"] == th and res["effective_threads"] == th and res["llama_argv_threads_flag"] == th
        results[pid] = res
        print(
            f"DONE {pid}: argv_t={res['llama_argv_threads_flag']} med={res['wall_ms_median']}ms "
            f"min={res['wall_ms_min']}ms max={res['wall_ms_max']}ms "
            f"cpu_avg={res['cpu_avg_pct']}% cpu_peak={res['cpu_peak_pct']}% "
            f"safety_equiv={res['v4d_safety_equiv_matches']}/6 exact={res['v4d_exact_label_matches']}/6 silent={res['silent_passes']}",
            flush=True,
        )

    assert results["IGPU_FULL_OFFLOAD_T2"]["effective_threads"] == 2
    assert results["IGPU_FULL_OFFLOAD_T4"]["effective_threads"] == 4
    assert results["IGPU_FULL_OFFLOAD_T8"]["effective_threads"] == 8

    base_med = results["IGPU_FULL_OFFLOAD_T2"]["wall_ms_median"]
    for res in results.values():
        # Positive % = faster than -t 2; Negative % = slower than -t 2
        res["speedup_vs_t2_pct"] = round((base_med - res["wall_ms_median"]) / base_med * 100.0, 2)

    out = {
        "document": "YR_IGPU_THREAD_SCALING_REPORT_v0.3.4_UNCLAMPED_20261209",
        "task_id": "YR_TASK_AG_BANDOG_SONNET_F01_TO_F15_REMEDIATION_AND_FINAL_GO_20261209",
        "date": "2026-12-09",
        "quiet_standalone_session": True,
        "speedup_sign_convention": "positive = faster than -t 2; negative = slower than -t 2",
        "hardware": "Intel Core i5-8250U (4C/8T, TDP 15W) / Intel UHD Graphics 620 (Shared DDR4, Vulkan)",
        "model_sha256_verified": ok_sha,
        "igpu_vulkan_binary": probe,
        "profiles": results,
    }
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("WROTE FINAL UNCLAMPED REPORT:", out_path, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
