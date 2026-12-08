# YamRail Blind Quarantine Daemon — SIEVE 経路合成事故 & エッジケース注入監査サマリー

- **Document ID**: `YR_SIEVE_EDGE_AUDIT_SUMMARY_20261209`
- **Machine-Readable Report**: `artifacts/sieve_edge_audit_report.json`
- **Permanent Regression Suite**: `tests/test_sieve_interactions_and_edges.py` (**9 / 9 PASS**, Total Suite **45 / 45 PASS**)

---

## 1. SIEVE で実際に露呈・是正した 6 件の欠陥

| SIEVE ID | 露呈した経路合成事故・エッジ欠陥 | 実装した是正 (`src/`) | 回帰テスト |
| :--- | :--- | :--- | :--- |
| `SIEVE_INT_01` | ブラウザ DL 途中ファイル (`.crdownload`/`.part`/`.tmp`), Office ロック (`~$*`), サイズ成長中ファイルを早掴みし `Exit 12` 誤隔離するリスク | `daemon.py`: `_is_transient_inbox_entry()` スキップ＋`_is_entry_stable()` サイズ/mtime 安定待ちを導入 | `test_sieve_int_01_partial_write_stability_and_transient_files` |
| `SIEVE_INT_02` | Stage 2 先頭ジョブが連続先取り中断されると後続ジョブが餓死（HOL Blocking）し無限ループ化 | `daemon.py`: `(preempt_count, enqueued_at_utc, job_id)` 順へローテーションし、`max_preempt_retries=5` 到達時は `90_escalated` へ安全隔離 | `test_sieve_int_02_preempt_starvation_bound_and_hol_rotation` |
| `SIEVE_INT_03` | 空・空白のみ・制御文字/孤立サロゲートのみ・極大 (>64 KiB) の抽出スニペットが SLM へ渡り得る穴 | `daemon.py`: 可視文字検証・サロゲート除去・`MAX_STAGE2_CODE_CHARS=65536` 上限でフェイルクローズ隔離＋ブラインドレシート発行 | `test_sieve_int_03_empty_control_surrogate_and_oversized_stage2_code` |
| `SIEVE_INT_04` | `stage2_pending/` 内の破損 JSON サイドカーや孤立バイナリ・`.receipt.tmp` が再起動時に未復旧または例外源となる穴 | `daemon.py`: `recover_stale_quarantine()` および `drain_stage2_queue_once()` を拡張し全孤立・破損状態を安全自己修復 | `test_sieve_int_04_crash_recovery_corrupt_and_orphan_sidecars` |
| `SIEVE_INT_05` | 連続 Stage 2 間の `stage2_cooldown_sec` 未強制、および出力先 `.bin` 同名衝突時の上書きリスク | `daemon.py`: `DEFER_STAGE2_COOLDOWN` 強制および `_unique_dest_path()` 一意サフィックス退避を追加 | `test_sieve_int_05_cooldown_and_dest_collision_safety` |
| `SIEVE_EDGE_02` | Win32 32bit `DWORD` ラップアラウンド時の 24 日超逆転曖昧性ガード不足 | `scheduler.py`: `compute_win32_idle_elapsed_sec()` を切り出し 32bit 符号なし差分＋`> 0x7FFFFFFF` フェイルクローズ (`0.0`) を実装 | `test_sieve_edge_02_win32_dword_wrap_quiet_hours_and_clock_rollback` |

## 2. 追加検証済みエッジケース注入 (Matrix B)
- **`SIEVE_EDGE_01`**: 0B / 1B / マジック途中切れ / NFD・絵文字・ZWSP・BiDi RLO ファイル名 / 読み取り専用 / サブディレクトリ → クラッシュ 0・サブディレクトリ非破壊・ブラインド漏洩 0。
- **`SIEVE_EDGE_03`**: `%PDF-1.7` 偽装・150 段ネスト辞書・265 KiB 単一行・破損 zlib・途中切れ ZIP・巨大不正 UTF-8 DXF → 3 秒以内完走・クラッシュ 0。
- **`SIEVE_EDGE_04`**: SLM 非ゼロ終了・空 stdout・不正 JSON・スキーマ外ラベル → 全件 `unknown` (`valid_schema=False`) フェイルクローズ・サイレント通過 0。
