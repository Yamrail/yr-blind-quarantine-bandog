# YamRail Blind Quarantine Daemon v0.3.4 — 実機 iGPU (UHD Graphics 620) 実測 & 常駐デーモン CLI 完成サマリー

- **Document ID**: `YR_REAL_IGPU_BENCHMARK_SUMMARY_v0.3.4_20261209`
- **Task ID**: `YR_TASK_AG_REAL_IGPU_AND_DAEMON_CLI_V034_20261209`
- **Date**: `2026-12-09`
- **Spec**: `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.4_20261209.yaml`（`v0.3.3` 原本は無改変保持）
- **Machine-Readable Report**: `artifacts/real_igpu_benchmark_report_v034.json`
- **Authority / External Effect**: `canonical_effect: NONE` / `authority_effect: NONE` / `external_effect_allowed: false`（公式 `ggml-org/llama.cpp` Vulkan リリース取得のみ許可範囲内で実施・既存 CPU バイナリ無改変保持・スタートアップ自動登録なし）

---

## 1. Intel(R) UHD Graphics 620 デバイス認識 & GPU バイナリ検証

| 項目 | 実測結果 |
| :--- | :--- |
| 公式リリース / アセット | `ggml-org/llama.cpp` **`b13077`** (`commit 9b2d8001a`) / `llama-b13077-bin-win-vulkan-x64.zip` (38,722,530 B) |
| 取得 ZIP SHA-256（展開後即時削除済） | `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee` |
| 展開先 / バイナリ SHA-256 | `tools/llama_igpu/llama-completion.exe` (`6f68f608...`), `ggml-vulkan.dll` (`d4e5398d...`) |
| `--list-devices` 出力 | **`Vulkan0: Intel(R) UHD Graphics 620 (20409 MiB, 20409 MiB free)`** |
| 既存 CPU フォールバックバイナリ | `bandog_runtime_local/llama_bin/llama-completion.exe` (`build 13045`, SHA-256 `5bf8b9ad...`, 無改変保持) |

---

## 2. プロファイル別実測比較表（ウォームアップ 1 回後・v4d 6 ケース）

固定モデル重み (`Llama-3.2-1B-Instruct-Q4_K_M.gguf`, SHA-256 `6f85a640...`)・v4d 凍結アンカー・`temp=0.0`・`M3 -> M2 -> SLM -> M1` 契約下で、`CPU_POLITE_BASELINE` vs `IGPU_FULL_OFFLOAD` vs `IGPU_HYBRID_OFFLOAD` を実測比較した。

| プロファイル | 実効設定 | Warmup (ms) | 中央値 (ms) | 平均 (ms) | 最大 (ms) | CPU 平均 / ピーク | v4d 一致率 | サイレント通過 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `CPU_FULL_BASELINE` *(v0.3.3 参考)* | `cpu_full` (`-t 8`, 通常優先度, `-ngl 0`) | — | 10,482.5 | — | 10,929.0 | **86.51% / 100.0%** | 6/6 (100%) | **0** |
| **`CPU_POLITE_BASELINE`** | `cpu_polite` (`-t 2`, `IDLE`, `-ngl 0`) | 16,039.0 | **15,737.0** | 15,872.0 | 16,646.0 | **32.91% / 71.20%** | 6/6 (100%) | **0** |
| **`IGPU_FULL_OFFLOAD`** *(推奨第 1 優先)* | `igpu_vulkan` (`-t 2`, `IDLE`, `-ngl 99`) | 29,091.0 | **25,562.0** | 25,701.3 | 26,461.0 | **14.47% / 50.00%** | **6/6 (100%)** | **0** |
| **`IGPU_HYBRID_OFFLOAD`** | `igpu_vulkan` (`-t 2`, `IDLE`, `-ngl 8`) | 25,459.0 | **25,265.5** | 25,462.3 | 26,262.0 | **21.45% / 78.12%** | **6/6 (100%)** | **0** |

- **最適デフォルト確定 (`IGPU_FULL_OFFLOAD`)**: `Intel(R) UHD Graphics 620` への全層オフロード (`-ngl 99`, `-t 2`, `IDLE_PRIORITY_CLASS`) により、システム全体 CPU 平均負荷を `CPU_POLITE` 比 **-56.0% (`32.91% → 14.47%`)**、`CPU_FULL` 比 **-83.3% (`86.51% → 14.47%`)** まで大幅削減。ピーク CPU も `50.0%` に収まり、**v4d 判定一致率 6/6 (100.0%)・スキーマ適合 6/6・サイレント通過 0 件**を達成した。
- `engine.py` の `auto_igpu_or_polite` は `tools/llama_igpu/llama-completion.exe` を自動検出して `IGPU_FULL_OFFLOAD` へ昇格し、GPU 未配置・初期化失敗時は即座に既存 CPU バイナリ＋`cpu_polite` へ安全フォールバックする。

---

## 3. デーモン CLI (`python -B -m yr_quarantine.daemon`) 検証 & 全 146 標本回帰

- **CLI 整備 (`src/yr_quarantine/daemon.py`)**: `--root`, `--mode once|watch`, `--status`, `--idle-sec`, `--max-cpu`, `--quiet-hours`, `--poll-sec` および `SIGINT`/`SIGTERM` グレースフル停止を実装。
- **手動登録スクリプト (`scripts/install_user_background_task.ps1`)**: ユーザー権限 (`RunLevel=Limited`) のタスク登録/解除/確認用スクリプトを生成済み（自動実行・自動登録は一切未実施）。
- **テスト結果 (`tests/test_daemon_cli_and_igpu_discovery.py` 含む全 25 テスト)**:
  - **25 / 25 PASS (`13.35 s`)**（iGPU 自動検出・CPU フォールバック・`--mode once`・`--status` ブラインド JSON・`watch` グレースフル停止・カナリア漏洩 0 件を全件検証）。
- **全 146 標本リプレイ回帰 (v0.3.2 → v0.3.4)**:
  - Exit Code 分布: **`{0: 131, 10: 8, 11: 4, 12: 1, 13: 2}`**（v0.3.2 と **完全一致 `identical_to_v032: true`**）
  - 合計処理時間: `57.40 s` / クラッシュ: **0** / `20_clean` 誤露出: **0** / ブラインドログ漏洩: **`probes_tested=36, leaks_found=0`**。

---

## 4. 成果物 SHA-256 一覧 & ワークツリー清浄性

ワークツリー清浄性: `STRAY: []`（一時 ZIP・一時 4 箱・`__pycache__` / `*.pyc` / `*.tmp` すべて 0 件）、`tools/llama_igpu/`・`corpus_gov_independent/` (107)・`corpus_pdf_hardening/` (26) 保持済み。

| ファイル | SHA-256 | サイズ |
| :--- | :--- | ---: |
| `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.3_20261208.yaml` *(未改変)* | `fe4c52a0dd6ff6293cba87840ade72da2803a83b90574b8f1313cd66a54e6719` | 4,575 B |
| `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.4_20261209.yaml` | `9d7e1cd728f8504c7022fb2170cbb1924498ba18ba50e4123a1e45217118dac9` | 4,373 B |
| `scripts/bench_bandog_igpu_opencl.py` | `9b328114c92cd4b22d29e915a0c61fc18b7fe693d5812b50664290393393ace6` | 14,637 B |
| `scripts/install_user_background_task.ps1` | `04830c9bab9711826b925a0015c9b2182c6530a5f11fda430b6cab27b64d9bf7` | 3,541 B |
| `src/yr_bandog/engine.py` | `6add9524acc37afa06ecdaaa7c09865bca8d7cbefe71ba593dc9aa79cfd79377` | 19,394 B |
| `src/yr_quarantine/daemon.py` | `592830ddb26252ee801110bc05ec0be9c83e5d5ae7e43958287747c6a5d5cbd0` | 21,881 B |
| `tests/test_daemon_cli_and_igpu_discovery.py` | `1e22f75622019d0fc9bd24093b8becc130ed67e39a9c5840480a29b5bd1cb3ea` | 6,476 B |
| `tools/llama_igpu/llama-completion.exe` | `6f68f608f6028921a25154d6222d95591bda6e5c7042053f0c2064b6bf29800a` | 10,240 B |
| `tools/llama_igpu/ggml-vulkan.dll` | `d4e5398d63a59bb79e0a292e95c8c8f8eed8e39127116ae4851c6c18af780f19` | 43,571,200 B |
| `artifacts/real_igpu_benchmark_report_v034.json` | `fe673bf4750604e40eef2bfc661dd9858c3b641a83b1f8d773b88ce6fd736c97` | 10,386 B |
