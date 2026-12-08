# YamRail Blind Quarantine Daemon v0.3.1 — 全 146 標本再リプレイ検証サマリー

- **Document ID**: `YR_BLIND_QUARANTINE_FULL_146_REPLAY_SUMMARY_v0.3.1_20261208`
- **Task ID**: `YR_TASK_AG_V031_PATCH_AND_146_REPLAY_20261208`
- **Date**: `2026-12-08`
- **Spec**: `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.1_20261208.yaml`（`v0.3` 原本は改変せず保持）
- **Machine-Readable Report**: `artifacts/full_146_replay_report_v031.json`
- **Baseline Reference (v0.3)**: `artifacts/full_146_replay_report.json`
- **Authority / External Effect**: `canonical_effect: NONE` / `authority_effect: NONE` / `external_effect_allowed: false`

---

## 1. エグゼクティブサマリー

| 指標 | v0.3 (Baseline) | v0.3.1 (Patched) | 変化 (Delta) | 評価 |
| :--- | ---: | ---: | ---: | :--- |
| 総標本数 | 146 | 146 | 0 | 欠落なし（官公庁 107 + 特殊会社 37 + 合成 PQ 2） |
| **Exit 0 (PASS_CLEAN)** | **113 (77.4%)** | **134 (91.8%)** | **+21 (+14.4 pt)** | 大幅改善（良性外部ハイパーリンクのノイズ解消） |
| **Exit 10 (HOLD_POLICY)** | **29 (19.9%)** | **8 (5.5%)** | **-21 (-72.4%)** | 現場エスカレーション負荷を 72.4% 削減 |
| **Exit 11 (ESCALATE_BANDOG)** | 1 (0.7%) | 1 (0.7%) | 0 | P3 PDF 間接インジェクション検査の誤検知 **0 件** |
| **Exit 12 (REJECT_UNSUPPORTED)** | 1 (0.7%) | 1 (0.7%) | 0 | P2 厳格ホワイトリスト維持（未知バイナリ正当隔離） |
| **Exit 13 (REJECT_CRITICAL_HOSTILE)** | 2 (1.4%) | 2 (1.4%) | 0 | 重大脅威の検出後退なし |
| 未捕捉クラッシュ (`crash_count`) | 0 | 0 | 0 | PASS |
| `20_clean` 誤露出 (`atomic_clean_exposure_violations`) | 0 | 0 | 0 | PASS |
| ブラインドログ漏洩 (`leaks_found / probes_tested`) | 0 / 36 | 0 / 36 | 0 | PASS |
| 単体 + E2E + Live SLM テスト | 15/15 PASS | 18/18 PASS | +3 (v0.3.1 新規) | PASS |

---

## 2. Exit Code 分布比較（v0.3 → v0.3.1）

### 2.1 コーパスグループ別

| グループ | 標本数 | v0.3 分布 | v0.3.1 分布 | 変化 |
| :--- | ---: | :--- | :--- | :--- |
| `gov_r12` (官公庁・自治体) | 107 | `0`: 78, `10`: 28, `12`: 1 | `0`: **99**, `10`: **7**, `12`: 1 | `Exit 10 → 0`: **21 件** |
| `infra_r3` (特殊会社・インフラ) | 37 | `0`: 34, `10`: 1, `11`: 1, `13`: 1 | `0`: 34, `10`: 1, `11`: 1, `13`: 1 | 変化なし（全件妥当） |
| `synth_pq` (合成 Power Query) | 2 | `0`: 1, `13`: 1 | `0`: 1, `13`: 1 | 変化なし（全件妥当） |
| **合計** | **146** | **`0`: 113, `10`: 29, `11`: 1, `12`: 1, `13`: 2** | **`0`: 134, `10`: 8, `11`: 1, `12`: 1, `13`: 2** | **-21 エスカレーション** |

### 2.2 トラック別

| トラック | 標本数 | v0.3 分布 | v0.3.1 分布 | 変化の要因 |
| :--- | ---: | :--- | :--- | :--- |
| `OOXML_EXCEL` | 59 | `0`: 54, `10`: 3, `13`: 2 | `0`: **57**, `13`: 2 | P1: 良性 `http/https/mailto` ハイパーリンク 3 件が `Exit 0` + `FLAG_EXTERNAL_HYPERLINK_HTTP` へ分離 |
| `OOXML_WORD` | 13 | `0`: 7, `10`: 6 | `0`: **13** | P1: 良性外部ハイパーリンク 6 件が `Exit 0` へ分離（`attachedTemplate` 等の自動通信は依然 `Exit 10`） |
| `OOXML_POWERPOINT` | 5 | `0`: 3, `10`: 2 | `0`: **5** | P1: 良性外部ハイパーリンク 2 件が `Exit 0` へ分離 |
| `ARCHIVE_ZIP` | 19 | `0`: 4, `10`: 14, `12`: 1 | `0`: **14**, `10`: **4**, `12`: 1 | P1: 内包 Office の良性ハイパーリンク 10 件が `Exit 0` へ分離。残存 `Exit 10` 4 件は正当保留 |
| `PDF` | 32 | `0`: 27, `10`: 4, `11`: 1 | `0`: 27, `10`: 4, `11`: 1 | P3: 隠しストリーム `/URI` 4 件は `Exit 10` 維持。M3 間接インジェクション誤検知 0 件 |
| `OLE2_EXCEL` | 18 | `0`: 18 | `0`: 18 | 変化なし |

---

## 3. v0.3.1 残存非ゼロ (12 件) の全量監査

v0.3.1 で `Exit 0` 以外となった全 12 件は、いずれも仕様上正当な保留・エスカレーション・拒否である。

| Specimen ID | Track | Exit | 根拠フラグ (Blind Flags) | 妥当性判定 |
| :--- | :--- | ---: | :--- | :--- |
| `GOV_GOV_010_ce582513` | `ARCHIVE_ZIP` | 10 | `INNER:FLAG_EXTERNAL_HYPERLINK_HTTP`, `INNER:LIVE_EXTERNAL_RELATIONSHIP` | 正当（P1: 非ハイパーリンク自動取得リレーションを検知） |
| `GOV_GOV_038_29327113` | `ARCHIVE_ZIP` | 10 | `INNER:FLAG_EXTERNAL_HYPERLINK_HTTP`, `INNER:PDF_HIDDEN_STREAM_URI` | 正当（P3: ZIP 内 PDF の隠しストリーム `/URI`） |
| `GOV_GOV_053_0355e812` | `ARCHIVE_ZIP` | 10 | `INNER:FLAG_EXTERNAL_HYPERLINK_HTTP`, `INNER:PDF_HIDDEN_STREAM_URI` | 正当（P3: ZIP 内 PDF の隠しストリーム `/URI`） |
| `GOV_GOV_055_d8ef20e0` | `ARCHIVE_ZIP` | 10 | `INNER:FLAG_EXTERNAL_HYPERLINK_HTTP`, `INNER:PDF_HIDDEN_STREAM_URI` | 正当（P3: ZIP 内 PDF の隠しストリーム `/URI`） |
| `GOV_GOV_040_a6f13dca` | `PDF` | 10 | `PDF_HIDDEN_STREAM_URI` | 正当（P3: PDF 隠しストリーム `/URI`） |
| `GOV_GOV_054_c71cea15` | `PDF` | 10 | `PDF_HIDDEN_STREAM_URI` | 正当（P3: PDF 隠しストリーム `/URI`） |
| `GOV_GOV_056_4606c4fd` | `PDF` | 10 | `PDF_HIDDEN_STREAM_URI` | 正当（P3: PDF 隠しストリーム `/URI`） |
| `R3_035_5ca7ca645d` | `PDF` | 10 | `PDF_HIDDEN_STREAM_URI` | 正当（P3: PDF 隠しストリーム `/URI`） |
| `R3_023_0c2f250da2` | `PDF` | 11 | `PDF_HIDDEN_STREAM_AA` | 正当（PDF 隠しストリーム `/AA`） |
| `GOV_GOV_057_23b89665` | `ARCHIVE_ZIP` | 12 | `CP932_ZIP_MEMBER_DETECTED`, `INNER:UNSUPPORTED_OR_REJECTED_MAGIC:UNKNOWN_BINARY` | 正当（P2: 許可外の未知バイナリを厳格隔離） |
| `R3_002_a103cea63d` | `OOXML_EXCEL` | 13 | `COMPOUND_VBA_AND_LIVE_EXTERNAL_REL`, `OOXML_VBA_PROJECT_PRESENT`, `FLAG_EXTERNAL_HYPERLINK_HTTP` | 正当（VBA + 外部リレーション複合脅威を維持） |
| `SYNTH_PQ_LIVE_EXTERNAL_IO` | `OOXML_EXCEL` | 13 | `POWER_QUERY_LIVE_EXTERNAL_IO` | 正当（Power Query 外部 I/O 拒否を維持） |

---

## 4. パッチ別検証結果 (P1〜P4)

- **P1 (`P1_OOXML_HYPERLINK_SEPARATION`)**:
  - 単体テスト (`test_p1_ooxml_hyperlink_separation`) にて、良性 `http/https/mailto` ハイパーリンクが `Exit 0` + `FLAG_EXTERNAL_HYPERLINK_HTTP`、UNC/file ハイパーリンクが `Exit 10`、`ms-msdt:`/`javascript:` が `Exit 13`、自動通信系 `attachedTemplate` が `Exit 10`、VBA+外部リンク複合が `Exit 13` となることを確認。
  - 全 146 標本リプレイで `Exit 10` を `29 → 8`（-72.4%）へ削減しつつ、`GOV_GOV_010_ce582513` の真の自動通信リレーションおよび `R3_002_a103cea63d` の VBA 複合脅威は取りこぼし 0 件で検知を維持。
- **P2 (`P2_ZIP_BENIGN_AUX_ALLOWLIST`)**:
  - 単体テスト (`test_p2_zip_benign_aux_allowlist_and_exec_blocklist`) にて、マジック検証済み PNG/JPEG および安全なテキスト（UTF-8/CP932・NUL なし）が `Exit 0` + `FLAG_ZIP_BENIGN_AUX_FILE`、実行拡張子（`.exe`/`.ps1`/`.lnk` 等）および MZ/PE・ELF・LNK マジック偽装が `Exit 13`、未知バイナリが `Exit 12` となることを確認。
  - 全 146 標本リプレイで `GOV_GOV_057_23b89665` の未知バイナリは正当に `Exit 12` を維持。
- **P3 (`P3_PDF_STRICT_URI_AND_M3_INJECTION_SCAN`)**:
  - 単体テスト (`test_p3_pdf_strict_hidden_uri_and_flate_indirect_prompt_injection`) にて、FlateDecode 圧縮 PDF ストリーム内に隠蔽された間接プロンプトインジェクション（英語・日本語）が `FLAG_PDF_PROMPT_INJECTION_SUSPECTED` + `Exit 11` で検出され、かつブラインドログに一切の本文が出力されないことを確認。
  - 全 146 標本（単独 PDF 32 件＋ZIP 内包 PDF 群）で誤検知 **0 件**。
- **P4 (`P4_LARGE_ZIP_PERF_OPTIMIZATION`) & M3 バイト事前フィルタ最適化**:
  - `router.py` からの `zstat` 引き渡しによる ZIP 二重パース排除と `pdf_gate.py` の正規表現モジュールレベル事前コンパイルを適用。
  - さらに P3 の全 PDF ストリーム M3 スキャンに伴う CPU 負荷に対し、C 実装高速部分文字列プレフィルタ（ASCII 小文字＋UTF-8 キーワード）を `common.py` に導入したことで、全 146 標本の合計処理時間を初期実装時の `93.3 s` から **`28.05 s`** まで短縮（v0.3 ベースライン `24.43 s` 比 `+3.61 s` の軽微なオーバーヘッドで全 PDF 間接インジェクション走査を常時稼働）。
  - カテゴリ別合計レイテンシ（v0.3 → v0.3.1）:
    - `OOXML`: `9903.6 ms → 9923.2 ms`（+19.6 ms、ほぼ不変）
    - `OLE2_EXCEL`: `879.1 ms → 775.5 ms`（-103.6 ms）
    - `ARCHIVE_ZIP`: `7617.0 ms → 9129.8 ms`（+1512.8 ms、内包 PDF の M3 走査追加分。`GOV_GOV_010_ce582513` (7.96 MB) は `1110.35 ms → 1091.18 ms` と改善、`GOV_GOV_005_759f29a4` (11.29 MB) は `2015.63 ms → 2396.87 ms`）
    - `PDF`: `6032.0 ms → 8217.9 ms`（+2185.9 ms、全 32 件の FlateDecode 展開＋M3 走査追加分。11.64 MB の `R3_037_fb8458895d` のみ `1108.49 ms` で 1 秒超過）
  - 1 秒超スパイク (`latency_spikes_gt_1000ms`): 3 件（最大 2.40 s、すべて 7.9〜11.6 MB 級の大型ファイル）。
