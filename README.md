# YamRail Blind Quarantine Daemon & BanDog Stage 2

Non-executing, strictly blind-logging, 4-box atomic file quarantine daemon with an idle-aware local SLM (`BanDog Stage 2`) backed by `llama.cpp` Vulkan iGPU offloading and safe CPU fallback.

### Dual-Track Adoption Policy (Clean-Room & AGPL-3.0)

1. **Clean-Room Implementation Friendly (Regulated / Air-Gapped Environments)**:
   Even in organizations or air-gapped terminals where importing external OSS libraries or prebuilt binaries is prohibited by policy, engineers can independently implement an equivalent system from scratch using only the algorithms, state machines, mathematical formulas, and calibrated threshold tables published in our preprint ([`paper/PREPRINT_BANDOG_BLIND_QUARANTINE.md`](paper/PREPRINT_BANDOG_BLIND_QUARANTINE.md), [`paper/main.tex`](paper/main.tex)) and specifications (`specs/`).
2. **GNU AGPLv3 Reference Implementation (Open-Use Environments)**:
   Where external open-source software is permitted, this repository provides the complete Python 3.11+ standard-library reference implementation under the **GNU Affero General Public License v3.0** (`LICENSE`).

- **Runtime dependency policy**: Python 3.11+ standard library + Win32 `ctypes` API only (`src/` has zero third-party imports).
- **Non-execution invariant**: Untrusted files are never opened in Office/PDF/CAD viewers and no macros, scripts, DDE, or external network requests are executed.
- **Blind-logging invariant**: Receipts, status JSON, and audit logs emit only fixed-vocabulary reason codes, SHA-256 hashes, opaque `job_id`s, and counts — never original filenames, raw document text, or code snippets.

---

## Architecture (4-Box Atomic Contract & 2-Lane Processing)

All four boxes reside on the same filesystem mount so transitions use atomic `os.replace`:

- `00_inbox/` — Untrusted ingress.
- `10_quarantine/` — In-flight non-executing inspection (`10_quarantine/stage2_pending/` holds Stage 2 idle-queued jobs; never exposed to `20_clean/`).
- `20_clean/` — Clean artifacts only (`Exit 0`, or Stage 2 `M3 -> M2 -> SLM -> M1` verified benign).
- `90_escalated/` — Policy hold / active content / unsupported / hostile artifacts (`Exit 10 / 11 / 12 / 13`).
- `receipts/` — Blind JSON receipts keyed by opaque `job_id`.

### Stage 1 Deterministic Gates (`src/yr_quarantine/`)
- **Magic-byte-first router** (`router.py`): ZIP Bomb AND predicate (`ratio > 100 AND uncompressed > 16 MiB`), Zip Slip / path traversal (`Exit 13`), CP932 member decoding, auxiliary PNG/JPEG/plain-text allowlist (`Exit 0`), executable extension & magic blocklist (`Exit 13`).
- **Excel / Office gates** (`excel_gate.py`, `office_gate.py`): OOXML relationship separation (benign `http/https/mailto` hyperlinks `Exit 0` vs auto-fetch `Exit 10` vs VBA+external `Exit 13`), true DDE (`Exit 13`), OLE2 CFB walker, Power Query M-code inspection.
- **PDF gate v0.3.2** (`pdf_gate.py`): Multi-filter decoding (`/FlateDecode`, `/ASCII85Decode`, `/ASCIIHexDecode`), incremental update scanning, PDF string/hex/UTF-16BE/TJ-array normalization + M3 indirect prompt injection scan, Unicode Tags/Bidi/ZWSP detection, linear-time O(N) stateful content-stream camouflage inspector (16/16 adversarial attacks caught, `FN == 0`; 5/5 benign controls passed, `FP == 0`).
- **DXF gate** (`dxf_gate.py`): Non-executing ASCII/Binary DXF inspection (including legacy AC1009 / CP932).

### Stage 2 BanDog Engine & Idle Scheduler (`src/yr_bandog/`, `src/yr_quarantine/scheduler.py`)
- **Pinned runtime contract**: `Llama-3.2-1B-Instruct-Q4_K_M.gguf` (`sha256=6f85a640...`), frozen `v4d` calibration anchors, single-BOS, `temp=0.0`, `schemas/verdict_schema.json`, immutable guardrail order `M3 -> M2 -> SLM -> M1`.
- **iGPU auto-discovery & fallback**: `auto_igpu_or_polite` prefers `tools/llama_igpu/llama-completion.exe` (Vulkan `-ngl 99`, `-t 2`, `IDLE_PRIORITY_CLASS`) when a GPU device is detected, and immediately falls back to CPU-polite (`-ngl 0`, `-t 2`, `IDLE_PRIORITY_CLASS`) when no GPU backend is present.
- **Idle-aware preemption**: Monitors user idle time (`user32.GetLastInputInfo`) and CPU busy % (`kernel32.GetSystemTimes`). On user return during Stage 2 inference, the child process is terminated cleanly (zero zombies) and the job is atomically requeued to `10_quarantine/stage2_pending/`.

---

## Setup (Local Runtime & External Corpus)

Large binaries, model weights, and collected third-party corpora are intentionally excluded from git (`.gitignore`):

1. **Model weights**: Place `Llama-3.2-1B-Instruct-Q4_K_M.gguf` (`sha256=6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`) in `../bandog_runtime_local/`.
2. **Inference binary**:
   - GPU (recommended): Extract official `ggml-org/llama.cpp` Windows x64 Vulkan release into `tools/llama_igpu/`.
   - CPU fallback: Extract official `llama.cpp` Windows x64 CPU release into `../bandog_runtime_local/llama_bin/`.
3. **Archived regression corpus**: Set `YR_CORPUS_ROOT` (or pass `--corpus-root <dir>`) pointing to your local/external corpus archive directory containing `corpus_gov_independent/`, `corpus_infra_r3/`, and `corpus_synth_pq/`.

---

## Quick Start (Local Pilot & CLI)

```powershell
# Check blind status and detected backend (creates 4-box directories)
.\scripts\check_pilot_status.ps1

# Start manual foreground pilot daemon (Ctrl+C for graceful shutdown)
.\scripts\start_pilot_daemon.ps1

# Direct CLI invocation
$env:PYTHONPATH = ".\src"
python -B -m yr_quarantine.daemon --root "$env:USERPROFILE\BanDog_Pilot" --mode once
python -B -m yr_quarantine.daemon --root "$env:USERPROFILE\BanDog_Pilot" --mode watch --idle-sec 180 --max-cpu 35 --quiet-hours 20:00-07:00
python -B -m yr_quarantine.daemon --root "$env:USERPROFILE\BanDog_Pilot" --status
```

Optional user-level Windows Task Scheduler registration (manual execution only; never auto-installed):

```powershell
.\scripts\install_user_background_task.ps1 -Action Install -RootDir "$env:LOCALAPPDATA\YamRail\QuarantineBoxes" -QuietHours "20:00-07:00"
.\scripts\install_user_background_task.ps1 -Action Status
.\scripts\install_user_background_task.ps1 -Action Uninstall
```

---

## Running Tests & Regression Replay

```powershell
python -B -m unittest tests.test_gates_v03 tests.test_gates_v031 tests.test_bandog_guardrails tests.test_daemon_and_e2e tests.test_pdf_hardening_adversarial tests.test_idle_daemon_and_preemption tests.test_daemon_cli_and_igpu_discovery tests.test_sonnet_audit_fixes tests.test_sieve_interactions_and_edges -v

# Full 146-specimen regression replay against external corpus archive
$env:YR_CORPUS_ROOT = "<path-to-BanDog_Corpus_Archive>"
python -B scripts\run_full_146_replay.py --skip-p1-audit
```

---

## Known Scope Limits & Operational Security Requirements (v0.3.4)

- **Stage 1 default vs Stage 2 opt-in**: By default, `python -B -m yr_quarantine.daemon` operates in Stage 1 deterministic fail-closed mode (`Exit 11 -> 90_escalated/`). Pass `--enable-stage2` (or `-EnableStage2` in `install_user_background_task.ps1`) to enable idle-gated BanDog Stage 2 inference.
- **`receipts/` ACL requirement**: Override receipts (`yr.blind_quarantine.override.v1`) use an immutable SHA-256 chain (cryptographic HMAC/PKI signing is scheduled for v0.4). Deploy `receipts/` under an operator-only filesystem ACL.
- **Known accepted Stage 1 gaps (v0.4 roadmap)**: Legacy BIFF8 Excel 4.0 XLM macro sheets inside binary `.xls` files (OOXML `xl/macrosheets/` is detected) and non-MZ script payloads inside OLE `embeddings/*` packages (embedded MZ/ELF/LNK executables, OLE VBA, and macro-OOXML are detected).

---

## License & Clean-Room Guide

- **Reference implementation license**: Licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** — see [`LICENSE`](LICENSE). Any modification or network-service deployment of this codebase is governed by AGPL-3.0.
- **Clean-room re-implementation**: The design specifications (`specs/`), preprint paper (`paper/PREPRINT_BANDOG_BLIND_QUARANTINE.md`, `paper/main.tex`), calibrated thresholds, and deterministic synthetic benchmark recipes (Appendix A) are documented with full algorithmic detail so regulated or air-gapped teams can build an independent clean-room implementation without importing this repository's source code.


