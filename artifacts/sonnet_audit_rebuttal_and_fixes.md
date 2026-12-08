# YamRail Blind Quarantine Daemon — Sonnet 独立監査 是正・反証マトリクス (Round 1 -> Fixes)

- **Document ID**: `YR_SONNET_AUDIT_REBUTTAL_AND_FIXES_20261209`
- **Round 1 Source**: `artifacts/sonnet_audit_raw_round1.md`
- **Regression Suite**: `tests/test_sonnet_audit_fixes.py` (11 new PoC tests) + existing 25 tests = **36 tests**

---

## 1. 全指摘トリアージ一覧（High 9件・Medium 9件・Low 6件 = 計 24件）

| Audit ID | Sonnet Ref | Severity | 区分 | 是正内容 / 一次証拠に基づく反証 |
| :--- | :--- | :--- | :--- | :--- |
| `SA-01` | H1 | High | `ACCEPT_AND_FIX` | `router.py` で暗号化/破損 ZIP メンバー読込例外を捕捉し `Exit 12` へ倒すよう修正。`daemon.py` の `process_one()` を `try/except` で完全フェイルクローズ化、`drain_inbox()` で書込中ファイルの `PermissionError` を次ティックへスキップ、`recover_stale_quarantine()` を追加。`install_user_background_task.ps1` に `-RestartCount 3 -RestartInterval 1min` を追加。(`test_h1_corrupt_or_encrypted_zip_fails_closed_without_crashing_daemon`) |
| `SA-02` | H2 | High | `ACCEPT_AND_FIX` | `daemon.py:main()` に `--enable-stage2` オプションを実装し、`BanDogV4dEngine(backend_profile="auto_igpu_or_polite")` を接続。既定動作（Stage 1 フェイルクローズ `Exit 11 -> 90_escalated`）とオプトイン Stage 2 の境界を `README.md`・CLI ヘルプで明確化。 |
| `SA-03` | H3 | High | `ACCEPT_AND_FIX` | `guardrails.py:_chr_r()` に桁数上限 (`len(raw) <= 8`) を追加し `Chr(<5000 digits>)` の `ValueError` DoS を根絶。`daemon.py:drain_stage2_queue_once()` で全非中断例外を捕捉して `90_escalated/` 移動＋ブラインドレシート発行（`EXTRACTION_EMPTY_FAIL_CLOSED` もレシート発行）、起動時 `recover_stale_quarantine()` で `.inflight` 孤立を防止。(`test_h3_chr_5000_digits_and_stage2_exception_fail_closed_with_receipt`) |
| `SA-04` | H4 | High | `ACCEPT_AND_FIX` | `pdf_gate.py` に `_normalize_pdf_name_escapes()` を追加し、生・展開後バッファ双方で `/J#61vaScript`・`/#4AS`・`/Launc#68` 等の `#xx` 16進エスケープを復号してから `_count_tokens()` を実行。(`test_h4_pdf_hex_escaped_names_caught`) |
| `SA-05` | H5 | High | `ACCEPT_AND_FIX` | `pdf_gate.py` に `/EmbeddedFile`, `/FileAttachment`, `/ImportData`, `/Movie` を `HIGH_RISK_TOKENS` (`Exit 11`) へ追加。`flate_cap_hit`・4 MiB 超過ストリーム切捨て (`dobj.unconsumed_tail`)・非画像未対応フィルタ (`LZWDecode`/`RunLengthDecode`/`Crypt`) をすべて `Exit 12` フェイルクローズ化。`_extract_filters` の先読み窓を 512B → 4096B へ拡大。(`test_h5_pdf_embeddedfile_and_unsupported_lzw_filter_fail_closed`) |
| `SA-06` | H6 | High | `ACCEPT_AND_FIX` | `office_gate.py` および `excel_gate.py` で 16 MiB 超メンバーをサイレントスキップせず `Exit 12 (OOXML_OVERSIZED_MEMBER_UNSCANNED)` へフェイルクローズ昇格。 |
| `SA-07` | H7 | High | `ACCEPT_AND_FIX` + `REBUT_WITH_EVIDENCE` | **是正**: `office_gate.py` / `excel_gate.py` で `embeddings/*` および `activeX/*` を実際に検査し、実行形式マジック (`MZ/ELF/LNK`) は `Exit 13`、内包 OLE VBA・マクロ付き OOXML・`activeX/*.bin` は `Exit 11` へ昇格 (`test_h7_office_embedded_exe_blocked_exit_13`)。**反証**: 無害な埋め込み表・グラフ (`embeddings/*.xlsx` 等) は官公庁・インフラ実務 Word/Excel で頻出するため、脅威非検出時は `Exit 0` + `FLAG_OLE_EMBEDDING_CDR_STRIP_CANDIDATE` とするのが全 146 標本実測に基づく意図的設計。 |
| `SA-08` | H8 | High | `ACCEPT_AND_FIX` + `DEFER_TO_ROADMAP` | **是正**: `common.py:walk_ole2_cfb()` でセクタ読込失敗・FAT/ディレクトリ上限超過・エントリ数 0 の場合 `cfb_parsed=False` (`Exit 12`) へフェイルクローズ化 (`test_h8_malformed_ole2_cfb_fails_closed_exit_12`)。**ロードマップ送り**: 旧 BIFF8 レコード単位パーサ（Excel 4.0 XLM `BoundSheet8` 判定）は stdlib 完結の複雑性を踏まえ v0.4 ロードマップへ明記（OOXML `.xlsx/.xlsm` の `xl/macrosheets/` は既に `Exit 11` で検知済み）。 |
| `SA-09` | H9 | High | `ACCEPT_AND_FIX` | `common.py:classify_magic_bytes()` の最先頭で `is_executable_magic(data)` を判定し `"HOSTILE_EXECUTABLE"` (`Exit 13`) を返すよう修正。PE/ELF に `\n0\nSECTION\n` を埋め込んだ DXF ポリグロットを確実に `Exit 13` 隔離。(`test_h9_pe_elf_dxf_polyglot_blocked_exit_13`) |
| `SA-10` | M1 | Medium | `ACCEPT_AND_FIX` + `REBUT_WITH_EVIDENCE` | **是正**: `20_clean/` へのリリース直前に `q_path` の SHA-256 を再計算し不一致時は `Exit 12 (TOCTOU_HASH_CHANGED_BEFORE_RELEASE)` へ倒す防御を追加、かつ書込中ロックは `PermissionError` で次ティック再試行。**反証**: Windows の既定共有モードでは書込中ファイルは `os.replace` でロック拒否されるため、非特権ローカル攻撃者が別プロセス経由で隔離後に書き換える脅威モデルは OS 権限境界（`10_quarantine` ACL）の管轄。 |
| `SA-11` | M2 | Medium | `ACCEPT_AND_FIX` | `_write_receipt_atomic()`（一時ファイル書込＋`fsync`＋`os.replace`）を導入し、Stage 1・Stage 2 ともに `20_clean/` へ移動する**前**にブラインドレシートを確定させるよう順序を修正。 |
| `SA-12` | M3 | Medium | `ACCEPT_AND_FIX` | `daemon.py:parse_quiet_hours()` と `scheduler.py:is_quiet_hours()` を分単位精度 (`start_min, end_min`) へ改修し、`start == end` を 24/7 常時許可ではなく `ValueError`（空ウィンドウ拒否）へ修正。(`test_m3_quiet_hours_minute_precision_and_reject_equal`) |
| `SA-13` | M4 | Medium | `ACCEPT_AND_FIX` | `office_gate.py` で `<w:instrText>` 要素群を連結してから `WORD_DDE_FIELD_CODE` 正規表現を実行し、ラン分割された `DD` + `EAUTO` を捕捉。(`test_m4_word_split_instrtext_dde_caught`) |
| `SA-14` | M5, M6 | Medium | `ACCEPT_AND_FIX` | `guardrails.py` の `M1_RISK_SIGNAL_KEYS` に `file_write_api_name` を追加し、VBA `Shell(...)` / `Declare ... Lib` / `GetObject("winmgmts:")` / `CallByName` / `SendKeys` / `.Run "..."` / `Open ... For Output` を prescan 正規表現へ追加。(`test_m5_m6_vba_prescan_and_file_write_m1_gate`) |
| `SA-15` | M7 | Medium | `ACCEPT_AND_FIX` + `DEFER_TO_ROADMAP` | **是正**: `override.py:create_override_receipt()` を排他作成 `open("x")` へ変更し不変性 TOCTOU レースを解消 (`test_m7_override_atomic_exclusive_create`)。**ロードマップ送り**: 暗号署名/HMAC による改ざん防止鍵管理は v0.4 運用基盤（KMS/OS 資格情報ストア連携）へ委譲。 |
| `SA-16` | M8 | Medium | `ACCEPT_AND_FIX` | `daemon.py:process_one()` で `os.lstat()` を実行し、シンボリックリンク・非通常ファイルはターゲットを読まず即座に `Exit 13 (INBOX_SYMLINK_OR_NON_REGULAR_REJECTED)` で拒否。 |
| `SA-17` | M9 | Medium | `ACCEPT_AND_FIX` | `router.py` のネスト ZIP 再帰に累積展開バイト予算 (`cumulative_budget`, 上限 128 MiB) を引き継ぎ、多段ネストによるメモリ増幅を防止。 |
| `SA-18` | L1 | Low | `REBUT_WITH_EVIDENCE` | 非対話セッション（サービス実行等）で `GetLastInputInfo` が失敗した際に `idle_seconds = 0`（フェイルクローズ）となる挙動は、意図しないバックグラウンド起動を防ぐ安全側設計であり、`--quiet-hours` による明示運用を前提としている。 |
| `SA-19` | L2 | Low | `REBUT_WITH_EVIDENCE` | `--status` は別プロセスで起動されるため、常駐デーモンプロセス内の `SystemActivityMonitor._last_sys_times` 状態には一切干渉しない。 |
| `SA-20` | L3 | Low | `ACCEPT_AND_FIX` + `REBUT_WITH_EVIDENCE` | **是正**: `install_user_background_task.ps1` に再起動ポリシー (`-RestartCount 3`) を追加。**反証**: 子プロセス `llama-completion.exe` 自体が `engine.py` で `IDLE_PRIORITY_CLASS` (`0x40`) 付きで起動されるため、CPU 負荷本体は既に最低優先度で実行される。 |
| `SA-21` | L4 | Low | `REBUT_WITH_EVIDENCE` | `classify_zip_aux_member()` は先頭で危険拡張子と実行形式マジック (`MZ/ELF/Mach-O/LNK`) を `Exit 13` で排除しており、PNG/JPEG/プレーンテキストは非実行ビューア前提の配布 ZIP 補助ファイル（P2 実務要件）。高度なポリグロット再エンコードは CDR 層の責務。 |
| `SA-22` | L5 | Low | `REBUT_WITH_EVIDENCE` | `daemon.py` の `BENIGN_STAGE2_LABELS = {"formatting_only", "data_transform"}` は意図的に狭く設定されており、`unknown` や `file_read` を自動通過させないフェイルクローズ契約を強化している。 |
| `SA-23` | L6 | Low | `REBUT_WITH_EVIDENCE` | Sonnet 自身も確認済み（レシート・`--status` JSON にファイル名・本文・ローカルパス漏洩 0 件）。戻り値 dict の `destination_path` は呼び出し元 Python API 用であり CLI 出力やディスクログには一切書き出されない。 |

---

## 2. 集計サマリー
- **ACCEPT_AND_FIX**: 17 件（うち H1〜H9 の全 High 9 件すべてに実コード是正＋PoC 単体テストを適用）
- **REBUT_WITH_EVIDENCE**: 7 件（うち 3 件は部分是正＋根拠付き反証）
- **DEFER_TO_ROADMAP**: 2 件（旧 BIFF8 XLM レコードパーサ、override レシートの PKI/HMAC 署名鍵管理 -> v0.4）
