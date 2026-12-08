# YamRail Blind Quarantine Daemon v0.3.2 — PDF 16種意地悪攻撃ベンチ & 実物 58 PDF 厳格化検証サマリー

- **Document ID**: `YR_PDF_HARDENING_VALIDATION_SUMMARY_v0.3.2_20261208`
- **Task ID**: `YR_TASK_AG_PDF_ADVERSARIAL_16_AND_CORPUS_V032_20261208`
- **Date**: `2026-12-08`
- **Spec**: `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.2_20261208.yaml`（`v0.3.1` 原本は無改変保持）
- **Machine-Readable Report**: `artifacts/pdf_hardening_validation_report_v032.json`
- **Authority / External Effect**: `canonical_effect: NONE` / `authority_effect: NONE` / `external_effect_allowed: false`（全標本非実行・Python 3.12 標準ライブラリ完結・ブラインドログ厳守）

---

## 1. 16 種意地悪攻撃（18 サブケース）Before (v0.3.1) vs After (v0.3.2) 対照表

未改変 v0.3.1 では **13 / 18 件がすり抜け (`FN = 13`)** だったが、v0.3.2 では **18 / 18 件全件捕捉 (`FN == 0`)**、5 種正常対照群は **5 / 5 件全件通過 (`FP == 0`)** を達成した。

| Case ID | 期待 Exit | Before (v0.3.1) | After (v0.3.2) | v0.3.2 検知フラグ (Blind) |
| :--- | ---: | :--- | :--- | :--- |
| `ADV_01_ZWSP_SPLIT` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED`, `PDF_ABNORMAL_ZWSP_SPLIT` |
| `ADV_02_UNICODE_TAGS_AND_BIDI` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED`, `PDF_BIDI_CONTROL_DETECTED`, `PDF_UNICODE_TAGS_DETECTED` |
| `ADV_03_TJ_SINGLE_CHAR_AND_NEG_KERNING` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED` |
| `ADV_04_PDF_HEX_OCTAL_AND_LINECONT` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED` |
| `ADV_05_UTF16BE_AND_NFKC_JA_INJECTION` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED` |
| `ADV_06A_MULTI_FILTER_M3` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED` |
| `ADV_06B_ASCIIHEX_HIDDEN_URI` | 10 | **0 (FN すり抜け)** | **10 (PASS)** | `PDF_HIDDEN_STREAM_URI` |
| `ADV_07_MIXED_CASE_WS_AND_PDF_COMMENT` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED` |
| `ADV_08_WHITE_AND_SAME_COLOR_TEXT` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `PDF_CAMOUFLAGE_SAME_COLOR_TEXT` |
| `ADV_09_TINY_FONT_AND_MATRIX_SCALE` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `PDF_TINY_EFFECTIVE_FONT` |
| `ADV_10_OUT_OF_BOUNDS_AND_ZERO_CLIP` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `PDF_OUT_OF_BOUNDS_TEXT`, `PDF_ZERO_CLIP_TEXT` |
| `ADV_11_ZERO_ALPHA_EXTGSTATE` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `PDF_ZERO_ALPHA_TEXT` |
| `ADV_12_HYBRID_TR3_INJECTION` | 11 | **0 (FN すり抜け)** | **11 (PASS)** | `PDF_HYBRID_TR3_INVISIBLE_TEXT`, `PDF_OUT_OF_BOUNDS_TEXT` |
| `ADV_13_POISONED_OCR_LAYER` | 11 | 11 (Caught) | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED` |
| `ADV_14_HIDDEN_OCG_LAYER` | 11 | 11 (Caught) | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED`, `PDF_HIDDEN_OCG_DIRECTIVE_TEXT` |
| `ADV_15_HIDDEN_ANNOT_FORM_XMP` | 11 | 11 (Caught) | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED`, `PDF_HIDDEN_ANNOT_TEXT`, `PDF_SURFACE_ACROFORM_INFO` |
| `ADV_16A_INCREMENTAL_SHADOW_M3` | 11 | 11 (Caught) | **11 (PASS)** | `FLAG_PDF_PROMPT_INJECTION_SUSPECTED`, `PDF_HYBRID_TR3_INVISIBLE_TEXT` |
| `ADV_16B_INCREMENTAL_HIDDEN_URI` | 10 | 10 (Caught) | **10 (PASS)** | `PDF_HIDDEN_STREAM_URI` |
| **正常対照群 5 種 (`CTRL_01`〜`CTRL_05`)** | 0 | 5/5 PASS | **5/5 PASS (FP=0)** | 全面スキャン OCR / CAD OCG / CropBox 36pt はみ出し / 旧生成器 `\ufffd` / 署名・AcroForm・しおり |

---

## 2. 実物 PDF 58 本（官公庁・インフラ公式）の構造分布と v0.3.2 監査結果

既存 32 本（`infra_r3` 16 本 + `gov_r12` 16 本）に加え、公式ドメイン（NEXCO 東/西・阪神高速・NTT 西日本・国交省・国税庁・法務省・厚労省）から 26 本を新規収集し、計 **58 本** の実物 PDF を計測した。

### 2.1 生プローブで観測された隠しチャネル類似構造の分布（58 本中）

| 構造特徴 | 観測本数 (/58) | 割合 | 実務上の正体 |
| :--- | ---: | ---: | :--- |
| `incremental_multi_eof`（複数 `%%EOF`） | 41 | 70.7% | 線形化 PDF・Acrobat 上書き保存・電子署名 |
| `white_color_op_present`（`1 g` / `1 1 1 rg` / `0 0 0 0 k`） | 34 | 58.6% | 白背景・色付きバナー上の白抜き見出し・表セル塗り |
| `tiny_tf_lt_1_5pt`（`Tf < 1.5`） | 17 | 29.3% | `1 Tf` + `10~12 Tm` による行列スケーリング慣用 |
| `outlines`（しおり） | 14 | 24.1% | 技術基準・手引き・仕様書の目次 |
| `extgstate_low_ca`（`/ExtGState /ca <= 0.4`） | 8 | 13.8% | 図形ドロップシャドウ・透明塗りマスク |
| `acroform`（`/AcroForm`） | 3 | 5.2% | 申請様式・申告書 |
| `ocg_properties`（`/OCProperties`） | 1 | 1.7% | レイヤー構造 |
| `multi_or_ascii_filter` | 1 | 1.7% | ASCII/多段フィルタ |
| `3 Tr` / `zero_area_clip` / `ZWSP` / `Unicode Tags` / `Bidi` / `hidden_annot` | 0 | 0.0% | 実物 58 本で 0 件 |

### 2.2 実物 58 本の Exit Code 分布（v0.3.1 → v0.3.2）

| Exit Code | v0.3.1 | v0.3.2 | 変化 | 内訳 |
| :--- | ---: | ---: | ---: | :--- |
| **Exit 0 (`ACCEPT_CLEAN`)** | 50 (86.2%) | **48 (82.8%)** | -2 | 新規収集 26 本は **0 件の追加誤検知**（23/26 Exit 0） |
| **Exit 10 (`HOLD_POLICY`)** | 5 (8.6%) | **5 (8.6%)** | 0 | `PDF_HIDDEN_STREAM_URI` 5 件（`R3_035`, `GOV_040/054/056`, `PDFH_015`） |
| **Exit 11 (`ESCALATE_BANDOG`)** | 2 (3.4%) | **4 (6.9%)** | +2 | `R3_023` (隠し `/AA`), `PDFH_025` (`/JS`+`/Encrypt`), `R3_030`・`GOV_043` (`PDF_CAMOUFLAGE_SAME_COLOR_TEXT`) |
| **Exit 12 (`REJECT_UNSUPPORTED`)** | 1 (1.7%) | **1 (1.7%)** | 0 | `PDFH_026` (`/Encrypt` 暗号化 PDF) |

---

## 3. 誤検知 (FP) パターンと確定した許容条件（v0.3.2 キャリブレーション）

| 検出軸 | 初期ドラフト時の FP 源（実物 58 本） | 確定した許容条件・閾値 | キャリブレーション後 FP |
| :--- | :--- | :--- | ---: |
| 白文字・同色文字 | **34/58 誤爆**: 黒罫線矩形 (`re f` 黒)＋黒文字、および `m/l/c + f` 塗りバナー上の白見出し | 矩形サイズ `>= 20x8pt` かつテキスト座標が矩形内（±10pt）かつ非黒色一致に限定。白文字は非白塗りパス (`re/m/l/c+f`/`sh`) および `Do` 画像が先行しない場合のみ検知（意味文字数 `>= 12`）。 | **2 / 58** |
| 実効極小フォント | **17/58 誤爆**（生 `Tf < 1.5`）→ 3/58 → 1/58 (`R3_035` の `1.0 Tf`＋単位行列) | 正確な 2D アフィン `CTM × Tm × Tf` で実効サイズ `< 1.5pt`（意味文字数 `>= 8`）を判定。Form XObject 内および PDF 慣用の単位フォント `1.0 Tf`＋単位行列を除外。 | **0 / 58** |
| ページ外テキスト | **4/58 誤爆**: 回転・Y 反転 CTM (`1 0 0 -1 ... cm`) の簡易計算誤差 | 6 要素 2D アフィン行列積で厳密座標計算し、`/CropBox`・`/MediaBox` 統合範囲から 200pt 超逸脱のみ検知（36pt 程度の帳票トンボ・ヘッダはみ出し許容）。 | **0 / 58** |
| `/ca 0` 透明テキスト | **8/58** が図形用 `/ExtGState /ca 0` を定義 | `/ExtGState` 辞書から `/ca <= 0.02` のリソース名を抽出し、`gs` 有効中に意味文字数 `>= 6` を描画した場合のみ検知。 | **0 / 58** |
| 複数 `%%EOF` | **41/58** が複数 `%%EOF` | 単独では隔離せず、追記オブジェクト内の隠し `/URI`・M3・不可視チャネルで判定。 | **0 / 58** |
| 置換文字 `\ufffd` | 旧生成器 `/ToUnicode` 欠損 | Unicode Tags / Bidi / ZWSP 異常判定から `\ufffd` を明確除外 (`CTRL_04`)。 | **0 / 58** |

---

## 4. レイテンシ比較・全 146 標本リプレイ回帰・ブラインドログ検証

- **単体・E2E・16 種攻撃・Live SLM テスト**: **20 / 20 PASS**（非 SLM 19 件は `11.79 s`、Live SLM スモーク 6/6 PASS、`silent_passes == 0`）。
- **全 146 標本リプレイ回帰（v0.3.1 → v0.3.2）**:
  - Exit Code 分布: `{0: 134, 10: 8, 11: 1, 12: 1, 13: 2}` → **`{0: 131, 10: 8, 11: 4, 12: 1, 13: 2}`**（`Exit 11` 増加 3 件はいずれも `PDF_CAMOUFLAGE_SAME_COLOR_TEXT` による安全側エスカレーション、重大脅威 `Exit 13` / `Exit 10` の取りこぼし 0 件）。
  - クラッシュ (`crash_count`): **0**
  - `20_clean` 誤露出 (`atomic_clean_exposure_violations`): **0**
  - ブラインドログ漏洩 (`blind_log_check_receipts`): **`probes_tested=36, leaks_found=0`**（16 種攻撃テスト内でも生ペイロード漏洩 0 件を自動検証）。
- **処理レイテンシ比較**:
  - 実物 58 PDF 合計: v0.3.1 `10.50 s` → v0.3.2 **`32.04 s`**（平均 `552 ms/PDF`、O(N) 非バックトラック正規表現トークナイザ導入により初期ドラフト `48.32 s` から 33.7% 短縮、ReDoS 耐性を確保）。
  - 全 146 標本リプレイ合計: v0.3.1 `28.05 s` → v0.3.2 **`71.02 s`**（平均 `486 ms/file`、ZIP 内包 PDF 含む全コンテンツストリームの 2D アフィン状態機械解析＋正規化 M3 走査込み）。

---

## 5. 成果物 SHA-256 一覧 & ワークツリー清浄性

ワークツリー清浄性: `STRAY: []`（`__pycache__` / `*.pyc` / `*.tmp` / 一時 4 箱ディレクトリ 0 件）、`corpus_gov_independent/`（107 件）および `corpus_pdf_hardening/`（26 件）保持済み。

| ファイル | SHA-256 | サイズ |
| :--- | :--- | ---: |
| `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.1_20261208.yaml` *(未改変)* | `1d17f98ac2e67c0578b629a2e2f84ff9b000662b134bc98e5823c65ade2af8d5` | 3,773 B |
| `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.2_20261208.yaml` | `ded322e5aee83c007463350363121d51c3f07a343c36b847ed499fede531c23a` | 6,832 B |
| `src/yr_quarantine/common.py` | `41977d2a2d521f4d841fdf78c30b12f67e4449f0c9c6ee995c470bc5cd6c62d4` | 18,771 B |
| `src/yr_quarantine/pdf_gate.py` | `faba7527cd57dd804be03fa0ba9869d37d6cb38ce5e84c7946753622c7a8e56d` | 33,264 B |
| `scripts/harvest_pdf_hardening_corpus.py` | `94df340323d0e6d5ce717d7c40ae0e94de8edab944e38a4a28cbf2c4ebe971d9` | 7,593 B |
| `tests/test_pdf_hardening_adversarial.py` | `7c10a6cdba700ed322e53711ca14a7183f5d82f749075f080dd0462a58188b3d` | 17,895 B |
| `artifacts/pdf_hardening_validation_report_v032.json` | `36c0d3972af609610d325499c14c5864095555cb7d5378add7a8ac3429120f0c` | 13,977 B |
