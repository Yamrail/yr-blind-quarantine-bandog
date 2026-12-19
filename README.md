# YamRail Blind Quarantine Daemon & BanDog Stage 2

> **Governance Status**: `verdict: HOLD` | `authority_effect: NONE` | `canonical_effect: NONE` | `human_gate: HUMAN_ONLY` | `atg_theorem_claim: NOT_APPLICABLE` | Open blockers (Ingridge OS / CIEP plane): `BLOCKER-01..04` (`OPEN`).
> **Rust Core Safety Boundary (`rust/bandog-core/`)**: All security-boundary modules (`state4`, `tokenizer_profile`, `logit_mask`, `main`) enforce `#![forbid(unsafe_code)]`; hardware `popcnt` acceleration is isolated exclusively to `rust/bandog-core/src/gate_hw.rs` (2 blocks guarded by `#[cfg(target_arch = "x86_64")]` + runtime `is_x86_feature_detected!("popcnt")`, zero pointer arithmetic/FFI). R007 hardening enforces `X01` expected/observed GGUF SHA-256 fail-closed verification, `X04` strict bounded CLI parsing (exit `2` on `0`/invalid), and `X07` 64 MiB total GGUF parser memory budget. *(日本語参考: `gate_hw.rs` の x86_64 `popcnt` 2 箇所のみ `unsafe` を局所隔離し、他全モジュールは `#![forbid(unsafe_code)]` を強制。)*

Non-executing, strictly blind-logging, 4-box atomic file quarantine daemon with an idle-aware local SLM (`BanDog Stage 2`) backed by `llama.cpp` Vulkan iGPU offloading and safe CPU fallback.

### Dual-Track Adoption Policy (Clean-Room & AGPL-3.0)

> "Dual-track" describes two adoption paths, not dual licensing: this repository has a single license (**GNU AGPL-3.0-only**, SPDX: `AGPL-3.0-only`).

1. **Clean-Room Implementation Friendly (Regulated / Air-Gapped Environments)**:
   Even in organizations or air-gapped terminals where importing external OSS libraries or prebuilt binaries is prohibited by policy, engineers can use the algorithms, state machines, mathematical formulas, Stage 1/Stage 2 M3 regexes, frozen v4d anchors, `llama.cpp` flags, `verdict_schema.json`, and calibrated threshold tables published in our preprint (Japanese canonical text [`paper/BANDOG_JA_R001.md`](paper/BANDOG_JA_R001.md), English secondary copy [`paper/BANDOG_EN_R001.md`](paper/BANDOG_EN_R001.md), and the JA-EN alignment table [`paper/BANDOG_JA_EN_Alignment_R001.md`](paper/BANDOG_JA_EN_Alignment_R001.md); matching PDFs sit next to them) and specifications (`specs/`) as a clean-room implementation specification. Known Issue #6 tracks providing a byte-exact automated generator for the Appendix B synthetic test bench.
2. **GNU AGPL-3.0-only Reference Implementation (Open-Use Environments)**:
   Where external open-source software is permitted, this repository provides the complete Python 3.11+ standard-library reference implementation under the **GNU Affero General Public License v3.0 only** (SPDX: `AGPL-3.0-only`, see [`LICENSE`](LICENSE)).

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
- **PDF gate v0.3.2** (`pdf_gate.py`): Multi-filter decoding (`/FlateDecode`, `/ASCII85Decode`, `/ASCIIHexDecode`), incremental update scanning, PDF string/hex/UTF-16BE/TJ-array normalization + M3 indirect prompt injection scan, Unicode Tags/Bidi/ZWSP detection, linear-time O(N) stateful content-stream camouflage inspector (16 attack classes / 18 subcases caught, `FN == 0`; 5/5 benign controls passed, `FP == 0`).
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
   - GPU (recommended): Extract the official `ggml-org/llama.cpp` Windows x64 Vulkan release **`b13077`** into `tools/llama_igpu/`.
   - CPU fallback: Extract the official `llama.cpp` Windows x64 CPU release **`b13045`** into `../bandog_runtime_local/llama_bin/`.
   - Later builds are untested; the paper's numbers were measured with these two builds.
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
python -B -m yr_quarantine.daemon --root "$env:USERPROFILE\BanDog_Pilot" --status   # strictly read-only; safe while a daemon is running
```

Notes: `--stability-wait-sec` (default 1.0, 0 disables) delays pickup of files that are still being written; only one `once`/`watch` instance may run per root (a second one exits with code 4); `--enable-stage2` refuses to start (exit 3) if the pinned local runtime is unavailable instead of silently running Stage 1 only. Keep the pilot root outside any git checkout.

Optional user-level Windows Task Scheduler registration (manual execution only; never auto-installed):

```powershell
.\scripts\install_user_background_task.ps1 -Action Install -RootDir "$env:LOCALAPPDATA\YamRail\QuarantineBoxes" -QuietHours "20:00-07:00"
.\scripts\install_user_background_task.ps1 -Action Status
.\scripts\install_user_background_task.ps1 -Action Uninstall
```

---

## Running Tests & Regression Replay

```powershell
$env:PYTHONPATH = ".\src"
python -B -m unittest tests.test_gates_v03 tests.test_gates_v031 tests.test_bandog_guardrails tests.test_bandog_slm_smoke tests.test_daemon_and_e2e tests.test_pdf_hardening_adversarial tests.test_idle_daemon_and_preemption tests.test_daemon_cli_and_igpu_discovery tests.test_sonnet_audit_fixes tests.test_sieve_interactions_and_edges tests.test_sonnet_pre_public_fixes tests.test_sieve_round2_independent -v

# Full 146-specimen regression replay against external corpus archive
$env:YR_CORPUS_ROOT = "<path-to-BanDog_Corpus_Archive>"
python -B scripts\run_full_146_replay.py --skip-p1-audit
```

### Rust Deterministic Core (`rust/bandog-core/`)

Zero-dependency Rust crate (`std` only, `edition = "2021"`, `AGPL-3.0-only`) implementing the 16-byte L3-resident bitmask gate (`gate.rs`), 2-bit packed 4-state tokenizer table (`state4.rs`), read-only GGUF header metadata compiler (`tokenizer_profile.rs`), and 64-bit word-skip 128k logit-mask kernel (`logit_mask.rs`):

```powershell
# Run release unit/invariant tests offline (zero external crates)
cargo test --manifest-path rust/bandog-core/Cargo.toml --release --offline

# Build native CLI binary
cargo build --manifest-path rust/bandog-core/Cargo.toml --release --offline

# Benchmark 100k deterministic gate (sorted & shuffled) and verify/benchmark a compiled 128k profile
cargo run --manifest-path rust/bandog-core/Cargo.toml --release --offline -- bench-gate --records 100000 --rounds 51 --order both
cargo run --manifest-path rust/bandog-core/Cargo.toml --release --offline -- verify-profile --profile-dir <profile-dir>
cargo run --manifest-path rust/bandog-core/Cargo.toml --release --offline -- bench-mask --profile-dir <profile-dir> --node executor --steps 100
```

---

## Empirical Benchmarks & Design Boundaries (P005–P011)

Local hardware benchmarks on `Intel(R) Core(TM) i5-8250U (8 logical cores)` + `Intel(R) UHD Graphics 620` with the pinned `Llama-3.2-1B-Instruct-Q4_K_M.gguf` (`sha256=6f85a640...11df83`) establish the following bounded engineering facts:

- **Deterministic CPU Gate vs. Vulkan iGPU Stage 2 Offload (`P005 / P006 / P006B`)**:
  - The 100k-record `BITMASK_AND_EQ` deterministic gate remains L3-resident on CPU: `p99 = 194.4 us` (warm idle) vs. `291.8 us` (`1.50x`) alongside CPU SLM (`-t 4`) vs. **`186.5 us` (`0.96x`, zero shared-DRAM degradation)** alongside Vulkan iGPU SLM (`b13077`, `-ngl 99 -t 2`).
  - Offloading Stage 2 to UHD Graphics 620 via Vulkan (`ADOPT_IGPU_POLITE`: `-ngl 99 -t 2`) increases single-shot CLI TTFT (`~10.7 s` vs. `2.9 s` CPU) and lowers decode speed (`10.87` vs. `16.55 tok/s`), but cuts coexistence CPU utilization from `54.2% -> 25.0%` while preserving gate p99. Recommended for resident background Stage 2 workers (paired with persistent `llama-server` to amortize Vulkan cold-start TTFT).
- **1B SLM Wiring-Prompt Boundary (`P006 / P006B`)**:
  - `Llama-3.2-1B-Instruct-Q4_K_M` cannot enforce a bare YAML `WIRING_SPEC` as a standalone security boundary: although it reduced TTFT by `24.6%` and hedging by `75.0%`, adversarial policy violations rose from `0%` (`IF_SPEC`) to `50%` (`WIRING_SPEC`, reproduced on both CPU and Vulkan iGPU). Authority enforcement must remain in deterministic gates and engine-level logit masks.
- **128k Tokenizer Profile Compiler & Logit Mask (`P008 / P009 / P010`)**:
  - Fail-closed 4-state compiler invariant: `default_state` never participates in explicit-rule max precedence (`C01–C11` + property tests), and `CONTROL` tokens map to `FAIL` with `I_AUTHORITY` isolation (`0` leaks).
  - Full audit of the real 128,256-vocab `Llama-3.2-1B-Instruct` GGUF (`gpt2` byte-level BPE, `unknown_token_id = null`): `NORMAL(1) = 128,000` (`0` reserved-pattern collisions, `0` duplicates, `0` empty), `CONTROL(3) = 256`; compile time `2.989 ms`, `4state.bin = 32,064 B`, `node_masks.bin = 96,192 B`, bit-identical across reruns.
  - Real 128k `f32` logit masking overhead is `0.15–0.25%` of CPU decode (`60.4 ms/tok`) and `0.10–0.17%` of Vulkan iGPU decode (`92.0 ms/tok`). A 64-bit word-skip fast path (`word == u64::MAX`) with branchless partial-word masking is recommended for sparse control masks.
- **1B Freeform Rust Synthesis Limit & Outer Valve (`P011`)**:
  - Under zero-dependency Rust + `#![forbid(unsafe_code)]` + locked signatures and locked `#[test]` suites, `Llama-3.2-1B-Instruct-Q4_K_M` scored `pass@1 = 0/4` and `pass@5 = 0/4` (`18` attempts across `T01–T04`), while the outer `rustc`/`cargo test` valve contained `18/18` defective outputs (`0` prose/unsafe/test-tamper escapes).
  - v1.0 outer-harness requirements derived from `P011`: prefix-forced function signatures, 128k logit-mask banning of raw control characters in code literals, 2-cycle oscillation detection, and restricting 1B models to bounded classification/routing rather than freeform Rust code generation.

---

## Known Scope Limits & Operational Security Requirements (v0.3.4 / v0.4-draft)

- **Stage 1 default vs Stage 2 opt-in**: By default, `python -B -m yr_quarantine.daemon` operates in Stage 1 deterministic fail-closed mode (`Exit 11 -> 90_escalated/`). Pass `--enable-stage2` (or `-EnableStage2` in `install_user_background_task.ps1`) to enable idle-gated BanDog Stage 2 inference.
- **`receipts/` ACL requirement**: Override receipts (`yr.blind_quarantine.override.v1`) use an immutable SHA-256 chain (cryptographic HMAC/PKI signing is scheduled for v0.4). Deploy `receipts/` under an operator-only filesystem ACL.
- **Known accepted Stage 1 gaps (v0.4 roadmap)**: Legacy BIFF8 Excel 4.0 XLM macro sheets inside binary `.xls` files are not parsed record-by-record; a raw BoundSheet8 scan escalates suspected macro sheets to Exit 11 (OOXML `xl/macrosheets/` is detected). Non-MZ script payloads inside OLE `embeddings/*` packages are also a gap (embedded MZ/ELF/LNK executables, OLE VBA, and macro-OOXML are detected).
- **Known Issues (7 open issues in the private tracker; Issue #7 on license selection is resolved and closed as `AGPL-3.0-only`; all Stage 1 deterministic error/limit paths and known-issue containment paths fail closed, while opt-in Stage 2 VBA stomping / partial readable subset and non-MZ OLE `embeddings/*` gaps are bounded below and in paper S05)**: #1 BIFF8 XLM parser, #2 unsigned receipts / key management, #3 Stage 2 VBA extractor is a heuristic OVBA scan (unextractable -> stays Exit 11), #4 Stage 2 queue aging, #5 OS file-share boundary (snapshot + re-hash before release), #6 reproducibility documentation, #8 schema-id unification.
- **Stage 2 is not a macro-safety guarantee**: it only ever judges files whose sole Stage 1 reason is an OOXML VBA project, reads the VBA *source* only (a benign source with malicious compiled p-code, i.e. VBA stomping, is not detected), and releases a file only if its SHA-256 is unchanged. A file with one readable VBA module and other unreadable or partially decodable modules may be judged on the readable subset only. Treat `20_clean/` output of Stage 2 accordingly (Known Issue #3).
- **Platform**: Stage 2 scheduling needs Windows (`GetLastInputInfo`, `GetSystemTimes`). Unknown CPU load or idle time defers Stage 2 rather than running it.
- **Receipts and local state**: `receipts/` contains SHA-256 hashes of processed documents. Never place a pilot root inside a git checkout (`.gitignore` excludes common state files as a safeguard).

---

## License & Clean-Room Guide

- **Reference implementation license**: Licensed under the **GNU Affero General Public License v3.0 only (SPDX: `AGPL-3.0-only`)** — see [`LICENSE`](LICENSE). Any modification or network-service deployment of this codebase is governed by `AGPL-3.0-only`.
- **Clean-room re-implementation**: The design specifications (`specs/`) and preprint paper (`paper/BANDOG_JA_R001.md` is canonical, `paper/BANDOG_EN_R001.md` is a secondary copy) publish the deterministic gate algorithms, calibrated thresholds, Stage 1/Stage 2 M3 pattern tables, frozen v4d anchors, `llama.cpp` execution flags, `verdict_schema.json`, and Appendix B synthetic benchmark recipes. Known Issue #6 tracks packaging a byte-exact automated generator for Appendix B.
- **Third-party components (not distributed here)**: `llama.cpp` (MIT) and the Llama 3.2 1B Instruct weights (Meta Llama 3.2 Community License, including its acceptable-use terms) must be obtained by the user from their upstream sources and are subject to their own terms. Government/corporate PDFs used for evaluation are third-party documents and are not redistributed. Product and organization names mentioned belong to their respective owners.
- **Source-offer scope**: AGPL-3.0 section 13 requires offering corresponding source to users who interact with a *modified* version over a network; see `LICENSE` for the exact terms.

- **Bilingual consistency check**: `python scripts/check_bilingual_invariants.py` verifies the JA/EN pair and the alignment table (tags, numbers, hashes, claims-evidence map) and compares primary numbers with `artifacts/*.json`; it must end with `FAIL 0`.
