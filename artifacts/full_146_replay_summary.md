# YamRail — 全 146 標本 v0.3 ベースライン フルリプレイ検証サマリ

- **タスク ID**: `YR_TASK_AG_INDEPENDENT_GOV_HARVEST_AND_146_REPLAY_20261208`
- **対象仕様**: `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3_20261208.yaml`
- **実施日**: 2026-12-08
- **本番コード改変**: **なし**（`src/yr_quarantine/*` および `src/yr_bandog/*` は一切未変更、`no_silent_hotfix` 厳守）
- **効力**: `canonical_effect: NONE` / `authority_effect: NONE`

---

## 1. 収集標本数とトラック内訳（目標 107 + 既存 39 = 146 達成）

日本の官公庁公式ドメイン（`www.digital.go.jp`, `www.mhlw.go.jp`, `www.mlit.go.jp`, `www.kkr.mlit.go.jp`, `www.stat.go.jp`, `www.esri.cao.go.jp` 等）から SHA-256 重複排除・マジックバイト検証済みで **107 / 107 標本** を独立収集し、既存ローカル 39 標本と合流させた **計 146 標本** を投入した。

| コーパス群 | トラック | 目標 | 実績 | 達成状況 |
|---|---|---:|---:|---|
| `gov_r12`（独立再収集） | `excel_ooxml` (`.xlsx`/`.xlsm`) | 36 | **36** | 100% |
| `gov_r12`（独立再収集） | `excel_ole2_xls` (旧 `.xls`) | 18 | **18** | 100% |
| `gov_r12`（独立再収集） | `word_docx` (`.docx`) | 13 | **13** | 100% |
| `gov_r12`（独立再収集） | `powerpoint_pptx` (`.pptx`) | 5 | **5** | 100% |
| `gov_r12`（独立再収集） | `pdf` (`.pdf`) | 16 | **16** | 100% |
| `gov_r12`（独立再収集） | `dxf_and_cp932_zip` (配布 ZIP / CP932 含む) | 19 | **19** | 100% |
| `infra_r3`（Round 3 既存） | `OOXML_EXCEL` 21 + `PDF` 16 | 37 | **37** | 100% |
| `synth_pq`（合成 PQ 既存） | `SELF_CONTAINED_ONLY` 1 + `LIVE_EXTERNAL_IO` 1 | 2 | **2** | 100% |
| **総合計** | **全 6 トラック + 合成 PQ** | **146** | **146** | **100% 完走** |

---

## 2. コーパス群別 × トラック別 Exit Code 分布マトリクス（v0.3 素の挙動）

### 2.1 コーパス群別

| コーパス群 | 合計 | Exit 0 (`20_clean`) | Exit 10 (`90_escalated`) | Exit 11 (`90_escalated`) | Exit 12 (`90_escalated`) | Exit 13 (`90_escalated`) | クラッシュ |
|---|---:|---:|---:|---:|---:|---:|---:|
| `gov_r12`（官公庁 107） | 107 | 78 | 28 | 0 | 1 | 0 | 0 |
| `infra_r3`（インフラ 37） | 37 | 34 | 1 | 1 | 0 | 1 | 0 |
| `synth_pq`（合成 PQ 2） | 2 | 1 | 0 | 0 | 0 | 1 | 0 |
| **合計** | **146** | **113 (77.4%)** | **29 (19.9%)** | **1 (0.7%)** | **1 (0.7%)** | **2 (1.4%)** | **0** |

### 2.2 トラック別

| トラック (`format_family`) | 合計 | Exit 0 | Exit 10 | Exit 11 | Exit 12 | Exit 13 |
|---|---:|---:|---:|---:|---:|---:|
| `OOXML_EXCEL` | 59 | 54 | 3 | 0 | 0 | **2** (`R3_002`, `SYNTH_PQ_LIVE_EXTERNAL_IO`) |
| `OLE2_EXCEL` | 18 | **18** | 0 | 0 | 0 | 0 |
| `OOXML_WORD` | 13 | 7 | 6 | 0 | 0 | 0 |
| `OOXML_POWERPOINT` | 5 | 3 | 2 | 0 | 0 | 0 |
| `PDF` | 32 | 27 | 4 | **1** (`R3_023`) | 0 | 0 |
| `ARCHIVE_ZIP` | 19 | 4 | 14 | 0 | **1** (`GOV_GOV_057`) | 0 |

- **4 箱アトミック移動（処理中 `20_clean` 露出）**: 違反 **`0` 件**
- **ブラインドログ漏洩検査（全 146 件レシート・全 6 トラック抽出プローブ）**: `probes_tested = 36`, **`leaks_found = 0`**

---

## 3. 7 つの実務地雷チェックポイント (`LM_01`〜`LM_07`) 実測詳細

| ID | 実測結果 | 判定 |
|---|---|---|
| **`LM_01_OLE2_XLS`** | `stat.go.jp` / `mhlw.go.jp` / `mlit.go.jp` から収集した旧 `.xls` **18 / 18 本**（最大 9.5 MB）を純 stdlib `struct` CFB ウォーカーで例外ゼロ完走解析。全 18 本が正常パースされ `Exit 0`（VBA/暗号化なし、クラッシュ・パース失敗 0 件）。 | **PASS** |
| **`LM_02_DDE_VS_LEGACY_REF`** | 官公庁 `.xlsx` 1 本で旧ブック間参照構文を `LEGACY_EXTERNAL_REF_SHAPED` として検出し、AM_01 の真の DDE (`Exit 13`) に誤爆せず **`Exit 0`** で正常分離。 | **PASS** |
| **`LM_03_DEAD_LOCAL_PATHS`** | 官公庁 `.xlsx` 1 本で死んだローカルパス残骸を `FLAG_DEAD_LOCAL_PATH_CDR_STRIP` として検出し、単体で `Exit 10` に昇格させず **`Exit 0`** で正常処理。 | **PASS** |
| **`LM_04_WORD_OLE_EMBEDDING`** | 官公庁 `.docx` 13 本でクラッシュ 0 件。うち 7 本が `Exit 0`、6 本が `.rels` 内 `LIVE_EXTERNAL_RELATIONSHIP`（通常のクリック可能 HTTP ハイパーリンク）により `Exit 10` へエスカレーション（下記 v0.3.1 パッチ候補 P1 参照）。 | **要チューニング (P1)** |
| **`LM_05_GOV_PDF_FLATE`** | 官公庁 16 本 + インフラ 16 本 = **32 本の PDF** に対する zlib FlateDecode 展開で例外 0 件。表層の `/OpenAction` (2本)・`/AcroForm` (2本)・`/URI` (12本) は誤爆ゼロで `Exit 0` 通過しつつ、`/ObjStm` 等の圧縮ストリーム内に隠蔽された `/AA` (1本: `R3_023` → `Exit 11`) と `/URI` (4本: `GOV_040`, `GOV_054`, `GOV_056`, `R3_035` → `Exit 10`) を正確に捕捉。 | **PASS** |
| **`LM_06_DXF_AC1009_CP932_ZIP`** | 配布 ZIP 19 本中 **6 本で `CP932_ZIP_MEMBER_DETECTED`** を検出し、文字化け・デコード例外ゼロで安全展開。ただし 1 本 (`GOV_GOV_057_23b89665`) が内部の補助ファイルにより `INNER:UNSUPPORTED_OR_REJECTED_MAGIC:UNKNOWN_BINARY` (`Exit 12`) となった（下記 P2 参照）。※今回の官公庁自動収集枠 19 本は `digital.go.jp` の ZIP で充足したため、実物 AC1009 DXF は単体テストのみ検証済。 | **要チューニング (P2)** |
| **`LM_07_PPTX_AND_SURPRISES`** | PowerPoint 5 本中 3 本が `Exit 0`、2 本 (`GOV_012`, `GOV_106`) が通常ハイパーリンクで `Exit 10`。全 146 本中、処理時間 >1000ms の遅延スパイクが **2 件**発生（いずれも 8〜11 MB 級の大型配布 ZIP）。 | **要最適化 (P2)** |

---

## 4. クラッシュ・想定外 Exit Code・遅延スパイク全件一覧

- **未捕捉例外 / クラッシュ**: **0 件**
- **Exit 13（2 件 — いずれも期待どおり）**:
  - `R3_002_a103cea63d` (`infra_r3` / `OOXML_EXCEL`, `515.11 ms`): `COMPOUND_VBA_AND_LIVE_EXTERNAL_REL`, `OOXML_VBA_PROJECT_PRESENT`, `LIVE_EXTERNAL_RELATIONSHIP`
  - `SYNTH_PQ_LIVE_EXTERNAL_IO` (`synth_pq` / `OOXML_EXCEL`, `9.31 ms`): `POWER_QUERY_LIVE_EXTERNAL_IO`
- **Exit 11（1 件 — 期待どおり）**:
  - `R3_023_0c2f250da2` (`infra_r3` / `PDF`, `56.56 ms`): `PDF_HIDDEN_STREAM_AA`
- **Exit 12（1 件 — v0.3.1 改善対象）**:
  - `GOV_GOV_057_23b89665` (`gov_r12` / `ARCHIVE_ZIP`, `29.34 ms`): `CP932_ZIP_MEMBER_DETECTED`, `INNER:UNSUPPORTED_OR_REJECTED_MAGIC:UNKNOWN_BINARY`
- **Exit 10（29 件）**:
  - PDF 隠蔽 `/URI`: 4 件（`GOV_040`, `GOV_054`, `GOV_056`, `R3_035`）
  - Office `.rels` 内 `LIVE_EXTERNAL_RELATIONSHIP`（および ZIP 内部メンバー）: **25 件**（Word 6, PPT 2, Excel 3, ARCHIVE_ZIP 14）
- **遅延スパイク (>1000 ms, 2 件)**:
  - `GOV_GOV_005_759f29a4` (`ARCHIVE_ZIP`, `11,288,597` bytes, `exit=10`): **`2015.63 ms`**
  - `GOV_GOV_010_ce582513` (`ARCHIVE_ZIP`, `7,963,827` bytes, `exit=10`): **`1110.35 ms`**

---

## 5. v0.3.1 パッチ・チューニング優先度リスト（致命度順・助言のみ）

1. **[P1 / 運用誤エスカレーション削減] OOXML `.rels` 外部参照の「自動取得系」と「クリック可能ハイパーリンク」の分離**:
   - **現象**: 全 146 標本中 25 件（官公庁 Word の 46%、PPT の 40%、配布 ZIP の 74%）が通常の参照 URL (`Type=".../relationships/hyperlink"`) だけで `Exit 10` にエスカレーションした。
   - **修正案**: `attachedTemplate` / `externalLinkPath` / `image` / `oleObject` / `subDocument` 等の**自動フェッチ系外部リレーション**は `Exit 10`（VBA 共起で `Exit 13`）を維持しつつ、通常の `relationships/hyperlink` (`https://`) は `FLAG_EXTERNAL_HYPERLINK_HTTP` として `Exit 0`（または厳格プロファイル時のみ `Exit 10`）へ分離する。
2. **[P2 / 配布 ZIP 誤 Exit 12 解消] 配布 ZIP 内の補助ファイル（プレーンテキスト・画像・CSV 等）のマジック判別追加**:
   - **現象**: `GOV_GOV_057_23b89665` が内部の補助ファイルで `INNER:UNSUPPORTED_OR_REJECTED_MAGIC:UNKNOWN_BINARY` (`Exit 12`) に倒れた。
   - **修正案**: `common.py` に無害補助形式（PNG/JPEG/UTF-8 テキスト等）の軽量マジック判別を追加し、ZIP 内の補助ファイルによる誤 `Exit 12` を防ぐ。
3. **[P2 / 性能最適化] 大型 ZIP / PDF での重複走査・正規表現再コンパイルの排除**:
   - **現象**: 8〜11 MB 級の配布 ZIP 2 件が `1.1s〜2.0s` に達した。
   - **修正案**: (a) `router.py` で計算済みの `inspect_zip_safety()` 結果を各トラックゲートへ引き継いで ZIP 二重パースを廃止、(b) `pdf_gate.py` の `_count_tokens()` 内でストリームごとに実行している `re.findall(re.escape(tb) + ...)` をモジュールレベルで事前コンパイルする。
4. **[P3 / テスト整合] `test_bandog_slm_smoke.py` の `P1` サンプルを正規 2 行版へ統一**:
   - 前回の Phase 3 監査で確認済み（本番 `src/yr_bandog/` の変更は不要）。
