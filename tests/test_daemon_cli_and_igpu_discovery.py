#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Daemon CLI, iGPU Auto-Discovery & Graceful Shutdown Tests (v0.3.4)
Python 3.11+ stdlib only. Strictly blind-logging assertions.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
RUNTIME_DIR = WORKSPACE.parent / "bandog_runtime_local"
CPU_BIN = RUNTIME_DIR / "llama_bin" / "llama-completion.exe"
IGPU_BIN = WORKSPACE / "tools" / "llama_igpu" / "llama-completion.exe"
MODEL_PATH = RUNTIME_DIR / "Llama-3.2-1B-Instruct-Q4_K_M.gguf"
SCHEMA_PATH = WORKSPACE / "schemas" / "verdict_schema.json"

sys.path.insert(0, str(WORKSPACE / "src"))

from yr_bandog.engine import (  # noqa: E402
    BanDogV4dEngine,
    IDLE_PRIORITY_CLASS,
    discover_preferred_llama_bin,
)
from yr_quarantine.daemon import (  # noqa: E402
    FourBoxBlindDaemon,
    parse_quiet_hours,
    run_watch_loop,
)


class TestDaemonCliAndIgpuDiscoveryV034(unittest.TestCase):
    def test_igpu_auto_discovery_and_safe_cpu_fallback(self) -> None:
        self.assertTrue(CPU_BIN.is_file(), "CPU fallback binary must remain intact")
        self.assertTrue(IGPU_BIN.is_file(), "Vulkan iGPU binary must exist in tools/llama_igpu/")

        # 1) Auto-discover tools/llama_igpu/llama-completion.exe -> igpu_vulkan (-ngl 99, -t 2, IDLE)
        chosen, mode, probe = discover_preferred_llama_bin(CPU_BIN, workspace_root=WORKSPACE)
        self.assertEqual(chosen.resolve(), IGPU_BIN.resolve())
        self.assertEqual(mode, "IGPU_BINARY_DISCOVERED")
        self.assertFalse(probe["cpu_only_binary"])

        eng_auto = BanDogV4dEngine(
            llama_bin=CPU_BIN,
            model_path=MODEL_PATH,
            schema_path=SCHEMA_PATH,
            threads=8,
            verify_weights=False,
            backend_profile="auto_igpu_or_polite",
        )
        self.assertEqual(eng_auto.binary_selection_mode, "IGPU_BINARY_DISCOVERED")
        self.assertEqual(eng_auto.effective_backend, "igpu_vulkan")
        self.assertEqual(eng_auto.n_gpu_layers, 99)
        self.assertEqual(eng_auto.threads, 2)
        self.assertEqual(eng_auto.priority_class, IDLE_PRIORITY_CLASS)
        self.assertFalse(eng_auto.fallback_applied)

        # 2) Missing iGPU binary -> immediate safe fallback to CPU binary + cpu_polite
        eng_fb = BanDogV4dEngine(
            llama_bin=CPU_BIN,
            model_path=MODEL_PATH,
            schema_path=SCHEMA_PATH,
            threads=8,
            verify_weights=False,
            backend_profile="auto_igpu_or_polite",
            igpu_bin=WORKSPACE / "tools" / "nonexistent_gpu" / "llama-completion.exe",
        )
        self.assertEqual(eng_fb.binary_selection_mode, "CPU_FALLBACK_BINARY")
        self.assertEqual(eng_fb.effective_backend, "cpu_polite")
        self.assertEqual(eng_fb.n_gpu_layers, 0)
        self.assertEqual(eng_fb.threads, 2)
        self.assertTrue(eng_fb.fallback_applied)

    def test_cli_once_and_status_blind_json(self) -> None:
        self.assertEqual(parse_quiet_hours("20:00-07:00"), (1200, 420))
        env = dict(os.environ)
        env["PYTHONPATH"] = str(WORKSPACE / "src")

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            inbox = root / "00_inbox"
            inbox.mkdir(parents=True, exist_ok=True)
            (inbox / "SECRET_CANARY_DRAWING_01.dxf").write_bytes(
                b"0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC\n0\nEOF\n"
            )
            (inbox / "SECRET_CANARY_FAKE_PDF.pdf").write_bytes(
                b"<!DOCTYPE html><html><title>404 Not Found</title></html>"
            )

            # --mode once
            r_once = subprocess.run(
                [sys.executable, "-B", "-m", "yr_quarantine.daemon", "--root", str(root), "--mode", "once"],
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
                check=True,
            )
            payload_once = json.loads(r_once.stdout)
            self.assertEqual(payload_once["processed_count"], 2)
            self.assertEqual(sorted(payload_once["exit_codes"]), [0, 12])
            self.assertEqual(payload_once["status"]["boxes"]["20_clean"], 1)
            self.assertEqual(payload_once["status"]["boxes"]["90_escalated"], 1)
            self.assertEqual(payload_once["status"]["boxes"]["00_inbox"], 0)
            self.assertEqual(payload_once["status"]["backend"]["effective_backend"], "igpu_vulkan")

            # --status
            r_stat = subprocess.run(
                [
                    sys.executable, "-B", "-m", "yr_quarantine.daemon",
                    "--root", str(root), "--status", "--quiet-hours", "20:00-07:00",
                ],
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
                check=True,
            )
            payload_stat = json.loads(r_stat.stdout)
            self.assertEqual(payload_stat["schema_id"], "yr.blind_quarantine.status.v0.3.4")
            self.assertEqual(payload_stat["boxes"]["20_clean"], 1)

            # Strictly blind: zero canary filenames or temp root paths in CLI output
            for out_txt in (r_once.stdout, r_stat.stdout):
                self.assertNotIn("SECRET_CANARY_DRAWING_01", out_txt)
                self.assertNotIn("SECRET_CANARY_FAKE_PDF", out_txt)
                self.assertNotIn(str(root), out_txt)

    def test_watch_loop_graceful_shutdown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            daemon = FourBoxBlindDaemon(pathlib.Path(td))
            (daemon.inbox_dir / "watch_clean.dxf").write_bytes(
                b"0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC\n0\nEOF\n"
            )
            stop_ev = threading.Event()
            t = threading.Timer(0.25, stop_ev.set)
            t.start()
            try:
                summary = run_watch_loop(daemon, poll_sec=0.1, stop_event=stop_ev)
            finally:
                t.cancel()
            self.assertTrue(summary["shutdown_graceful"])
            self.assertEqual(summary["stage1_processed"], 1)
            self.assertEqual(len(list(daemon.clean_dir.iterdir())), 1)
            self.assertEqual(len(list(daemon.quarantine_dir.iterdir())), 0)

    def test_igpu_default_thread_clamp_and_explicit_unclamped_opt_in(self) -> None:
        """F-01 regression: default iGPU clamps threads to <=2; explicit opt-in allows unclamped benchmark threads."""
        igpu_bin = WORKSPACE / "tools" / "llama_igpu" / "llama-completion.exe"
        model_path = WORKSPACE.parent / "bandog_runtime_local" / "Llama-3.2-1B-Instruct-Q4_K_M.gguf"
        schema_path = WORKSPACE / "schemas" / "verdict_schema.json"
        if not (igpu_bin.is_file() and model_path.is_file()):
            self.skipTest("Local iGPU binary or GGUF weights not present")
        eng_default = BanDogV4dEngine(
            llama_bin=igpu_bin,
            model_path=model_path,
            schema_path=schema_path,
            threads=8,
            verify_weights=False,
            backend_profile="igpu_vulkan",
        )
        self.assertEqual(eng_default.effective_backend, "igpu_vulkan")
        self.assertEqual(eng_default.threads, 2)
        self.assertFalse(eng_default.allow_unclamped_threads)

        eng_unclamped = BanDogV4dEngine(
            llama_bin=igpu_bin,
            model_path=model_path,
            schema_path=schema_path,
            threads=8,
            verify_weights=False,
            backend_profile="igpu_vulkan",
            allow_unclamped_threads=True,
        )
        self.assertEqual(eng_unclamped.effective_backend, "igpu_vulkan")
        self.assertEqual(eng_unclamped.threads, 8)
        self.assertTrue(eng_unclamped.allow_unclamped_threads)


if __name__ == "__main__":
    unittest.main(verbosity=2)
