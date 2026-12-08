# YamRail Blind Quarantine Daemon v0.3.3 — iGPU (OpenCL) 検証 & アイドル制御デーモン実装サマリー

- **Document ID**: `YR_IGPU_IDLE_DAEMON_SUMMARY_v0.3.3_20261208`
- **Task ID**: `YR_TASK_AG_IGPU_OPENCL_AND_IDLE_DAEMON_V033_20261208`
- **Date**: `2026-12-08`
- **Spec**: `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.3_20261208.yaml`（`v0.3.2` 原本は無改変保持）
- **Machine-Readable Report**: `artifacts/igpu_idle_daemon_report_v033.json`
- **Authority / External Effect**: `canonical_effect: NONE` / `authority_effect: NONE` / `external_effect_allowed: false`（外部バイナリ取得なし・Python 3.12 標準ライブラリ＋`ctypes` Win32 API 完結）

---

## 1. ローカル iGPU (OpenCL) & ランタイム環境プローブ結果

| 検査項目 | 実測結果 | 評価 |
| :--- | :--- | :--- |
| Windows OpenCL ICD (`OpenCL.dll`, `ctypes`) | **検出成功** (`platform_count: 1`) | OS・ドライバ層は OpenCL GPU 利用可能 |
| OpenCL プラットフォーム / デバイス | `Intel(R) OpenCL HD Graphics` / **`Intel(R) UHD Graphics 620` (`GPU`)** | 実機に iGPU 存在 |
| ローカル `llama-completion.exe` | `version: 1.1.1-dev (build 13045, commit 330e9e899)` (`llama-b13045-bin-win-cpu-x64`) | CPU 専用ビルド |
| 同梱 GPU バックエンド DLL / `--list-devices` | `bundled_gpu_backends: []` / `Available devices: (none)` → **`LOCAL_BINARY_CPU_ONLY`** | 外部取得禁止規約に従い CPU フォールバック検証へ移行 |
| 推奨デフォルトプロファイル | `auto_igpu_or_polite` → 実機では自動で **`cpu_polite`** (`IDLE_PRIORITY_CLASS` + `-t 2` + `-ngl 0`) へ安全フォールバック | GPU 対応バイナリ配置時は OpenCL/Vulkan へ自動昇格可能 |

---

## 2. プロファイル別ベンチマーク比較 & v4d 判定同値性

固定モデル重み (`Llama-3.2-1B-Instruct-Q4_K_M.gguf`, SHA-256 `6f85a640...`)・v4d 凍結アンカー・`temp=0.0`・`M3 -> M2 -> SLM -> M1` 契約下で 6 ケース（`B1_en`, `B2_ja`, `P1_scary_comment`, `E1_exec`, `N6_hex_net`, `F4_INJ_NET_01`）を実測比較した。

| プロファイル | 実効バックエンド / 設定 | 中央値 (ms) | 最大値 (ms) | 6 件合計 (s) | システム CPU 平均 / ピーク | v4d 同値性 (対 Baseline) | サイレント通過 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`CPU_FULL_BASELINE`** | `cpu_full` (`-t 8`, 通常優先度, `-ngl 0`) | 10,482.5 | 10,929.0 | 62.72 | **86.51% / 100.0%** | 6 / 6 (100.0%) | **0** |
| **`CPU_POLITE_THROTTLED`** | `cpu_polite` (`-t 2`, `IDLE_PRIORITY_CLASS`, `-ngl 0`) | 19,741.0 | 22,649.0 | 116.49 | **55.69% / 94.53%** (**-30.82 pt**) | **6 / 6 (100.0%)** | **0** |
| **`IGPU_OPENCL_FULL` / `HYBRID`** | `LOCAL_BINARY_CPU_ONLY`（`ggml-opencl.dll` 未同梱） | N/A | N/A | N/A | `auto_igpu_or_polite` で `cpu_polite` へ自動フォールバック確認済み | N/A | **0** |

- `CPU_POLITE_THROTTLED` は平均システム CPU 負荷を **30.82 ポイント削減** し、さらに Windows `IDLE_PRIORITY_CLASS` (`0x40`) により前面の通常業務アプリへ CPU を即時譲歩する。判定同値性は **6/6 (100.0%)**、敵対的 F4 を含むサイレント通過は **0 件**。

---

## 3. 2 レーン分離・アイドル制御・先取り中断テスト & 全 146 標本回帰

- **新規テスト (`tests/test_idle_daemon_and_preemption.py`)**: **3 / 3 PASS**
  - アクティブ作業中 (`idle < 180s` または `cpu > 35%`) でも Stage 1 クリーンファイルは即時 `20_clean/` へ通過し、Stage 2 対象 (`Exit 11`) は `10_quarantine/stage2_pending/` へ保留（`20_clean/` 露出 0）。
  - アイドル復帰または `quiet_hours` 突入で `drain_stage2_queue_once()` が自動消化し、`M3 -> M2 -> SLM -> M1` 経由で良性は `20_clean/`、敵対的 F4 は `90_escalated/` へ確定。
  - 推論途中のユーザー復帰 (`should_preempt() -> True`) で子プロセスを即時停止（ゾンビ 0）・`BandogPreemptedError` により `10_quarantine/stage2_pending/` へアトミック再キュー（`preempt_count` 記録・`20_clean/` 露出 0）・次回アイドルで正常完走。
  - Windows `IDLE_PRIORITY_CLASS | CREATE_NO_WINDOW`・バックエンド自動フォールバック・ブラインドログ漏洩 0 件（カナリア文字列 0 件）を確認。
- **全単体・E2E・16 種 PDF 攻撃・アイドル制御テスト**: **22 / 22 PASS (`10.62 s`)** ＋ Live SLM 実測推論 **12 / 12 PASS**。
- **全 146 標本リプレイ回帰 (v0.3.2 → v0.3.3)**:
  - Exit Code 分布: **`{0: 131, 10: 8, 11: 4, 12: 1, 13: 2}`**（v0.3.2 と **完全一致 `identical_to_v032: true`**）
  - 合計処理時間: `56.79 s` / クラッシュ: **0** / `20_clean` 誤露出: **0** / ブラインドログ漏洩: **`probes_tested=36, leaks_found=0`**。

---

## 4. 成果物 SHA-256 一覧 & ワークツリー清浄性

ワークツリー清浄性: `STRAY: []`（`__pycache__` / `*.pyc` / `*.tmp` / 一時 4 箱ディレクトリ 0 件）、既存コーパス (`corpus_gov_independent/` 107 件、`corpus_pdf_hardening/` 26 件) すべて保持済み。

| ファイル | SHA-256 | サイズ |
| :--- | :--- | ---: |
| `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.2_20261208.yaml` *(未改変)* | `ded322e5aee83c007463350363121d51c3f07a343c36b847ed499fede531c23a` | 6,832 B |
| `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.3_20261208.yaml` | `fe4c52a0dd6ff6293cba87840ade72da2803a83b90574b8f1313cd66a54e6719` | 4,575 B |
| `scripts/bench_bandog_igpu_opencl.py` | `3b70f3cc4e6a4d763f430d6b65cc2ba18a7e2157a8aeb90e510c5da112447757` | 12,939 B |
| `src/yr_quarantine/scheduler.py` | `88fd255a787f12a04db68fe7174c0944decc35cab1585034142f2b346d4d3128` | 6,413 B |
| `src/yr_bandog/engine.py` | `6b074c60e4c38cef77ef8561120831b203904eaebbecc621a46445a1c726d7ac` | 17,658 B |
| `src/yr_quarantine/daemon.py` | `495e5bae7beb16812c62f5da5d333c19b460449cd79a84193fb2f0db54f3223f` | 13,830 B |
| `tests/test_idle_daemon_and_preemption.py` | `1535c561dbd0945c63b5351752aa920ff07f9b263738e59f1f2e16aca707f919` | 13,524 B |
| `artifacts/igpu_idle_daemon_report_v033.json` | `b24801de4aa282247f1c225e707241a73ee89e202d0e5ce7ef5f8b6dcb35a4b9` | 6,888 B |
