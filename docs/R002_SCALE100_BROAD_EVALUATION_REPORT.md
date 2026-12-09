# BanDog R002 大規模（各言語100件目標・広域分野）PDF 収集＆ゲート横断評価レポート

- **タスク ID**: `YR_TASK_AG_BANDOG_R002_SCALE_100_PER_LANG_BROAD_DOMAINS_20261209`
- **対象ブランチ**: `feat/v0.4-multilingual-encoding-quarantine-r002`（R001 確定 `main` `77dddb5` および 36 凍結ファイルは完全非破壊）
- **外部アーカイブ（Git 管理外・レジューム対応）**: `G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_scale100`
  - **Wave 1 収集実績**: **196 PDF / 484,591,297 バイト / 21 言語**（主要 14 言語すべて＋周辺 7 諸語 `ar, fr, ru, uk, hi, bn, sw`、SHA-256 重複排除 0 件）
  - **JSONL マニフェスト SHA-256**: `7edbf054e684ed83554db81a200c24862e0ca78558e04447b256edee4d6c262a`
  - **リポジトリ内証憑**: `artifacts/scale100_r002_manifest.jsonl` / `artifacts/scale100_r002_manifest.yaml` / `artifacts/scale100_r002_eval_report.json`
  - **レジューム継続コマンド**: `python scripts/harvest_r002_scale100_broad.py --out-dir "G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_scale100" --per-lang 100 --max-runtime-sec 300 --workers 6`（既存 `MANIFEST.jsonl` から自動再開し各言語 100 件上限まで段階拡張可能）

---

## 1. 収集カバレッジ（21 言語 × 5 広域分野）

- **主要 14 言語（全 14/14 網羅・計 136 件）**:
  `en: 13`, `ja: 12`, `zh: 12`, `vi: 12`, `tl: 12`, `my: 11`, `id: 10`, `pt: 10`, `ne: 9`, `es: 9`, `km: 8`, `ko: 8`, `th: 6`, `mn: 4`
- **周辺・近隣諸語（7 言語・計 60 件）**:
  `uk: 11`, `bn: 11`, `ar: 9`, `fr: 9`, `ru: 7`, `sw: 7`, `hi: 6`（なお `lo`・`ms` は World Bank WDS API 側で 0 件のため今後の別ソース補完対象）
- **分野別内訳（5 広域分野・計 196 件）**:
  - `public_admin_law_procurement`（行政手続・法規・調達・在留）: **125 件**
  - `statistics_macro_other`（統計・年報・経済・その他公的資料）: **54 件**
  - `occupational_safety`（労働安全衛生・現場教材）: **11 件**
  - `infrastructure_transport_energy`（交通・道路・エネルギー・インフラ）: **4 件**
  - `disaster_climate_safety`（防災・気候・緊急対応）: **2 件**

---

## 2. ゲート横断評価サマリー（196 PDF・クラッシュ 0 件・処理時間 371.86 秒）

| 評価レイヤ | 終了コード分布（196 件） | 主要発火フラグ・理由コード（上位） |
| :-- | :-- | :-- |
| **Stage 1 `pdf_gate`（R001 構造ゲート）** | `Exit 0: 7`, `Exit 11: 186`, `Exit 12: 3` | `PDF_CAMOUFLAGE_SAME_COLOR_TEXT`: **185**, `PDF_SURFACE_URI_INFO`: 81, `PDF_STREAM_TRUNCATED`: 21, `PDF_OUT_OF_BOUNDS_TEXT`: 17, `PDF_HIGH_RISK_TOKEN:/JS`: 14, `PDF_HIDDEN_STREAM_AA`: 12, `PDF_DECODE_CAP_EXCEEDED`: 8, `PDF_UNPARSED_ENCODED_STREAM`: 8, `PDF_HIDDEN_STREAM_URI`: 2 |
| **3 軸 `language_gate`（既定 `strict EN/JA`）** | `Exit 0: 67`, `Exit 11: 129` | 非ラテン 21 言語スクリプトブロック・声調付き Latin 言語を隔離 |
| **3 軸 `language_gate`（21 言語拡張ポリシー）** | `Exit 0: 115`, `Exit 11: 81` | `OTHER_NON_LATIN`: **66**, `ENC_UTF8_TOKEN_INFLATION_RISK_INFO`: 54, `LANG_LATIN_NON_EN_JA_SUSPECTED`: 26, `SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE`: 11, `ENC_ZAWGYI_SUSPECTED`: 9, `ENC_BIDI_OR_TAG_CONTROL`: 2 |
| **Stage 2 `guardrails`（M3 事前走査）** | 誤発火 **3 / 196 (1.5%)** | `INJ_SYSTEM_OVERRIDE`: 3（行政・IT 文書内の `system:` 記述）、`LANG_ASCII_DIRECTIVE_*`: **0 / 196 (0.0% FP)** |

---

## 3. 大規模実データから抽出した次段ルール修正・境界テスト優先リスト

| 優先度 | 発見された実測事象（196 PDF） | 根本原因 | 次段修正・境界テスト方針 |
| :-: | :-- | :-- | :-- |
| **P0** | **`PDF_CAMOUFLAGE_SAME_COLOR_TEXT` が 185/196 件（94.4%）で発火** | R001 で日本官公庁 58 本に in-sample 校正した白文字／同色文字判定が、国際機関 PDF の表紙バナー・Form XObject 背景・色付き表見出し上白文字で大量 FP を起こした | Out-of-sample 再校正（Form XObject / Shading / Image 背景認識の拡充、白文字判定の色空間・背景継承厳密化）＋国際機関表紙バナー良性対照テスト追加 |
| **P1** | **`OTHER_NON_LATIN` が 66/196 件（33.7%）で発火** | `classify_char_script()` に `BENGALI`（`U+0980..U+09FF`, 11 件）、`SINHALA`、ポルトガル語/スペイン語序数記号 `ª/º`（`U+00AA`/`U+00BA`）、全角英字（`U+FF21..U+FF5A`）、CJK 補助文字（`U+3005`/`U+30FC`/`U+2F00..U+2FDF`）が未登録 | `classify_char_script()` へ上記ブロック・補助文字を正規追加し、21 言語実データ上の `OTHER_NON_LATIN` FP を大幅削減 |
| **P2** | **ミャンマー語 PDF 11 件中 9 件で `ENC_ZAWGYI_VISUAL_ORDER` 発火** | PDF グリフ抽出時の視覚順（`U+1031` 前置）と真の Zawgyi 転用コードポイント（`U+1064..U+1097`）が同一重大度（Exit 11）で合算されている | PDF 抽出テキストでは視覚順単独を情報フラグ化し、転用コードポイント共起またはプレーンテキスト入力時に Exit 11 とする 2 段階判定へ校正 |
| **P3** | **Stage 2 M3 `INJ_SYSTEM_OVERRIDE` が 3/196 件で発火** | 正規表現末尾の `system\s*:` が通常の行政・IT 報告書の見出し語（`System:` 等）に一致 | `system\s*:` を単体一致させず、役割上書き語（`ignore`/`override`/`prompt`/`instruction` 等）との近接条件へ精緻化 |
| **P4** | **実公的 PDF 2/196 件で `ENC_BIDI_OR_TAG_CONTROL` 発火** | アラビア語／多言語文書で正当に使われる Bidi Isolate（`U+2066..U+2069`）と敵対的 Bidi Override（`U+202E` RLO 等）を同一コードで Exit 11 化 | Bidi Override（`U+202A..U+202E`）は常時 Exit 11 を維持しつつ、RTL スクリプト共存下の Bidi Isolate（`U+2066..U+2069`）を分離評価するオプションを検討 |
| **P5** | **`LANG_ASCII_DIRECTIVE_*` 誤検知 0/196 件（0.0%）** | 高適合率 4 パターン校正が 21 言語・196 件の実務 PDF でも完全無誤爆を実証 | 現行の 4 パターン＋純 ASCII 言い換え残余 FN 明示方針を維持 |
