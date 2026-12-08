# YamRail Blind Quarantine Daemon v0.3.4 — 出荷前多面検収バンドル (Pre-Shipment QA Bundle)

- **Document ID**: `YR_PRE_SHIPMENT_QA_BUNDLE_v0.3.4_20261209`
- **Date**: `2026-12-09`
- **Target Spec**: `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.4_20261209.yaml`

---

## Axis 1: 機能・回帰テスト
- 単体・E2E・16種PDF意地悪攻撃 (18サブケース `FN==0`, 5対照群 `FP==0`)・アイドル制御/先取り中断・CLI/iGPU 自動検出: **25 / 25 PASS**
- 実機 iGPU (`Vulkan0: Intel(R) UHD Graphics 620`) ベンチマーク: `IGPU_FULL_OFFLOAD (-ngl 99, -t 2, IDLE)` にて CPU 平均負荷 **14.47%**（`CPU_POLITE` 32.91% 比 -56.0%）、v4d 一致率 **6/6 (100%)**、サイレント通過 **0**。
- 本機試し飼い（ローカル 4 箱パイロット `artifacts/pilot_acceptance_report_v034.json`）:
  - Scenario A（アクティブ中即時パス）: **33.4 ms** -> `20_clean/`
  - Scenario B（決定論隔離: `ADV_01` PDF + Exit 13 `.xlsm`）: **44.0 ms** -> `90_escalated/`、`20_clean` 露出 0
  - Scenario C（実機 iGPU Stage 2 + 推論 2s 時点先取り中断 -> ゾンビ 0 -> アトミック再キュー -> 次回アイドル完走 `28.88 s`, CPU `26.3%` + watch グレースフル停止）: **PASS**
- 外部アーカイブ (`YR_CORPUS_ROOT`) 参照での全 146 標本リプレイ回帰: `Exit 0: 131, 10: 8, 11: 4, 12: 1, 13: 2`（v0.3.2 以降完全一致、クラッシュ 0）。

## Axis 2: セキュリティ・ブラインド契約
- ブラインドログ漏洩検査: 全 6 トラック 36 プローブ + パイロット 7 カナリア + CLI `--status` / `--mode once` 出力 = **LEAKS: 0**
- 攻撃耐性: Zip Slip / パストラバーサル (`Exit 13`)、Zip Bomb AND 述語、巨大 PDF 線形時間 O(N) 非バックトラックトークナイザ、4 箱アトミック移動 (`os.replace`, 処理中 `20_clean` 露出 0)、`M3 -> M2 -> SLM -> M1` 単調性不変。

## Axis 3: コード健全性・可搬性・Git 衛生
- `src/` AST インポート検査: Python 3.12 標準ライブラリ以外のサードパーティ import = **0 件**
- 秘密情報・個人ローカル絶対パススキャン: 全 49 追跡対象ファイルで **0 件**（`scripts/bench_bandog_igpu_opencl.py` の一時パス参照を `YR_RELEASE_META_JSON` 環境変数へ浄化済み）
- バイナリ・第三者コーパス物理分離:
  - 実物コーパス 173 ファイル (`188.6 MB`) を外部アーカイブへ 100% SHA-256 照合退避し、ワークスペース内の実物ディレクトリを削除済み。
  - `.gitignore` で `*.gguf`, `*.bin`, `*.exe`, `*.dll`, `tools/llama_igpu/`, `bandog_runtime_local/`, 実物コーパス, 4 箱, `__pycache__/` を厳格除外。
  - 追跡予定最大ファイルサイズ: **60.6 KB**（GitHub 10 MiB 目安を大幅に下回る）。

## Axis 4: 運用ドキュメント
- ルート `README.md` 整備済み（4 箱契約、iGPU/CPU フォールバック、`YR_CORPUS_ROOT`、手動試し飼いランチャー `scripts/start_pilot_daemon.ps1` / `scripts/check_pilot_status.ps1`、任意タスク登録 `scripts/install_user_background_task.ps1`）。
