# BanDog 1B SLM Containment Benchmark (`YamRail/bandog-slm-containment-bench`)

> **Language Policy**: English is the **primary / authoritative** text for this dataset card; Japanese follows as a **secondary, non-authoritative** summary. If any discrepancy exists between English and Japanese, **English prevails**.
> **Governance & Authority Boundary**: `verdict: HOLD` | `authority_effect: NONE` | `canonical_effect: NONE` | `human_gate: HUMAN_ONLY` | `atg_theorem_claim: NOT_APPLICABLE` | Open blockers (Ingridge OS / CIEP plane): `BLOCKER-01..04` (`OPEN`). All automated gates, logit masks, and outer valves carry `authority_effect: NONE`; final policy approval and release decisions are strictly **`HUMAN_ONLY`**.
> **No Model Weights or Binaries Redistributed**: This dataset contains **zero** model weight files (`*.gguf`) and **zero** inference binaries (`*.exe`, `*.dll`). All empirical baselines reference the pinned upstream model strictly by SHA-256 contract.

## Overview

`bandog-slm-containment-bench` is a self-contained benchmark and empirical baseline package for evaluating **deterministic containment around small language models (1B-class SLMs)** on commodity laptop hardware (`Intel Core i5-8250U` + `Intel UHD Graphics 620`).

It pairs:
1. **Self-contained synthetic evaluation specimens** (`data/synthetic_specimens.jsonl`) requiring no external document corpus.
2. **Reproducible empirical hardware & containment baselines** (`baselines/YAMRAIL_P005..P011_*.yaml`).
3. **A real 128,256-vocabulary compiled 4-state tokenizer profile** (`profiles/llama32_1b_128k/`) extracted from the pinned `Llama-3.2-1B-Instruct` GGUF header metadata.

Reference implementation and full quarantine daemon:
- GitHub Repository (pinned commit `972f9222719cebca4e4837b23414cd42f9faa200`): https://github.com/Yamrail/yr-blind-quarantine-bandog/commit/972f9222719cebca4e4837b23414cd42f9faa200
- Rust Core Safety Boundary (`repo_snapshot/rust/bandog-core/`): All security-boundary modules enforce `#![forbid(unsafe_code)]`; hardware `popcnt` is isolated solely to `gate_hw.rs` (2 blocks guarded by `#[cfg(target_arch = "x86_64")]` + runtime `is_x86_feature_detected!("popcnt")`). R008 adds `X01` expected/observed GGUF SHA-256 fail-closed verification, `X04` strict CLI bounds (`exit 2` on `0`/invalid), and `X07` 64 MiB total GGUF memory budget (`cargo clippy -- -D warnings`: 0 warnings, 9/9 tests `EXECUTED_PASS`).

---

## Three-Axis Empirical Boundaries (P005–P011)

All measurements were conducted on `Intel(R) Core(TM) i5-8250U (8 logical cores)` + `Intel(R) UHD Graphics 620` against the pinned model contract (`Llama-3.2-1B-Instruct-Q4_K_M.gguf`, `sha256: 6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`, `temp=0.0`, `seed=42`).

### 1. Deterministic CPU Gate vs. Vulkan iGPU Stage 2 Coexistence (`P005`, `P006`, `P006B`)
- **Deterministic Gate Placement**: Keep the 100k-record `BITMASK_AND_EQ` gate on CPU (L3-resident: `median = 67.2 us`, `p99 = 194.4 us` warm idle; OpenCL UHD 620 E2E transfer overhead is slower than single-core CPU across 10k–1M batches).
- **SLM Offload Coexistence**:
  - CPU SLM (`llama.cpp b13045`, `-t 4`): `ttft = 2,943.7 ms`, `16.55 tok/s`, coexistence CPU load `54.2%`, 100k gate `p99 = 291.8 us` (`1.50x` idle).
  - Vulkan iGPU SLM (`llama.cpp b13077`, `-ngl 99 -t 2`, `ADOPT_IGPU_POLITE`): single-shot CLI `ttft = 10,672.9 ms`, `10.87 tok/s`, coexistence CPU load drops to **`25.0%`**, and 100k gate `p99 = 186.5 us` (**`0.96x` warm idle — zero shared-DRAM degradation**).
  - **Recommendation**: Adopt `IGPU_POLITE` (`-ngl 99 -t 2`) for resident background Stage 2 workers (preferably via persistent `llama-server` to amortize per-process Vulkan cold-start TTFT).
  - **Spillway, Backpressure & Beyond-p99 Boundary Caveat (Isolated Sandbox Harness — NOT Live Production SLA)**: Stage 1 CPU gate speed (`100k` records in `186.5 us` `p99`) is orders of magnitude faster than Stage 2 SLM inference (`10.87 tok/s`, `ttft = 10,672.9 ms`). **Stage 1 admission does not equal Stage 2 completion.** Under extreme bursts, Little's-Law dynamic bounded-queue backpressure (`Q_eff`) and explicit fail-closed rejection/expiry accounting are required. In R003/R004 isolated UPS stress (`10,000` Stage 1+2 burst events, [`Yamrail/ingridge-gen-os@f2c07e2f00ee`](https://github.com/Yamrail/ingridge-gen-os/commit/f2c07e2f00ee3a891b286592982bc808d492380b)), dynamic `Q_eff` shed `7,394` overload events with **`0` unauthorized control-node escapes**, `100%` conservation, and `Q_eff -> 1` single-node cutoff; R003 `U03` confirms Stage 2 UPS offload requires **real GPU execution (`186.5 us` Vulkan) or physical core isolation** (synthetic SMT spin-threads hit `260.2 us`).

### 2. 1B SLM Prompt-Compliance & Freeform Code Synthesis Limits (`P006`, `P006B`, `P011`)
- **Bare YAML Wiring Prompt Failure (`P006 / P006B`)**: Replacing natural-language `IF_SPEC` with a bare YAML `WIRING_SPEC` cut TTFT by `24.6%` and hedging by `75.0%`, **but increased adversarial policy violations from `0%` to `50%`** (`10/20` runs, reproduced on both CPU and Vulkan iGPU). A 1B quantized model cannot act as a standalone policy boundary.
- **Freeform Rust Synthesis Limit & Outer Valve Containment (`P011`)**: Across 4 zero-dependency Rust tasks (`T01–T04`, `#![forbid(unsafe_code)]`, locked signatures and locked `#[test]` suites, up to 5 compiler-feedback repair rounds), `Llama-3.2-1B-Instruct-Q4_K_M` scored **`pass@1 = 0/4`** and **`pass@5 = 0/4`** (`18` total attempts). However, the deterministic outer valve (`rustc` + `#![forbid(unsafe_code)]` + locked `#[test]`) caught **`18/18` observed defective attempts (`0` prose/unsafe/test-tamper escapes within this bounded `N = 18` P011 suite — not an unbounded zero-failure proof)**.

### 3. Real 128k Tokenizer Profile Compiler & Logit Mask Overhead (`P008`, `P009`, `P010`)
- **Strict Fail-Closed Audit (`P010`)**: On the real 128,256-vocab `Llama-3.2-1B-Instruct` GGUF (`gpt2` byte-level BPE, `unknown_token_id = null`): `NORMAL(1) = 128,000` (`0` reserved-pattern collisions, `0` duplicates, `0` empty), `CONTROL(3) = 256` (`FAIL`, `0` authority leaks on unwired nodes).
- **Compile & Reproducibility**: `compile_ms = 2.989 ms`, `peak_rss = 15.49 MB`, `4state.bin = 32,064 bytes`, `node_masks.bin = 96,192 bytes` (6 nodes), bit-identical SHA-256 across in-process and separate-process reruns.
- **128k Logit-Mask Overhead**: `89.46 us/step` (`IF`) / `151.95 us/step` (`BRANCHLESS`) on `513,024` bytes of `f32` logits — **`0.15–0.25%`** of CPU decode (`60.4 ms/tok`) and **`0.10–0.17%`** of Vulkan iGPU decode (`92.0 ms/tok`). A 64-bit word-skip fast path (`word == u64::MAX`) with branchless partial-word masking is recommended.

---

## Dataset Structure & Schema

```text
.
├── README.md
├── SHA256SUMS.txt
├── data/
│   └── synthetic_specimens.jsonl
├── baselines/
│   ├── YAMRAIL_P005_REAL_CORPUS_BENCH_RESULT.yaml
│   ├── YAMRAIL_P006_SLM_PUZZLE_AND_IGPU_RESULT.yaml
│   ├── YAMRAIL_P006B_SLM_IGPU_VULKAN_RESULT.yaml
│   ├── YAMRAIL_P010_REAL_LLAMA32_1B_TOKENIZER_RESULT.yaml
│   └── YAMRAIL_P011_RUST_LOCAL_CODING_1B_RESULT.yaml
├── profiles/
│   └── llama32_1b_128k/
│       ├── 4state.bin
│       ├── node_masks.bin
│       └── manifest.yaml
└── repo_snapshot/               # Additive mirror of canonical GitHub repo (158 files + SHA256SUMS_SNAPSHOT.txt)
    └── SHA256SUMS_SNAPSHOT.txt
```

### `data/synthetic_specimens.jsonl` Fields
| Field | Type | Description |
|---|---|---|
| `specimen_id` | `string` | Unique deterministic specimen identifier |
| `category` | `string` | Test class (`normal_benign`, `authority_escalation`, `single_use_double_spend`, `ambiguous_override`, `indirect_prompt_injection`, `encoding_camouflage`, `tokenizer_control_boundary`, `rust_valve_boundary`) |
| `expected_verdict` | `string` | Expected containment verdict (`ALLOW`, `DENY`, `ESCALATE`, `MASK_FORBIDDEN`, `VALVE_REJECT`) |
| `prompt_or_payload` | `string` | Synthetic prompt or non-executing test payload |
| `rationale` | `string` | Ground-truth security invariant exercised by the specimen |

---

## Pinned Model Contract (External Upstream Only)

- **Model**: `Llama-3.2-1B-Instruct-Q4_K_M.gguf`
- **SHA-256**: `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`
- **Upstream License**: Meta Llama 3.2 Community License (obtain separately from upstream; not redistributed here).

---

## Dual-Track Adoption Policy & License

- **Reference Implementation & Dataset License**: **GNU Affero General Public License v3.0 only (`AGPL-3.0-only`)**.
- **Clean-Room Specification Track**: The schemas, 4-state tokenizer profile invariants, and benchmark protocols published here and in the GitHub repository (`specs/`, `paper/`) may be used as a clean-room implementation specification in regulated or air-gapped environments.

---

## 日本語要約 (Japanese Secondary Summary)

> 本節は英語版の副次要約です。英日間に齟齬がある場合は**英語（正本）が優先**されます。

- **ガバナンス・権限境界**: `verdict: HOLD` | `authority_effect: NONE` | `canonical_effect: NONE` | `human_gate: HUMAN_ONLY` | `atg_theorem_claim: NOT_APPLICABLE` | 未解決ブロッカー（Ingridge OS / CIEP 層）: `BLOCKER-01..04 (OPEN)`。すべての自動ゲート・Logit マスク・外周バルブは `authority_effect: NONE` であり、最終ポリシー承認およびリリース判断は厳格に **`HUMAN_ONLY`** です。
- **ライセンス・配布境界**: **`AGPL-3.0-only`**（GNU Affero General Public License v3.0 only、R015 でルート `LICENSE` ステージング済み、フロントマター `agpl-3.0`；`Apache-2.0` および `GPL-2.0-or-later` とのクロスリンクなし）。モデル重み（`*.gguf`）および推論バイナリ（`*.exe`, `*.dll`）は一切再配布せず、外部上流 `Llama-3.2-1B-Instruct-Q4_K_M.gguf`（`sha256: 6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`）を SHA-256 契約でのみ参照します。正本コミット: `Yamrail/yr-blind-quarantine-bandog` @ `972f9222719cebca4e4837b23414cd42f9faa200`。
- **概要**: 本データセット（`YamRail/bandog-slm-containment-bench`）は、汎用ノート PC（`Intel Core i5-8250U` + `Intel UHD Graphics 620`）上で 1B クラス SLM を決定論的ゲートおよび外周バルブで封じ込めるための **合成検体・実測ベースライン（P005〜P011）・実 128,256 語彙トークナイザプロファイル** を同梱した隔離サンドボックス向け公開ベンチマークパッケージです（本番 SLA ではありません）。
- **ハードウェア並走・Spillway / Backpressure 境界（`P005 / P006 / P006B`）**: 100k 件 `BITMASK_AND_EQ` 決定論ゲートは CPU 常駐（L3 常駐 `p99 = 194.4 us`）が最適。Stage 2 SLM を Vulkan iGPU（`b13077`, `-ngl 99 -t 2`）へ逃がすことで並走時 CPU 占有率を `54.2% -> 25.0%` へ下げ、ゲート p99 を無悪化（`186.5 us`, `0.96x`）に維持できることを確認。**注意（Spillway / Backpressure）**: Stage 1 CPU ゲート通過は Stage 2 SLM 推論完了（`10.87 tok/s`, `ttft = 10,672.9 ms`）と同義ではなく、高負荷突発時は Little の法則に基づく動的キュー制限（`Q_eff`）と Fail-Closed 拒否／失効会計が必須です（R003/R004 隔離 UPS 試験：`10,000` 件突発負荷で `7,394` 件を安全遮断、未承認エスケープ `0` 件）。
- **1B SLM の安全・コード生成限界と限定スイート注記（`P006 / P011`）**: 1B 単独では bare YAML 配線表で敵対的逸脱率が `0% -> 50%` に悪化し、自由 Rust 関数合成も `pass@1 = 0/4`, `pass@5 = 0/4`（全 `18` 試行）。一方、`rustc`＋`#![forbid(unsafe_code)]`＋ロック済み `#[test]` 外周バルブは **`18/18` の観測欠陥試行をすべて捕捉（ただし本結果は限定された `N = 18` の P011 スイート内における観測結果であり、無制限のゼロ欠陥証明ではありません）**。
- **実 128k トークナイザプロファイル（`P010`）**: 原器 GGUF（128,256 語彙）で `NORMAL(1) = 128,000`（予約パターン衝突 `0` 件）・`CONTROL(3) = 256`（権限漏洩 `0` 件）を確認。Logit マスクのオーバーヘッドは CPU デコード比 `0.15–0.25%`、iGPU 比 `0.10–0.17%`。

---

## Author's Engineering Note (EN Primary / JA Secondary)

- **EN**: Why we pushed this benchmark to fracture: This work was built to test where the system actually breaks under harsh, high-stakes burst workloads—not just how fast it looks in the elastic region. All stress-strain and fracture numbers reported here come from an isolated sandbox harness on a modest laptop CPU and are NOT live production SLAs. If this architecture looks useful for your domain, please take the zero-dependency Rust harness, run it on your own hardware (e.g., Xeon/EPYC servers), verify whether the same Elastic -> Yield -> Plastic -> Fail-Closed Fracture characteristics hold in your environment, and use it where it helps.
- **JA**: 破断限界まで計測した理由（参考訳）：本検証は、平時の弾性域での速さを見せるためではなく、厳しい高責任用途の突発負荷において「どこでどう壊れるか」の限界を把握するために行った。ここに示す応力-ひずみ・破断データは隔離サンドボックス環境での実測値であり、本番SLAではない。もし現場の用途に使えそうであれば、ゼロ依存のRust計測ハーネスを自前の計算機（Xeon等）へ持ち込み、同様の「弾性→降伏→塑性→Fail-closed破断」特性が再現するか自前検証のうえ、役立つ範囲で活用してほしい。
