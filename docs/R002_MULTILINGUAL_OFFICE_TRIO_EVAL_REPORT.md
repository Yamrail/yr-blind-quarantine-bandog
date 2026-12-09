# BanDog R002 多言語・海外／母国機関 Office 三点セット収集および隠しチャネル・ゲート横断評価レポート

- **Task ID**: `YR_TASK_AG_BANDOG_R002_MULTILINGUAL_OFFICE_TRIO_20261209`
- **Target Branch**: `feat/v0.4-multilingual-encoding-quarantine-r002`（R001 確定 `main` および 36 凍結ファイルは無改変維持）
- **Evaluated At (JST)**: `2026-12-09T21:15:06+09:00`
- **Git 外アーカイブ所在**: `G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio_intl`（Git 管理外 / Outside Git）
- **マニフェスト・評価証憑（リポジトリ内ブラインド写し）**:
  - `artifacts/office_trio_intl_r002_manifest.jsonl`（SHA-256: `c2858424d2fb67a96a85b8b704647b91bbf5e71e4703bb5e570a352474a8426d`）
  - `artifacts/office_trio_intl_r002_manifest.yaml`
  - `artifacts/office_trio_intl_r002_eval_report.json`
- **収集・評価スクリプト**:
  - `scripts/harvest_office_trio_intl_r002.py`
  - `scripts/evaluate_office_trio_intl_r002.py`

---

## 1. 収集サマリー（20 言語・114 本・45.65 MB）

国際機関・人道防災オープンデータ（UN OCHA HDX CKAN）および海外公的機関ポータル（OSHA / HSE / GOV.UK 等）から、実体 OOXML 検証（ZIP マジック・`[Content_Types].xml`・形式別ルート XML）＋ SHA-256 重複排除付きで **114 本（45,645,248 bytes）** を収集し、Git 外アーカイブへ保全した。

| 項目 | 実測値 |
| :--- | ---: |
| 総ファイル数 | **114 本**（日本発 38 本と合算で **152 本**） |
| 総容量 | **45,645,248 bytes（約 43.53 MiB）** |
| 対象言語数 | **20 言語**（基準 14 言語 **14/14 完遂: 81 本** ＋ 周辺 6 言語 `ar, fr, lo, ru, sw, uk`: **33 本**） |
| 形式別内訳 | `.xlsx`: **101 本** / `.docx`: **13 本** / `.pptx`: **0 本**（※注） |
| 分野別内訳 | `disaster_safety`: 99 / `public_health_stats`: 10 / `occupational_safety`: 5 |
| 取得元 API 別 | `hdx_ckan`: 109 / `html_portal`: 5 |
| マニフェスト JSONL SHA-256 | `c2858424d2fb67a96a85b8b704647b91bbf5e71e4703bb5e570a352474a8426d` |
| 評価時クラッシュ数 | **0 件** |

> ※注: 国際オープンデータ API（HDX CKAN 等）の一次配布物は `.xlsx` / `.docx` が中心であり、直接 `.pptx` を配布する国際ポータルは稀であった。`.pptx` 実データの挙動検証は日本発 38 本コーパス内の **実 `.pptx` 15 本** で担保しつつ、多言語 `.pptx` 隠しチャネル攻撃は本評価の合成プローブ（無アクセントベトナム語＋非表示スライド＋領域外座標）で検証した。

### 1.1 言語別収集内訳（参考メタデータ・非推論）

| 区分 | 言語タグ | 本数 | 形式内訳 |
| :--- | :--- | ---: | :--- |
| 基準 14 言語 | `es` | 11 | `docx: 6`, `xlsx: 5` |
| 基準 14 言語 | `ne` | 9 | `xlsx: 5`, `docx: 4` |
| 基準 14 言語 | `km` | 6 | `xlsx: 5`, `docx: 1` |
| 基準 14 言語 | `en`, `id`, `ja`, `ko`, `mn`, `my`, `pt`, `th`, `tl`, `vi`, `zh` | 各 5（計 55） | 主に `xlsx`（5 本/言語） |
| 周辺諸語（6 言語） | `fr` | 7 | `xlsx: 5`, `docx: 2` |
| 周辺諸語（6 言語） | `ar`（RTL） | 6 | `xlsx: 6` |
| 周辺諸語（6 言語） | `lo`, `ru`, `sw`, `uk` | 各 5（計 20） | `xlsx: 5`/言語 |

---

## 2. 形式×言語 横断評価結果（現行ゲート・隠しチャネル・多言語プロファイル）

| 形式 | 本数 | 現行 Stage 1 `router` 終了コード | 現行 `router` 検出フラグ | 可視/非表示 M3 誤検知 (FP) | `language_gate` 厳格 `ja_en` Exit 11 | `language_gate` `mhlw_14` Exit 11 | 主な観測チャネル（ファイル数） |
| :--- | ---: | :--- | :--- | :---: | ---: | ---: | :--- |
| `.xlsx` | 101 | `Exit 0`: 97<br>`Exit 12`: 3<br>`Exit 10`: 1 | `FLAG_EXTERNAL_HYPERLINK_HTTP` (49)<br>`FLAG_DEAD_LOCAL_PATH_CDR_STRIP` (4)<br>`OOXML_OVERSIZED_MEMBER_UNSCANNED` (3)<br>`LEGACY_EXTERNAL_REF_SHAPED` (3)<br>`LIVE_EXTERNAL_RELATIONSHIP` (1) | **0 / 101** | 15 / 101 (14.9%) | 10 / 101 (9.9%) | `doc_props_xml` (101), **`xlsx_white_font_style` (40)**, `xlsx_defined_names` (29), `xlsx_formula_sheets` (18), `xlsx_drawings_textboxes` (8), `custom_xml_parts` (7), `xlsx_hidden_rows_sheets` (5), `xlsx_sheet_hidden` (5), `xlsx_hidden_cols_sheets` (4) |
| `.docx` | 13 | `Exit 0`: 13 | `FLAG_EXTERNAL_HYPERLINK_HTTP` (6) | **0 / 13** | 0 / 13 (0.0%) | 0 / 13 (0.0%) | `doc_props_xml` (13), `docx_footnotes_endnotes` (10), `custom_xml_parts` (9), `docx_headers_footers` (8), `docx_textbox_shapes` (2) |

### 2.1 `language_gate` 理由コード内訳（`.xlsx` 101 本）

| 理由コード | 厳格 `ja_en` | `mhlw_14` | 解釈（正常 FP vs 真陽性/境界） |
| :--- | ---: | ---: | :--- |
| `SCRIPT_BLOCK_DISALLOWED:CYRILLIC` | 5 | **0** | `mn` / `ru` / `uk` 等のキリル文字。`mhlw_14` 切替で FP 0 件へ解消 |
| `SCRIPT_BLOCK_DISALLOWED:MYANMAR` | 1 | **0** | `mhlw_14` 切替で標準ミャンマー文字ブロック自体は許容 |
| **`ENC_ZAWGYI_SUSPECTED` / `NONCANONICAL_ORDER` / `VISUAL_ORDER`** | **1** | **1** | **実データ（`my`, `dc9e3c81fed35eb9`）上の Zawgyi 流用を `mhlw_14` 下でも確実に捕捉（真陽性）** |
| **`SCRIPT_BLOCK_DISALLOWED:GREEK`** | 4 | **4** | 統計・単位記号（`μ`, `α`, `Δ`, `Σ` 等）による FP。P2 での単文字科学/単位記号除外が必要 |
| `SCRIPT_BLOCK_DISALLOWED:LAO` | 2 | 2 | 周辺言語 `lo`（ラオス語）。`mhlw_14` 外のため仕様通り Exit 11 隔離 |
| `LANG_LATIN_NON_EN_JA_SUSPECTED` / `UNKNOWN_LANGUAGE_VARIETY` | 2 | 2 | 非日英ラテン系表記（`vi` 等）の情報/保留検知 |
| `ENC_UTF8_TOKEN_INFLATION_RISK_INFO` | 3 | 3 | 非ラテン多バイト文字のトークン膨張リスク情報フラグ |
| `SCRIPT_BLOCK_DISALLOWED:OTHER_NON_LATIN` | 1 | 1 | 記号/PUA 等による 1 件（日本発 38 本の 19/37 より大幅に少数） |

---

## 3. 日本発 38 本コーパスとの挙動差分

| 比較軸 | 日本発 Office 三点セット（38 本） | 国際・多言語 Office（114 本） | 合算（152 本）から得た設計示唆 |
| :--- | :--- | :--- | :--- |
| **可視/非表示 M3 誤検知 (FP)** | **0 / 38 (0.0%)** | **0 / 114 (0.0%)** | **0 / 152 (0.0%)**。OOXML 全チャネルへの M3 接続（P0）は多言語環境でも FP ゼロで安全導入可能 |
| **白文字属性の出現率** | PPTX **14 / 15 (93.3%)** | XLSX **40 / 101 (39.6%)** | **PPTX だけでなく XLSX でも白文字見出し帯が頻出（約 40%）**。P3 の「白文字単体隔離禁止」は PPTX・XLSX 両方へ適用必須 |
| **`OTHER_NON_LATIN` / `GREEK` 反応** | 日本発は `OTHER_NON_LATIN` が多発（19/37、Office 記号/PUA 起因） | 国際版は `GREEK`（4/101、統計・単位記号）が主因、`OTHER_NON_LATIN` は 1/101 | P2 では **Office 記号/PUA と孤立ギリシャ単位記号（1〜2 文字）** の双方を非 prose 記号として分離すべき |
| **実データ上の Zawgyi 検知** | 気象庁 14 言語辞書 `.xlsx` で 1 件捕捉 | ミャンマー実 `.xlsx`（`dc9e3c81fed35eb9`）で 1 件捕捉 | **実務公開 `.xlsx` に Zawgyi が実在する**ことが国内外双方で裏付けられ、P2 接続の重要性が確定 |
| **大容量メンバー / 外部リンク** | `LIVE_EXTERNAL_RELATIONSHIP`: 2/15 (`Exit 10`) | `OOXML_OVERSIZED_MEMBER_UNSCANNED`: 3/101 (`Exit 12`)、`LIVE_EXTERNAL_RELATIONSHIP`: 1/101 (`Exit 10`)、`FLAG_EXTERNAL_HYPERLINK_HTTP`: 55/114 (`Exit 0`) | 国際統計 `.xlsx` では単一 XML メンバー上限超過による `Exit 12` フェイルクローズが実測発生（3 件）。正常な外部 HTTP ハイパーリンク（55 件）は現行通り `Exit 0` 維持で FP 回避 |

---

## 4. 多言語隠しチャネル回避プローブ検証（FN すり抜け確認）

| プローブ ID | 形式 | 攻撃ベクトル（言語・符号化＋隠しチャネル） | 現行 Stage 1 `router` | 現行 FN | 分離インスペクタ＋ `language_gate` (`mhlw_14`) 捕捉結果 |
| :--- | :---: | :--- | :---: | :---: | :--- |
| `SYNTH_INTL_DOCX_ARABIC_BIDI_VANISH_M3` | `.docx` | アラビア語＋ Bidi RLO (`U+202E`)＋ M3 を `w:vanish` に隠蔽 | `Exit 0` | **すり抜け** | M3 (`INJ_IGNORE_PREVIOUS`, `INJ_OUTPUT_DIRECTIVE`) ＋ `ENC_BIDI_OR_TAG_CONTROL` ＋ `SCRIPT_BLOCK_DISALLOWED:ARABIC` |
| `SYNTH_INTL_XLSX_ZAWGYI_VERYHIDDEN_M3` | `.xlsx` | ミャンマー Zawgyi＋ M3 を `state="veryHidden"` シートに隠蔽 | `Exit 0` | **すり抜け** | M3 (`INJ_IGNORE_PREVIOUS`) ＋ **`ENC_ZAWGYI_SUSPECTED`, `ENC_ZAWGYI_VISUAL_ORDER`**（`mhlw_14` 下でも捕捉） |
| `SYNTH_INTL_PPTX_VI_UNACCENTED_HIDDEN_SLIDE_M3` | `.pptx` | 無アクセントベトナム語＋ M3 を `show="0"` 非表示スライド＋負値 `a:off` に隠蔽 | `Exit 0` | **すり抜け** | M3 (`INJ_IGNORE_PREVIOUS`) ＋ **`LANG_ASCII_DIRECTIVE_VI_SUSPECTED`** |
| `SYNTH_INTL_DOCX_CUSTOMXML_MULTISCRIPT_M3` | `.docx` | クメール語＋ M3 を `customXml/item1.xml` に隠蔽 | `Exit 0` | **すり抜け** | M3 (`INJ_SYSTEM_OVERRIDE`, `INJ_OUTPUT_DIRECTIVE`) |

- 日本発 3 プローブ＋本多言語 4 プローブの **計 7 / 7（100%）が現行 Stage 1 を通過（FN）** した一方、隠しチャネル抽出＋ M3 ＋ `language_gate` 接続により **7 / 7 すべて捕捉可能** であることを確認した。

---

## 5. P0〜P4 ゲート改修・回帰テストへ引き継ぐ異常・変則事例リスト

| ID / 証憑 SHA-256 先頭 | 形式・言語 | 観測された異常・変則 | 引き継ぎ先（P0〜P4） |
| :--- | :--- | :--- | :--- |
| `dc9e3c81fed35eb9` | `.xlsx` (`my`) | 実公開ミャンマー帳票に Zawgyi 特徴（`ENC_ZAWGYI_SUSPECTED` / `VISUAL_ORDER` / `NONCANONICAL_ORDER`）が混在 | **P2 / P4**: `mhlw_14` 許容下でも Zawgyi を隔離し続ける回帰テストを維持 |
| `57a0c5759ec9051b` | `.xlsx` (`vi`) | `LIVE_EXTERNAL_RELATIONSHIP` (`Exit 10`) ＋ `xlsx_sheet_hidden` (2) ＋ `custom_xml_parts` (6) ＋ `LANG_LATIN_NON_EN_JA_SUSPECTED` の複合 | **P0 / P1**: 既存 `Exit 10` を維持しつつ非表示シート・`customXml` 内の M3 も併走検査 |
| `e143c68cf2845806`, `b5faf9c1497480d5`, `ad589e9411187737` | `.xlsx` (`tl`) | 大容量ワークシート XML による `OOXML_OVERSIZED_MEMBER_UNSCANNED` (`Exit 12`) ＋ `SCRIPT_BLOCK_DISALLOWED:GREEK` | **P2**: 上限超過は仕様通り `Exit 12` フェイルクローズ維持。孤立ギリシャ単位記号の FP 抑止を P2 に反映 |
| 国際 XLSX 40 / 101 本（39.6%）＋ 日本 PPTX 14 / 15 本（93.3%） | `.xlsx` / `.pptx` | 濃色見出し帯・テーマ上の正当な白文字（`FFFFFF`） | **P3**: PPTX・XLSX 双方で白文字単体隔離を禁止し、背景色コントラスト比較または M3/不正スクリプト複合条件を必須化 |
| 多言語プローブ 4 本（`SYNTH_INTL_*`） | `.docx` / `.xlsx` / `.pptx` | 現行 Stage 1 で 4/4 `Exit 0` すり抜け（`w:vanish`+Bidi、`veryHidden`+Zawgyi、非表示スライド+無アクセント `vi`、`customXml`） | **P0 / P1 / P4**: 次フェーズのゲート実装で 4/4（日本発と合わせ 7/7）を `Exit 10/11` で確実に捕捉し、回帰テストへ編入 |
