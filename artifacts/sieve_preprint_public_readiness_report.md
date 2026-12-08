# YamRail Blind Quarantine Daemon & BanDog Stage 2 — SIEVE・プレプリント・AGPL-3.0 公開最終準備レポート

- **Task ID**: `YR_TASK_AG_SIEVE_EDGE_INJECTION_PREPRINT_AND_AGPL_PUBLIC_PREP_20261209`
- **Date**: `2026-12-09`
- **Repository**: `https://github.com/Yamrail/yr-blind-quarantine-bandog`
- **Current Visibility (Human Gate Maintained)**: **`isPrivate: true` / `visibility: PRIVATE`**（自動 Public 化は未実施）

---

## 1. SIEVE 経路合成事故 & エッジケース注入で露呈・是正した 6 件

| SIEVE ID | 露呈した欠陥 | 実装是正 (`src/`) |
| :--- | :--- | :--- |
| `SIEVE_INT_01` | DL 途中 (`.crdownload`/`.part`/`.tmp`), Office ロック (`~$*`), サイズ変化中ファイルの早掴み誤隔離 | `daemon.py`: `_is_transient_inbox_entry()`＋`_is_entry_stable()` サイズ/mtime 安定待ち |
| `SIEVE_INT_02` | Stage 2 先頭ジョブの連続先取り中断による後続餓死 (HOL Blocking) と無限ループ | `daemon.py`: `(preempt_count, enqueued_at_utc, job_id)` ローテーション＋`max_preempt_retries=5` で安全隔離 |
| `SIEVE_INT_03` | 空・空白・制御/孤立サロゲート・64 KiB 超の抽出スニペットが SLM へ渡る穴 | `daemon.py`: 可視文字検証・サロゲート除去・`MAX_STAGE2_CODE_CHARS=65536` フェイルクローズ |
| `SIEVE_INT_04` | `stage2_pending/` 内の破損 JSON サイドカー・孤立バイナリ・`.receipt.tmp` 未復旧 | `daemon.py`: `recover_stale_quarantine()` 拡張による再起動時自己修復 |
| `SIEVE_INT_05` | 連続 Stage 2 間の `stage2_cooldown_sec` 未強制・出力先 `.bin` 同名衝突 | `daemon.py`: `DEFER_STAGE2_COOLDOWN` 強制＋`_unique_dest_path()` 一意退避 |
| `SIEVE_EDGE_02` | Win32 32bit `DWORD` ラップアラウンド時の 24 日超逆転曖昧性ガード不足 | `scheduler.py`: `compute_win32_idle_elapsed_sec()` 切り出し＋`> 0x7FFFFFFF` フェイルクローズ |

---

## 2. 全テスト・G: 146 標本リプレイ・プレプリント整合性

- **全自動テスト**: **45 / 45 PASS (`31.28 s`)**（既存 36 件 + SIEVE 新規 9 件 `tests/test_sieve_interactions_and_edges.py`）
- **外部アーカイブ (`YR_CORPUS_ROOT`) 参照 146 標本リプレイ**: クラッシュ **0**、`20_clean` 誤露出 **0**、ブラインドログ漏洩 **`probes_tested=36, leaks_found=0`**
- **プレプリント数値整合性**: `paper/PREPRINT_BANDOG_BLIND_QUARANTINE.md`・`paper/main.tex` ともに `artifacts/*.json` 一次データと **100% 一致 (`missing = []`)**

---

## 3. ワーキングツリー & Git 全履歴サニタイズ監査

- **ワーキングツリー (`git grep -i "<LOCAL_USER>"`)**: **0 件**
- **Git 全コミット履歴 (`git log --all -p -i -S "<LOCAL_USER>"`)**: **0 件**
- **非追跡保証**: `.gguf` / `.exe` / `.dll` / G: 退避コーパス / 試し飼い実ディレクトリ 追跡数 **0 件**
- **ワークツリー清浄性**: **`STRAY: []`**

---

## 4. 人間承認用：GitHub Public 公開切替コマンド

```bash
gh repo edit Yamrail/yr-blind-quarantine-bandog --visibility public --accept-visibility-change-consequences
```
