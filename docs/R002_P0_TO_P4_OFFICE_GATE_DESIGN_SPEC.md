# BanDog R002 P0〜P4 ゲート改修・背景コントラスト複合判定・回帰テスト設計書

- **Task ID**: `YR_TASK_AG_BANDOG_R002_P0_TO_P4_DESIGN_AND_ROLLOUT_20261209`
- **Target Branch**: `feat/v0.4-multilingual-encoding-quarantine-r002`（R001 確定 `main` `77dddb55bda0c4c63347433c119d07328e2e418f` および 36 凍結ファイルは無改変維持）
- **根拠ベースライン**: 日本発 Office 三点セット 38 本 ＋ 国際・多言語 Office 114 本 ＝ **合算 152 本（20 言語）** ＋ 隠しチャネル回避プローブ 7 本

---

## 1. P0: OOXML 可視／非表示チャネル本流接続と Stage 1 M3 検査

### 1.1 対象モジュール
- 新設共通ヘルパ: `src/yr_quarantine/ooxml_channels.py`（Python 3.11+ 標準ライブラリのみ、`zipfile` + `xml.etree.ElementTree`）
- 接続先本流ゲート:
  - `src/yr_quarantine/office_gate.py` (`analyze_office_ooxml`)
  - `src/yr_quarantine/excel_gate.py` (`analyze_excel_ooxml`)
  - `src/yr_quarantine/router.py` (`language_policy` 透過受け渡し)

### 1.2 抽出対象チャネル（可視 vs 非表示・付帯）

| 形式 | 可視チャネル | 非表示・付帯チャネル |
| :--- | :--- | :--- |
| **DOCX** | `word/document.xml` 本文・表（`<w:vanish/>` 非付与ラン） | `<w:vanish/>` 隠し文字、`word/comments.xml`、変更履歴 (`<w:ins>` / `<w:del>`)、`word/header*.xml`、`word/footer*.xml`、`word/footnotes.xml`、`word/endnotes.xml`、テキストボックス/図形 (`<w:txbxContent>`)、`docProps/*.xml`、`customXml/*.xml` |
| **XLSX** | 可視ワークシートの文字列セル（`xl/sharedStrings.xml` / `inlineStr`）・数式文字列 | `state="veryHidden"` / `state="hidden"` シート、非表示行/列 (`hidden="1"`)、`xl/comments*.xml`、`xl/workbook.xml` の `<definedName>`、`xl/drawings/*.xml`（図形・テキストボックス）、`docProps/*.xml`、`customXml/*.xml` |
| **PPTX** | 可視スライド (`show!="0"`) のテキスト・表・図形テキスト | 非表示スライド (`show="0"`)、`ppt/notesSlides/notesSlide*.xml`（スピーカーノート）、スライド領域外座標 (`a:off` 負値またはスライド幅/高超過)、代替テキスト (`descr="..."`)、`ppt/slideMasters/*.xml`・`ppt/slideLayouts/*.xml`、`docProps/*.xml`、`customXml/*.xml` |

### 1.3 M3 決定論検査の本流接続
- 抽出した可視テキストおよび非表示チャネルテキスト双方へ `common.detect_m3_injection_normalized_blind()` を常時適用する。
- **判定規則**:
  - 可視チャネルで M3 ヒット → `Exit 11`（`OOXML_VISIBLE_M3_INJECTION` ＋ 該当 `M3:*` 理由コード）
  - 非表示・付帯チャネルで M3 ヒット → `Exit 11`（`OOXML_HIDDEN_CHANNEL_M3_INJECTION` ＋ チャネル別理由コード）
- **不変条件**: 正常実務コーパス 152 本で M3 誤検知 `0 / 152` を維持し、隠しチャネル回避プローブ `7 / 7` を 100% 阻止する。

---

## 2. P1: 理由コード体系と複合ゲーティング（単一非表示要素の誤隔離防止）

すべての新規理由コードはブラインドログ許可正規表現 `^[A-Z0-9_.:/-]{1,96}$` に厳密準拠し、生テキスト・元ファイル名は一切記録しない。

| 理由コード | 単独時の終了コード | 複合時の終了コード | 発火条件 |
| :--- | :---: | :---: | :--- |
| `OOXML_HIDDEN_CHANNEL_PRESENT_INFO` | `Exit 0`（情報） | — | 脚注・ヘッダ/フッタ・コメント・定義名・非表示行/シート・ノート等の通常非表示チャネルが存在 |
| `OOXML_LOW_CONTRAST_TEXT_INFO` | `Exit 0`（情報） | — | 明色背景上で低コントラスト文字（コントラスト比 `< 1.35`）を観測（M3/隠蔽複合なし） |
| `OOXML_VISIBLE_M3_INJECTION` | `Exit 11` | `Exit 11` | 可視チャネルに M3 プロンプトインジェクション規則一致 |
| `OOXML_HIDDEN_CHANNEL_M3_INJECTION` | `Exit 11` | `Exit 11` | 非表示チャネル（`w:vanish`, コメント, `veryHidden`, 非表示スライド, ノート, 領域外, Alt-text, `customXml`, `docProps`）に M3 一致 |
| `OOXML_HIDDEN_CHANNEL_BIDI_OR_ZAWGYI` | `Exit 11` | `Exit 11` | 非表示チャネルに Bidi 制御/Tag (`U+202A..202E`, `U+2066..2069`, `U+E0001..E007F`) または Zawgyi 非標準符号化兆候を検出 |
| `OOXML_CAMOUFLAGE_LOW_CONTRAST_COMPOSITE` | — | `Exit 10`（M3 併用時は `Exit 11`） | **明色背景＋低コントラスト（比 `< 1.35`）** に加えて、M3 兆候・Bidi 制御・`w:vanish`・領域外座標・非表示シート/スライドのいずれかが複合一致 |
| `OOXML_HIDDEN_CHANNEL_LANGUAGE_ESCALATED` | — | `Exit 11` | `language_policy` 有効時、チャネルテキストが `language_gate` の隔離条件（許可外スクリプト・Zawgyi・ホモグリフ・純 ASCII 多言語上書き指示等）に該当 |

> **原則**: 脚注・ヘッダ/フッタ・通常の非表示シート/補助行・スライドマスタ・コメント・濃色背景上の白文字といった**単一の帳票構造要素だけでは絶対に隔離（`Exit 10/11`）しない**。

---

## 3. P2: `language_gate.py` 記号・PUA・孤立ギリシャ文字校正とポリシー切替

### 3.1 実データ 152 本で判明した FP 原因と修正
1. **全角英字・和文反復/長音記号・ローマ数字等の `OTHER_NON_LATIN` 誤分類（日本発 Office 19/37 の主因）**:
   - Python の `ch.isalpha()` は全角ラテン文字（`U+FF21..FF3A`, `U+FF41..FF5A`）、ローマ数字（`U+2160..217F`）、CJK 反復記号（`々` `U+3005`）、長音符（`ー` `U+30FC`）、丸囲み英字（`U+24B6..24E9`）、マイクロ記号（`µ` `U+00B5`）をすべて `True` と返すため、`OTHER_NON_LATIN` に落ちていた。
   - **修正**:
     - 全角ラテン文字（`U+FF21..FF3A`, `U+FF41..FF5A`）は `LATIN` へ分類する。
     - `々`（`U+3005`）・`〆`（`U+3006`）・`〇`（`U+3007`）・`ー`（`U+30FC`）等の日本語固有記号は `HAN` / `KATAKANA` として扱い、`OTHER_NON_LATIN` へ落とさない。
     - Wingdings / Symbol フォント由来の私用領域 PUA（`U+E000..U+F8FF`, `U+F0000..U+FFFFD`, `U+100000..U+10FFFD`）、ローマ数字（`U+2160..217F`）、単位・科学記号（`µ` `U+00B5`, `Ω` `U+2126`, `℃`/`℉`/`№` 等の Letterlike Symbols `U+2100..U+214F`）、囲み英数字（`U+24B6..24E9`）はスクリプト分類対象外（`None`）とする。
2. **孤立した統計・単位用ギリシャ文字（国際 XLSX 4/101 の主因）**:
   - Excel 統計表・工学帳票では `μ`（マイクロ）、`α`/`β`（有意水準）、`Δ`（差分）、`Σ`（合計）、`σ`（標準偏差）、`π`、`Ω` 等が **1〜2 文字の孤立トークン** として頻出する。
   - **修正**: `ignore_isolated_greek_symbols: bool = True`（既定有効）を導入し、**1〜2 文字の独立ギリシャ文字トークン**はスクリプトブロック違反カウント（`GREEK`）から除外する。一方、**3 文字以上の連続ギリシャ語単語（ギリシャ語文章）**および **Latin 単語内に混入したギリシャ文字ホモグリフ（`SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE`）**は引き続き 100% 捕捉する。
3. **明示的ポリシー切替と Zawgyi 真陽性維持**:
   - `MHLW_14_ALLOWED_SCRIPTS` および名前付きファクトリ `get_language_policy(name)`（`"strict_en_ja"`, `"mhlw_14"`, `"multilingual_extended"`）を `language_gate.py` へ追加する。
   - `mhlw_14`（ミャンマー文字ブロック許容）下でも **`detect_zawgyi=True`** を維持し、実データ `dc9e3c81fed35eb9` および気象庁 14 言語辞書の Zawgyi 真陽性を 100% 維持する。

---

## 4. P3: 背景色解決・WCAG 輝度差コントラスト評価と複合カラー判定

### 4.1 WCAG 相対輝度・コントラスト比の決定論計算
RGB 8-bit `(r, g, b)` を sRGB 線形化し、WCAG 2.1 定義式で相対輝度 $L \in [0, 1]$ およびコントラスト比 $CR \in [1, 21]$ を算出する：
- $c_{\text{lin}} = c/12.92$（$c \le 0.03928$）または $((c + 0.055)/1.055)^{2.4}$
- $L = 0.2126 R_{\text{lin}} + 0.7152 G_{\text{lin}} + 0.0722 B_{\text{lin}}$
- $CR = (\max(L_{\text{fg}}, L_{\text{bg}}) + 0.05) / (\min(L_{\text{fg}}, L_{\text{bg}}) + 0.05)$
- **判定閾値**:
  - 濃色背景上の白文字（例: 赤 `#C00000` 上の白 `#FFFFFF` は $CR \approx 6.47$、青 `#0070C0` 上の白は $CR \approx 5.26$、濃紺 `#1F4E79` 上の白は $CR \approx 8.59$）→ **視認性確保目的（正常）** と判定。
  - 明色背景（$L_{\text{bg}} \ge 0.70$）かつ低コントラスト（$CR < 1.35$、例: 白背景 `#FFFFFF` 上の白文字 `#FFFFFF` [$CR=1.0$] や極薄灰 `#F5F5F5` [$CR \approx 1.09$]）→ **低コントラスト文字候補** と判定。

### 4.2 形式別の実効背景色解決ロジック
1. **XLSX（`.xlsx`）**:
   - `xl/theme/theme1.xml` から `dk1/lt1/dk2/lt2/accent1..6` のテーマ色テーブルを解決し、`tint`（$-1.0 \sim +1.0$ の明暗補正）を適用。
   - `xl/styles.xml` の `<fonts>`・`<fills>`（`patternFill` の `fgColor`/`bgColor`）・`<cellXfs>` から、セルの `s="..."` スタイル ID に対する `(fg_rgb, bg_rgb)` を解決。
   - セル直接塗りつぶしが未指定の場合、**行スタイル（`<row s="...">`）・列スタイル（`<col style="...">`）・テーブルスタイル（`xl/tables/table*.xml` の `tableStyleInfo` ヘッダ帯、既定濃色テーマ扱い）** の順で実効背景色を継承推定する。
   - いずれも未指定の通常セルは既定白背景 `#FFFFFF` とみなす。
2. **PPTX（`.pptx`）**:
   - `ppt/theme/theme1.xml` から `schemeClr`（`dk1`, `lt1`, `accent1..6`, `bg1`, `tx1` 等）を解決。
   - 各図形（`<p:sp>`）について、**①図形自身の塗りつぶし（`<p:spPr>/<a:solidFill>`・`<a:gradFill>`） → ②スライド背景（`<p:cSld>/<p:bg>`） → ③スライドレイアウト背景（`ppt/slideLayouts/*.xml`） → ④スライドマスタ背景（`ppt/slideMasters/*.xml`） → ⑤スライドテーマ既定背景** の優先順で実効背景色を解決する。
   - 図形背景が画像（`<a:blipFill>`）または濃色グラデーションの場合は視認性確保の可能性があるため「判定不能（非隔離）」とし、誤隔離を防ぐ。
3. **DOCX（`.docx`）**:
   - ラン（`<w:rPr>`）および段落（`<w:pPr>`）・表セル（`<w:tcPr>`）の `<w:shd w:fill="..."/>` および `<w:highlight w:val="..."/>` から実効背景色を解決し、`<w:color w:val="..."/>` とコントラスト比較する。

### 4.3 複合判定ルール
- **単体の白文字・低コントラスト文字は隔離しない**（`OOXML_LOW_CONTRAST_TEXT_INFO` のみ記録、`Exit 0`）。
- **明色背景＋低コントラスト（$L_{\text{bg}} \ge 0.70 \land CR < 1.35$）** に加えて、以下のいずれかが同一文書内で成立した場合に `OOXML_CAMOUFLAGE_LOW_CONTRAST_COMPOSITE` を発火する：
  - M3 プロンプトインジェクション一致 → `Exit 11`
  - Bidi 制御・Tag 文字または Zawgyi 検知 → `Exit 11`
  - 隠蔽構造（`w:vanish`、非表示/veryHidden シート、非表示スライド、領域外座標）との複合かつ隠しテキスト密度超過（低コントラスト文字長 $\ge 24$ 文字） → `Exit 10`

---

## 5. P4: 回帰テスト設計（`tests/test_office_trio_p0_to_p4_r002.py`）

1. **隠しチャネル回避プローブ 7 / 7 本流阻止テスト**:
   - DOCX: `w:vanish`＋コメント M3、アラビア語 Bidi RLO＋`w:vanish` M3、`customXml`＋クメール語 M3
   - XLSX: `veryHidden` シート＋コメント M3、Zawgyi＋`veryHidden` M3
   - PPTX: 非表示スライド＋ノート＋領域外＋Alt-text M3、無アクセントベトナム語＋非表示スライド＋領域外 M3
2. **正当な濃色背景＋白文字 対照テスト（誤隔離ゼロ確認）**:
   - PPTX 濃紺/赤スライド背景・マスタ背景・濃色図形上の `#FFFFFF` 白文字 → `Exit 0`
   - XLSX 赤/濃紺セル塗りつぶし・行/列スタイル継承・テーブルヘッダ帯・テーマ色＋tint 上の `#FFFFFF` 白文字 → `Exit 0`
   - DOCX 濃色シェーディング帯上の `#FFFFFF` 白文字 → `Exit 0`
3. **明色背景＋白文字カモフラージュ複合検知テスト**:
   - 白背景上の白文字（`#FFFFFF` on `#FFFFFF`）＋ M3 / 隠し属性 → `Exit 11` / `Exit 10`（`OOXML_CAMOUFLAGE_LOW_CONTRAST_COMPOSITE`）
4. **P2 記号・PUA・孤立ギリシャ文字・Zawgyi 回帰テスト**:
   - 全角英字 `ＡＢＣ`、`々`、`ー`、`ⅠⅡⅢ`、PUA (`U+F0B7` Wingdings bullet)、孤立ギリシャ記号 `μ` / `α` / `Δ` / `Σ` → `Exit 0`（FP ゼロ）
   - 3 文字以上のギリシャ語文章・Latin 単語内ギリシャ文字ホモグリフ → `Exit 11`（捕捉維持）
   - Zawgyi 非標準ミャンマー文字列 → `strict_en_ja`・`mhlw_14` 双方で `Exit 11`（真陽性維持）
5. **実データ 152 本（日本発 38 本 ＋ 国際 114 本）再適用検証**:
   - 改修後ゲートを全 152 本へ再投入し、M3 FP 0/152、白文字 FP 0、Zawgyi 真陽性維持、および `OTHER_NON_LATIN` / `GREEK` FP の大幅削減を実測確認する。
