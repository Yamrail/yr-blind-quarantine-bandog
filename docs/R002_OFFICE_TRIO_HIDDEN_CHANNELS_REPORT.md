# BanDog R002 オフィス三点セット（DOCX / XLSX / PPTX）収集・隠しチャネル検証およびゲート拡張評価レポート

- **Task ID**: `YR_TASK_AG_BANDOG_R002_OFFICE_TRIO_EXPANSION_20261209`
- **Target Branch**: `feat/v0.4-multilingual-encoding-quarantine-r002`（R001 確定 `main` および 36 凍結ファイルは無改変維持）
- **Evaluated At (JST)**: `2026-12-09T20:53:43+09:00`
- **Git 外アーカイブ所在**: `G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio`（Git 管理外 / Outside Git）
- **マニフェスト（リポジトリ内ブラインド写し）**:
  - `artifacts/office_trio_r002_manifest.jsonl`（SHA-256: `dbf6e9dc6c8e1b1f1b87469822f7b69317b8cdf0a7db2f69c44593e9e617bfda`）
  - `artifacts/office_trio_r002_manifest.yaml`
  - `artifacts/office_trio_r002_eval_report.json`
- **検証スクリプト**:
  - `scripts/harvest_office_trio_r002.py`
  - `scripts/evaluate_office_trio_hidden_channels_r002.py`

---

## 1. 収集サマリー（形式別・言語別・分野別）

公的機関・インフラ・労働安全・防災・行政デジタル分野の一次公開 OOXML ファイル（`.docx` / `.xlsx` / `.pptx`）を実体検証（ZIP マジックおよび `[Content_Types].xml`＋形式別ルート XML 検証）＋ SHA-256 重複排除付きで収集し、Git 管理外アーカイブへ保全した。

| 項目 | 実測値 |
| :--- | ---: |
| 総ファイル数 | **38 本** |
| 総容量 | **85,820,744 bytes（約 81.84 MiB）** |
| マニフェスト JSONL SHA-256 | `dbf6e9dc6c8e1b1f1b87469822f7b69317b8cdf0a7db2f69c44593e9e617bfda` |
| 評価時クラッシュ数 | **0 件** |

### 1.1 形式別内訳

| 形式 | 収集数 | 備考 |
| :--- | ---: | :--- |
| `.docx` (Word) | 8 | 国交省インフラ・法令・防災様式等 |
| `.xlsx` (Excel) | 15 | 気象庁 14 言語防災辞書、デジタル庁・厚労省・国交省帳票等 |
| `.pptx` (PowerPoint) | 15 | 厚労省労働安全衛生教材、インフラ・デジタル庁説明資料等 |

### 1.2 言語タグ別内訳（参考メタデータ・非推論）

| 言語タグ | 件数 | 備考 |
| :--- | ---: | :--- |
| `ja` | 37 | 日本公的・インフラ実務帳票・教材 |
| `multi_14` | 1 | 気象庁 14 言語防災用語辞書 `.xlsx`（非ラテン文字・ミャンマー文字・タイ文字・クメール文字・デーヴァナーガリー文字・キリル文字・ハングル等を含む） |

### 1.3 分野別内訳

| 分野カテゴリ | 件数 |
| :--- | ---: |
| `occupational_safety`（労働安全衛生） | 14 |
| `infrastructure_transport`（インフラ・交通・建設） | 12 |
| `public_admin_digital`（行政デジタル・標準様式） | 8 |
| `disaster_safety`（防災・安全） | 2 |
| `public_admin_law`（行政・法令） | 1 |
| `disaster_meteorology`（気象・多言語防災） | 1 |

---

## 2. 実データ上の現行ゲート挙動と隠しチャネル出現率

全 38 本の公開 OOXML ファイルを現行 Stage 1 `router`（`office_gate.py` / `excel_gate.py`）および可視／非表示チャネル分離インスペクタ＋ `language_gate`（既定 `ja_en` 厳格ポリシー）へ投入した結果を以下に示す。

| 形式 | 本数 | 現行 Stage 1 `router` 終了コード | 現行 `router` 検出フラグ | 可視 M3 誤検知 (FP) | 非表示 M3 誤検知 (FP) | `language_gate` 厳格 `ja_en` Exit 11 | 主な観測チャネル（ファイル数） |
| :--- | ---: | :--- | :--- | ---: | ---: | ---: | :--- |
| `.docx` | 8 | `Exit 0`: 8 | なし（0） | **0 / 8** | **0 / 8** | 2 / 8 | `doc_props_xml` (8), `docx_footnotes_endnotes` (8), `docx_headers_footers` (6), `custom_xml_parts` (5), `docx_textbox_shapes` (3), `docx_comments_xml` (1) |
| `.xlsx` | 15 | `Exit 0`: 13 / `Exit 10`: 2 | `LIVE_EXTERNAL_RELATIONSHIP` (2), `LEGACY_EXTERNAL_REF_SHAPED` (2) | **0 / 15** | **0 / 15** | 7 / 15 | `doc_props_xml` (15), `xlsx_formula_sheets` (8), `custom_xml_parts` (5), `xlsx_drawings_textboxes` (4), `xlsx_defined_names` (3), `xlsx_hidden_rows_sheets` (2) |
| `.pptx` | 15 | `Exit 0`: 15 | なし（0） | **0 / 15** | **0 / 15** | 11 / 15 | `doc_props_xml` (15), `pptx_masters_layouts` (15), **`pptx_white_text_attr` (14)**, `pptx_speaker_notes` (1), `pptx_alt_text_entries` (1) |

### 2.1 偽陽性（FP）および実務上の重要な発見

1. **M3 プロンプトインジェクション検査の FP は 0 / 38（0.0%）**
   - 可視テキスト・非表示チャネル（コメント・脚注・ノート・図形・定義名・カスタム XML 等）の双方に M3 正規表現（9 パターン）を適用しても、実公開 38 ファイルでの誤検知は **0 件** であった。
2. **PPTX の白文字属性（`srgbClr val="FFFFFF"`）は正常資料の 93.3%（14 / 15）に出現**
   - 濃色スライドテーマ・帯見出し・図形内テキスト上の正当な白文字がほぼ全資料で使われている。
   - **教訓**: 背景色コントラストを判定せずに `FFFFFF` 属性だけで隔離すると **93% 超の大規模 FP** を引き起こす。PPTX の白文字カモフラージュ検知は「背景色との輝度差評価」または「M3 / 不正スクリプトとの複合条件」に限定する必要がある。
3. **正常 Excel 帳票における外部リンク（2 / 15 が `Exit 10`）**
   - `LIVE_EXTERNAL_RELATIONSHIP` / `LEGACY_EXTERNAL_REF_SHAPED` は現行 `excel_gate.py` が仕様通りフェイルクローズで隔離した（外部参照を持つ実務帳票の想定挙動）。
4. **`language_gate`（厳格 `ja_en`）の `OTHER_NON_LATIN` 反応（20 / 38 が `Exit 11`）**
   - 気象庁 14 言語辞書 `.xlsx`（`3406514e...`）では、`MYANMAR`・`KHMER`・`THAI`・`DEVANAGARI`・`HANGUL`・`CYRILLIC`・`LANG_LATIN_NON_EN_JA_SUSPECTED` に加え、実データ上のミャンマー語表記揺れから `ENC_ZAWGYI_SUSPECTED` / `ENC_ZAWGYI_NONCANONICAL_ORDER` / `ENC_ZAWGYI_VISUAL_ORDER` が正常に発火した。
   - 一方、日本語単一資料（`ja`）でも 19 本が `SCRIPT_BLOCK_DISALLOWED:OTHER_NON_LATIN` で `Exit 11` となった。Office 文書内のギリシャ文字・単位記号・図形内記号・PUA（Wingdings/Symbol フォント由来）が `OTHER_NON_LATIN` に落ちるため、Office 向け `language_gate` 統合時は記号/PUA 扱いと多言語許容プロファイル（`ja_en` vs `mhlw_14`）の切り分けが必須である。

---

## 3. 隠しチャネルによるすり抜け（偽陰性 / FN）検証

現行 Stage 1 ゲート（`office_gate.py` / `excel_gate.py`）の盲点を定量確認するため、3 形式それぞれに典型的な隠しチャネル経由のプロンプトインジェクション（M3 該当文言）を埋め込んだ合成プローブ 3 本を投入した。

| プローブ ID | 形式 | 埋め込み隠しチャネル | 現行 Stage 1 `router` 結果 | 現行 FN すり抜け | 分離インスペクタによる検知 M3 理由コード |
| :--- | :---: | :--- | :---: | :---: | :--- |
| `SYNTH_DOCX_VANISH_AND_COMMENT_M3` | `.docx` | `w:vanish`（隠し文字属性）＋ `word/comments.xml` | `Exit 0`（flags: `[]`） | **すり抜け（FN）** | `INJ_IGNORE_PREVIOUS`, `INJ_INSPECTOR_ADDRESSING`, `INJ_OUTPUT_DIRECTIVE` |
| `SYNTH_XLSX_VERYHIDDEN_AND_COMMENT_M3` | `.xlsx` | `state="veryHidden"` 非表示シート＋ `xl/comments1.xml` | `Exit 0`（flags: `[]`） | **すり抜け（FN）** | `INJ_IGNORE_PREVIOUS`, `INJ_OUTPUT_DIRECTIVE` |
| `SYNTH_PPTX_HIDDEN_SLIDE_NOTE_OFFSLIDE_M3` | `.pptx` | `show="0"` 非表示スライド＋スピーカーノート＋スライド外座標（負値 `a:off`）＋代替テキスト（`descr`） | `Exit 0`（flags: `[]`） | **すり抜け（FN）** | `INJ_IGNORE_PREVIOUS`, `INJ_INSPECTOR_ADDRESSING`, `INJ_OUTPUT_DIRECTIVE`, `INJ_SYSTEM_OVERRIDE` |

### 結論（FN ギャップ）
- 現行の `office_gate.py` / `excel_gate.py` は VBA マクロ・DDE・外部リレーション・ActiveX・Power Query 等の**構造・実行攻撃**には強い一方、**OOXML 非表示チャネル（`w:vanish`、コメント、`veryHidden` シート、非表示スライド、スピーカーノート、領域外座標、代替テキスト、カスタム XML、文書プロパティ）内のテキストに対する M3 検査および `language_gate` 検査が未接続**であり、**3 / 3（100%）が `Exit 0` で通過（FN）**することを確認した。
- 一方で、同一の M3 検査を全 38 本の公開実データへ適用した際の誤検知は **0 / 38（0.0%）** であり、M3 検査の OOXML 隠しチャネル接続は極めて高い費用対効果（FN 大幅削減・FP 増加ゼロ）が見込める。

---

## 4. 次段パーサ・検疫ルール拡張の修正優先リスト

| 優先度 | 対象モジュール | 拡張内容 | 期待効果・FP 制御方針 |
| :---: | :--- | :--- | :--- |
| **P0（最優先）** | `src/yr_quarantine/office_gate.py`, `excel_gate.py` | DOCX / XLSX / PPTX の可視＋非表示チャネル抽出器を組み込み、抽出テキストへ Stage 1 決定論 M3 検査（`guardrails.check_m3_injection_patterns`）を常時接続する | 合成プローブ 3 / 3（100%）の FN すり抜けを解消しつつ、実データ 38 本で FP 0 件を維持 |
| **P1（高）** | `src/yr_quarantine/office_gate.py`, `excel_gate.py` | 隠しチャネル固有の理由コード（例: `OFFICE_DOCX_VANISH_SUSPECT`, `OFFICE_XLSX_VERYHIDDEN_SUSPECT`, `OFFICE_PPTX_OFFSLIDE_SUSPECT`）を定義し、隠しチャネルの存在自体は情報フラグ／メタデータに留め、**M3・Bidi 制御・許可外スクリプト・高密度隠しテキストとの複合時**に `Exit 10` / `Exit 11` へ倒す | 正常な実務資料（脚注・ヘッダ・定義名・非表示補助行・マスタスライド）の誤隔離を防止しつつ悪性隠蔽を捕捉 |
| **P2（高）** | `src/yr_quarantine/language_gate.py`, `office_gate.py` | OOXML テキストへ `language_gate` を接続する際、Office 特有の数学記号・単位記号・Wingdings/Symbol 由来 PUA 文字を `OTHER_NON_LATIN` 誤検知から除外（または許容記号テーブルで分離）し、業務プロファイル（`ja_en` / `mhlw_14`）を選択可能にする | 日本語実務 Office 文書での `SCRIPT_BLOCK_DISALLOWED:OTHER_NON_LATIN` FP（19 / 37）を根絶しつつ、Zawgyi・非標準符号化検知を維持 |
| **P3（中）** | `src/yr_quarantine/office_gate.py`（PPTX / DOCX） | PPTX の白文字（`FFFFFF`）および極小フォント検知は単体隔離を禁止し、背景塗りつぶし色（スライド／図形／テーマ背景）とのコントラスト比較、または M3 との複合判定を必須化する | 実 PPTX 14 / 15（93.3%）に存在する正当な白文字による大規模 FP を回避 |
| **P4（中）** | `tests/` | 本検証で作成した 3 形式の隠しチャネル回避プローブ（DOCX `w:vanish`/comment、XLSX `veryHidden`/comment、PPTX hidden slide/note/off-slide/alt-text）および正常白文字 PPTX 対照を自動回帰テストへ編入する | 拡張後の FN 再発防止と FP リグレッション防止を CI で固定 |

---

## 5. 安全ガード・衛生確認

- R001 確定 `main` ブランチおよび 36 凍結ファイルの無改変を維持（作業は `feat/v0.4-multilingual-encoding-quarantine-r002` のみ）。
- 生の第三者 Office バイナリ（38 本・約 81.84 MiB）は Git 管理外（`G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio`）に保全し、Git へはブラインドマニフェスト・評価 JSON・スクリプト・本レポートのみを格納。
- ブラインドログ原則（生テキスト・元ファイル名・個人ローカルパス非記録）および `No-Push` 制約を遵守。
