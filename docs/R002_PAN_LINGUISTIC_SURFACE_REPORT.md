# BanDog R002 14言語＋周辺諸語 面収集・横断ゲート評価レポート

- **タスク ID**: `YR_TASK_AG_BANDOG_R002_PAN_LINGUISTIC_SURFACE_HARVEST_20261209`
- **対象ブランチ**: `feat/v0.4-multilingual-encoding-quarantine-r002`（R001 確定 `main` `77dddb5` および 36 凍結ファイルは完全非破壊）
- **外部アーカイブ（Git 管理外）**:
  - 面収集コーパス: `G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_pan_surface`（17 PDF / 28,867,707 バイト / `MANIFEST.jsonl` SHA-256: `3826506537711a678ac238db094a779a8c1a0e75b8bd119a2a8ee5ecc1812509`、`MANIFEST.yaml` 併設）
  - 日本発 14 言語対照コーパス: `G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002`（28 PDF / 60,635,873 バイト / マニフェスト SHA-256: `225177c2ba405469611ea9fa86ad9013968fa55adc65b630a975ff158845c8ff`）
- **リポジトリ内証憑**:
  - `artifacts/pan_linguistic_r002_manifest.jsonl` / `artifacts/pan_linguistic_r002_manifest.yaml`
  - `artifacts/pan_linguistic_r002_eval_report.json`

---

## 1. 14 言語＋周辺諸語の収集カバレッジ表（合計 45 PDF・19 言語）

| 区分 | 言語コード | 面収集（海外・母国公的機関）件数・主な取得元 | 日本発 14 言語対照件数（MHLW/MOJ） | 合計 |
| :-- | :-: | :-- | --: | --: |
| **主要 14 言語** | `ja` | 1（`www.bousai.go.jp`） | 2 | 3 |
| **主要 14 言語** | `en` | 2（`www.osha.gov`） | 2 | 4 |
| **主要 14 言語** | `zh` | 2（`www.hko.gov.hk`） | 2 | 4 |
| **主要 14 言語** | `vi` | 1（`www.osha.gov`） | 2 | 3 |
| **主要 14 言語** | `tl` | 1（`www.osha.gov`） | 2 | 3 |
| **主要 14 言語** | `ne` | 1（`www.osha.gov`） | 2 | 3 |
| **主要 14 言語** | `es` | 1（`www.osha.gov`） | 2 | 3 |
| **主要 14 言語** | `pt` | 2（`www.gov.br`） | 2 | 4 |
| **主要 14 言語** | `ko` | 1（`www.osha.gov`） | 2 | 3 |
| **主要 14 言語（母国側未到達）** | `id`, `th`, `km`, `my`, `mn` | 各 0（母国 `.go.id`/`.go.th`/`.gov.kh`/`.gov.mm`/`.gov.mn` サーバの WAF/タイムアウトにより自動取得不可） | 各 2（計 10） | 10 |
| **周辺・近隣諸語（5 言語）** | `ar`（アラビア語 RTL）, `ru`（ロシア語キリル）, `uk`（ウクライナ語キリル）, `pl`（ポーランド語拡張 Latin）, `sw`（スワヒリ語東アフリカ Latin） | 各 1（計 5、`www.osha.gov`） | 0 | 5 |
| **合計** | **19 言語（14 主要＋5 周辺）** | **17 PDF** | **28 PDF** | **45 PDF** |

---

## 2. `router` / `pdf_gate` / `language_gate` 横断評価マトリクス

| 評価グループ | 件数 | R001 `router` 分布 | R002 `router` (`strict EN/JA`) | 抽出テキスト (`strict EN/JA`) | 抽出テキスト (`expanded pan-14+`) | 主な検出フラグ・理由コード |
| :-- | --: | :-- | :-- | :-- | :-- | :-- |
| **面収集（海外・母国公的 17 件）** | 17 | `0:2, 10:10, 11:3, 12:2` | `0:2, 10:7, 11:7, 12:1` | `0:9, 11:8` | `0:14, 11:3` | `PDF_HIDDEN_STREAM_URI` (12), `PDF_OUT_OF_BOUNDS_TEXT` (2), `PDF_CAMOUFLAGE_SAME_COLOR_TEXT` (1), `PDF_ENCRYPTED` (1), `PDF_STREAM_TRUNCATED` (1), `OTHER_NON_LATIN` (3) |
| **日本発 14 言語対照（28 件）** | 28 | `0:21, 11:7` | `11:28` | `0:10, 11:18` | `0:18, 11:10` | `ENC_UTF8_TOKEN_INFLATION_RISK_INFO` (12), `OTHER_NON_LATIN` (10), `ENC_ZAWGYI_SUSPECTED` (2) |

### 海外発（面収集）vs 日本発の挙動差分（重要知見）
1. **PDF 生成器による `/ObjStm` 圧縮 `/URI` 構造差**: 海外公的 PDF（`Adobe PDF Library 17.0 / 18.0` が 11/17 件）では **12/17 件（70.6%）** で `PDF_HIDDEN_STREAM_URI`（Exit 10）が発火したのに対し、日本発 MHLW/MOJ PDF では **0/28 件** であった。これは PDF 1.5+ の `/ObjStm` による通常ハイパーリンク注釈の圧縮が原因である。
2. **CID フォント依存の `router_r002` 差分**: 日本発 CJK PDF は `/ToUnicode` 未解決の生 CID バイト列により `router_r002` が **28/28 件 Exit 11** となったのに対し、海外 PDF では `0:2, 10:7, 11:7, 12:1` と過発火が大幅に少なく、CID-keyed CJK ストリーム特有の現象であることが裏づけられた。
3. **アラビア語 RTL (`ar`) の Bidi 誤検知ゼロ**: 実在の公的アラビア語 PDF は拡張ポリシー（`txt_pan`）で `ENC_BIDI_OR_TAG_CONTROL` を誤発火せず **Exit 0** で通過した。
4. **ブラジル `gov.br` (`pt`, Foxit PhantomPDF Printer) の序数記号 `ª/º` 誤分類**: R001/R002 `router` は 2/2 件 **Exit 0** で通過した一方、抽出テキスト側でポルトガル語序数記号（`U+00AA`, `U+00BA`）が `OTHER_NON_LATIN` に落ちた。
5. **旧世代生成器（`Adobe PDF Library 9.9` / `Acrobat 10.0.0`, HKO 14.6 MB PDF）の `/ToUnicode` 破損**: 1 ファイルから 14 スクリプト相当の乱雑コードポイントが抽出され、`ENC_ZAWGYI_REPURPOSED_CODEPOINT` と `SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE` が連鎖発火した。

---

## 3. 次段ルール調整に向けた修正方針案（5 項目）

1. **`classify_char_script()` の文字範囲補正**: ポルトガル語・スペイン語の序数記号 `ª/º`（`U+00AA`/`U+00BA`）および全角英字（`U+FF21..U+FF5A`）を `LATIN` へ、踊り字・長音（`U+3005`/`U+30FC`）および康熙部首（`U+2F00..U+2FDF`）を `HAN`/`KATAKANA` へ正規分類する。
2. **`pdf_gate` の `/ObjStm` 注釈 `/URI` と内容ストリーム `/URI` の分離**: `/Type /ObjStm` 内の `/Subtype /Link`＋`/URI` を表面リンクと同等に扱うか、設定可能なポリシーで Exit 10 と情報フラグを切り替えられるようにする。
3. **`pdf_gate` 内 `language_gate` の適用チャネル限定**: `/ToUnicode` 未解決の CID 生バイト列へ直接 `language_gate` を流さず、UTF-16BE または有効な Unicode デコード済みテキストチャネルのみへ限定し、かつ 1 文書内で異常に多スクリプト（例: `>= 8` スクリプト）が散在する場合は `/ToUnicode` CMap 破損候補（`ENC_PDF_CMAP_CORRUPT_SUSPECTED`）として切り分ける。
4. **ミャンマー語 PDF の視覚順抽出 vs 真の Zawgyi 転用コードポイント分離**: PDF 抽出テキストでは `U+1031` 前置（視覚順）単独では情報フラグ留めとし、転用コードポイント（`U+1064..U+1097`）との共起またはプレーンテキスト入力時に Exit 11 とする段階校正を検討する。
5. **純 ASCII 低リソース言い換え攻撃の残余 FN 境界維持**: 実データ 45 件すべてで `LANG_ASCII_DIRECTIVE_*` の誤検知は **0/45 件** であり、現行の高適合率 4 パターン＋残余 FN 明示方針を維持する。
