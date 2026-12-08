# YamRail Blind Quarantine Daemon & BanDog Stage 2 — 最終出荷受入サマリー (v0.3.4/RC1)

- **Task ID**: `YR_TASK_AG_G_ARCHIVE_PILOT_QA_SONNET_GH_PRIVATE_20261209`
- **Date**: `2026-12-09`
- **Base Spec**: `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.4_20261209.yaml`
- **Sonnet Final Shipment Verdict**: **`GO`** (`Critical: 0`, `High: 0`)

---

## 1. 実物コーパス外部アーカイブ退避実績 (Phase 0)

| 項目 | 実測値 |
| :--- | :--- |
| 退避件数合計 | **173 ファイル** (`corpus_gov_independent`: 107, `corpus_pdf_hardening`: 27, `corpus_infra_r3`: 37, `corpus_synth_pq`: 2) |
| 総サイズ | **188,647,877 B** (`179.9 MiB`) |
| 2 段階 SHA-256 照合一致率 | **173 / 173 (100.0%, `verified_fail: 0`)** |
| 台帳 (`CORPUS_ARCHIVE_MANIFEST.json`) SHA-256 | `581135b520e7d855b92a70a01d26afae65153dc42d0d5e94f1fcf4d54f055c7a` |
| リポジトリ内実物コーパス残存 | **0 件**（`corpus_gov_independent/`, `corpus_pdf_hardening/` を照合後削除済み、`YR_CORPUS_ROOT` 経由で 146 標本リプレイ完走確認済） |

---

## 2. 本機試し飼い（ローカル 4 箱パイロット）結果 (Phase 1)

- **使用バックエンド**: `igpu_vulkan`（`Vulkan0: Intel(R) UHD Graphics 620`, `-ngl 99`, `-t 2`, `IDLE_PRIORITY_CLASS` 自動認識）
- **Scenario A (アクティブ中即時パス)**: 正常 PDF + 正常 Excel -> **`33.4 ms`** で `20_clean/` へ即時通過
- **Scenario B (決定論隔離)**: `ADV_01_ZWSP_SPLIT` PDF + Exit 13 `.xlsm` -> **`44.0 ms`** で `90_escalated/` へ隔離、`20_clean/` 誤露出 **0**
- **Scenario C (実機 iGPU Stage 2 + 先取り中断/再開 + グレースフル停止)**:
  - アクティブ時 `DEFER_USER_ACTIVE` -> アイドル復帰で実機 UHD 620 Vulkan 起動 -> 2s 時点でユーザー復帰先取り中断 (`PREEMPTED_REQUEUED`, `2.20 s`, **ゾンビプロセス 0**, `20_clean/` 露出 **0**) -> 次回アイドルで自動再実行完走 (`28.88 s`, CPU **`26.3%`**, `final_label=formatting_only` -> `20_clean/`) + `watch` グレースフル停止 **PASS**
- **ブラインド漏洩検査**: 7 カナリア文字列・全レシート・`--status` 出力で **0 件** (`artifacts/pilot_acceptance_report_v034.json`)
- **手動起動コマンド**:
  - 状態確認: `.\scripts\check_pilot_status.ps1`
  - 手動常駐開始: `.\scripts\start_pilot_daemon.ps1`

---

## 3. 多面的出荷前検収結果 (Phase 2)

- **全テストスイート**: **36 / 36 PASS**（既存 25 件＋Sonnet 是正 PoC 11 件、`28.88 s`）
- **外部アーカイブ (`YR_CORPUS_ROOT`) 参照 146 標本リプレイ**: クラッシュ **0**、`20_clean` 誤露出 **0**、ブラインドログ漏洩 **`probes_tested=36, leaks_found=0`**
- **AST インポート検査 (`src/`)**: Python 3.12 標準ライブラリ以外のサードパーティ import **0 件**
- **秘密情報・個人ローカル絶対パス検査 (`git ls-files`)**: **0 件**（全追跡対象クリーン）

---

## 4. 実 Sonnet CLI 独立監査 & 反証・是正サマリー (Phase 3)

- **実行環境**: ローカル Claude CLI (`2.1.335 (Claude Code)`) 経由で実 `sonnet` モデルを実行（捏造なし）。
- **Round 1 (`artifacts/sonnet_audit_raw_round1.md`)**: 計 24 件（High 9・Medium 9・Low 6）の敵対的指摘を受領。
- **トリアージ内訳 (`artifacts/sonnet_audit_rebuttal_and_fixes.md`)**:
  - `ACCEPT_AND_FIX`: **17 件**（H1〜H9 全 9 件すべてに実コード是正＋PoC 単体テストを適用、M1〜M9 の主要項目および H5 の `\d+ \d+ obj` 256 KiB アンカー＋RFC 1950 zlib フェイルクローズガードまで完結）
  - `REBUT_WITH_EVIDENCE`: **7 件**（設計上の意図的フェイルクローズ境界・実測 146 標本根拠・OS 権限境界で反証）
  - `DEFER_TO_ROADMAP`: **2 件**（旧 BIFF8 XLM レコードパーサ、override レシートの PKI/HMAC 署名鍵管理 -> v0.4）
- **Round 2 最終確認 (`artifacts/sonnet_audit_round2_verdict.md`)**:
  - **Critical: 0** / **High: 0** / **Final Shipment Verdict: `GO`**

---

## 5. GitHub Private Repository 格納証跡 (Phase 4)

| 項目 | 実測確認値 |
| :--- | :--- |
| Repository | `https://github.com/Yamrail/yr-blind-quarantine-bandog` |
| `nameWithOwner` | `Yamrail/yr-blind-quarantine-bandog` |
| `isPrivate` | **`true`**（push 直前 `gh repo view` 実測確認済） |
| `visibility` | **`PRIVATE`** |
| 初回コード格納 Commit SHA | `a8f33597e628fa32787c30cb02d6ce702a3cd59e` |
| 追跡ファイル数 / 最大ファイルサイズ | 54 ファイル（＋本サマリー計 55 ファイル） / 最大 **60.6 KB**（`.gguf`/`.exe`/`.dll`/実物コーパス/秘密情報 **0 件**） |

---

## 6. 主要成果物 SHA-256 一覧 & ワークツリー清浄性

ワークツリー清浄性: `STRAY: []`（`__pycache__` / `*.pyc` / `*.tmp` / 一時 4 箱ディレクトリ 0 件）。

| ファイル | SHA-256 | サイズ |
| :--- | :--- | ---: |
| `README.md` | `044588506e1a1e689af32ef5b5fefa0564e7da6b84752021c45d63f0deb65ab7` | 6,637 B |
| `.gitignore` | `ce8b877b90689310060e3538629b9719d8e4c27b0282953fe0f3de21a070d7c5` | 500 B |
| `scripts/start_pilot_daemon.ps1` | `129c8200011a5b261950cd3fd073ebb53c24e2aa7442768be7061e472e875df3` | 905 B |
| `scripts/check_pilot_status.ps1` | `2f8c4520b01a7ef2d014ae606b1c228e8cadb1578b69ea384bb7283c429899f6` | 551 B |
| `scripts/install_user_background_task.ps1` | `d96dfc088f781f12de2337190c3be3d5cdbde4d285cb3d90dd2c9561da1a1e94` | 3,882 B |
| `artifacts/pilot_acceptance_report_v034.json` | `6ae3476d6c59d7a9e4fe58e38f2bc80df02631fc3576c42582b0cdf56366e542` | 2,299 B |
| `artifacts/pre_shipment_qa_bundle.md` | `9cdea7e65026f4d5fffe5f56f75c393d2501d780722466071cfa5ea6c480409e` | 3,158 B |
| `artifacts/sonnet_audit_raw_round1.md` | `321b03cd48d470592472c2a6b1af0c06d527e45512bfaa78daf5e897c59649bb` | 10,830 B |
| `artifacts/sonnet_audit_rebuttal_and_fixes.md` | `d687a88104057381ce0d09589a613e91f72ecddf65817c9e8aadb4d1ad94da08` | 9,628 B |
| `artifacts/sonnet_audit_round2_verdict.md` | `420e810311753088714647390294d47c9f932d579505d775d74d7bb7dd8eced8` | 10,157 B |
| `tests/test_sonnet_audit_fixes.py` | `4736c775fac0638de154d4823af627980b13d3915d91e69a0a10bc8342483269` | 10,032 B |
