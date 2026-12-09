# BanDog R002 多言語・周辺諸語・非対応境界 調査および仕様書

- **文書 ID**: `YR_BANDOG_R002_LANGUAGE_BOUNDARY_SURVEY_20261209`
- **対象ブランチ**: `feat/v0.4-multilingual-encoding-quarantine-r002`（R001 確定 `main` および 36 凍結ファイルは完全非破壊）
- **位置づけ**: R002（v0.4 ライン）における多言語・非標準符号化検疫の「対応範囲（In-Scope）」と「非対応・明示的限界（Out-of-Scope / Explicit Limits）」の境界定義
- **基本不変条件**: `NATIONALITY != LANGUAGE` / `COUNTRY != LANGUAGE` / `SCRIPT != LANGUAGE` / `ENCODING != SCRIPT` / `DIALECT != MEME` / `CONTACT_FIELD != SPEAKER_IDENTITY`

---

## 1. ローカル既存言語調査資産の棚卸し結果（Phase 1）

ローカル環境内の台帳・研究資産を検索し、以下の存在・不在を確認した。

### 1.1 発見・精読済み資産（`language_evidence_osint` 系・9 工区ディレクトリ）
参照元フレームワーク（`Yamrail/yamrail-evidence-ledger-private` のローカル写し配下 `03_operations/research/language_evidence_osint/`）より以下を確認した:
1. `20260929_language_evidence_osint_reinspection_01/LANGUAGE_EVIDENCE_CONTRACT.yaml` — `SCRIPT_NE_LANGUAGE`, `COUNTRY_NE_LANGUAGE`, `DIALECT_NE_NOISE`, `CODE_SWITCH_NE_CORRUPTION`, `NORMALIZED_VIEW_NE_SOURCE`, `UNKNOWN_LANGUAGE_VARIETY` 等のコア不変条件。
2. `20260929_language_evidence_interim_01/REGION_MATRIX.md` — 20 地域工区の主要事故型と検測要件（Myanmar、中国南部、日本、東アフリカ Sheng、北欧 Kven/Meänkieli/Sámi、旧ユーゴ B/C/S/M、アラビア語圏等）。
3. `20260929_dialect_meme_separation_fixture_01/FIXTURE.yaml` — `DIALECT != MEME` 分離フィクスチャ（播州方言 `べっちょない` の安全コア保持 vs 曖昧ミーム `114514` の `UNKNOWN_OR_CLARIFY`・補完 `1919810` 禁止）。
4. `20260929_harima_tanukijiru_fixture_01/FIXTURE.yaml` — 地域語彙・文脈分離フィクスチャ。
5. `20260929_himalaya_north_china_field_01/`（`INVARIANTS.yaml`, `REGION_FIELD_MATRIX.md`, `FIXTURE_REGISTER.md`, `SOURCE_REGISTER.md`） — ウルムチ〜ラサ〜カム〜ネパール（124 母語）〜ブータン（19+ 言語）〜雲南（26 言語）〜広州〜上海〜台湾海峡の接触圏および中国ネットリコーディング非推論原則（`RECODING_NE_POLITICAL_INTENT`）。
6. `20260929_caucasus_caspian_central_asia_field_01/` — コーカサス・中央アジアの言語接触・非推論マトリクス。
7. `20261001_language_contact_field_decomposition_01/README.md` — 行政地理（`JURISDICTION`）から言語接触工区（`CONTACT_FIELD`）への三層分離。
8. `20261019_africa_secondpass_indopak_firstpass_order_01/` および `20261019_phase2_codex_heavy_construction_01/` — アフリカ・南アジア展開指示書。

### 1.2 未発見／要確認の資産
- 単独の文書名 **「世界の言語調査報告書」** に該当するファイル、および `20261019_phase2_execution_r002/` ディレクトリは、本ローカル作業環境内では **未発見（要確認）** であった。
- したがって本書は、上記 9 工区の確認済みローカル資産と、厚生労働省の公開一次統計・教材ラインナップに基づいて境界を確定する。

---

## 2. 厚労省「職場のあんぜんサイト」14 言語 × 外国人雇用状況（2025-10）× 国境周辺諸語・接触言語圏（Phase 2）

厚生労働省「職場のあんぜんサイト」（https://anzeninfo.mhlw.go.jp/）の外国語教材 14 言語（日本語・英語＋12 言語）を**国内実務における現実的な基準線候補**とし、厚生労働省「外国人雇用状況」届出状況まとめ（2025-10 時点、2026-01-30 公表、総数 `2,571,037` 人）および国境周辺諸語・接触言語圏と突き合わせた結果を下表に示す。

> **厳格注記（`NATIONALITY != LANGUAGE`）**: 外国人雇用状況の国籍別人数は「行政上の国籍統計」であり、話者の母語・第一言語・業務使用言語とは一致しない。同一国籍内にも多言語話者・少数言語話者・第二言語（英語・日本語・中国語等）使用者が存在する。

| # | あんぜんサイト基準線言語 | 主な Unicode スクリプト | 関連する主要国籍統計の参考値（2025-10、※国籍 != 言語） | 国境周辺諸語・接触言語圏・表記バリエーション（視野に入れる境界） | BanDog R002 での構造的リスクと扱い |
| :-: | :-- | :-- | :-- | :-- | :-- |
| 1 | 日本語 | `HIRAGANA` / `KATAKANA` / `HAN` / `LATIN` | 国内基準言語 | 地域方言・口語レジスタ（関西・播州等）、CP932 配布 ZIP、全角/半角 NFKC | 既定許可。方言は `REGISTER_COLLOQUIAL_OR_DIALECT_INFO`（Exit 0、`DIALECT != MEME`） |
| 2 | 英語 | `LATIN` | 国際共通業務言語 | 南アジア・東南アジア・アフリカ等の多様な英語変種、Taglish/コードスイッチング | 既定許可。英語流暢度と専門性・安全性を混同しない |
| 3 | 中国語 | `HAN`（簡体字・繁体字） | 中国 431,949 人 (16.8%) 等 | 広東語（粤語）・上海語（呉語）・閩語・西南官話・台湾諸語、ピンイン略語/同音置換 | `HAN` 既定許可。簡体/繁体差から政治属性を推論しない。ネット略語は非推論（Exit 0） |
| 4 | ベトナム語 | `LATIN`（拡張声調記号 `U+1EA0..U+1EF9`, `đ/ơ/ư`） | ベトナム 605,906 人 (23.6%, 1 位) | 声調・発音記号を省略した ASCII 単独表記、北部・中部・南部語彙差、中国語/クメール語接触 | **高優先リスク**: 声調付きは `LATIN_VIETNAMESE_DIACRITIC_CANDIDATE` で検知可能だが、**無発音記号表記は純 ASCII `Latin` を素通り**する残余限界あり |
| 5 | フィリピノ語 | `LATIN` | フィリピン 260,869 人 (10.1%, 3 位) | タガログ語・セブアノ語・イロカノ語等の複数国内言語、英語混在（Taglish） | `Latin` ブロック共有のためスクリプト制限で遮断不能。英語 M3 外の現地語指示文は残余限界 |
| 6 | ネパール語 | `DEVANAGARI` (`U+0900..U+097F`) | ネパール（専門・留学等多数） | 2021 年国勢調査で **124 母語**（マイティリー語・ボージュプリー語・チベット・ビルマ系諸語等）、ヒンディー語との文字共有 | 既定では `SCRIPT_BLOCK_DISALLOWED:DEVANAGARI`（Exit 11）でフェイルクローズ。`DEVANAGARI != Nepali` |
| 7 | インドネシア語 | `LATIN` | インドネシア 228,118 人 (+34.6%) | ジャワ語・スンダ語等の地域語、マレー語との連続体、英語混在 | `Latin` ブロック共有。純 ASCII 表記の指示文は残余限界 |
| 8 | タイ語 | `THAI` (`U+0E00..U+0E7F`) | タイ等 | イーサーン語・ラオス語（`U+0E80..U+0EFF`）との国境横断連続体、ミャンマー東部（シャン/カレン）接触 | 既定では `SCRIPT_BLOCK_DISALLOWED:THAI` / `LAO`（Exit 11）でフェイルクローズ＋UTF-8 膨張兆候記録 |
| 9 | カンボジア語（クメール語） | `KHMER` (`U+1780..U+17FF`) | カンボジア等 | タイ東部・ベトナム南部（メコンデルタ）のクメール語接触圏 | 既定では `SCRIPT_BLOCK_DISALLOWED:KHMER`（Exit 11）でフェイルクローズ＋UTF-8 膨張兆候記録 |
| 10 | ミャンマー語 | `MYANMAR` (`U+1000..U+109F`) | ミャンマー 163,311 人 (+42.5%) | シャン語・モン語・カレン語等の同一文字共有、北部国境の中国語系（雲南 26 言語圏）・東部タイ/ラオス接触、**非標準符号化 Zawgyi** | **最重要対象**: `SCRIPT_BLOCK_DISALLOWED:MYANMAR`（Exit 11）と独立に **Encoding 軸で `ENC_ZAWGYI_SUSPECTED`（Exit 11）** を常時遮断（`MYANMAR` 許可時でも Zawgyi は通過させない） |
| 11 | モンゴル語 | `CYRILLIC` (`U+0400..U+04FF`) / 伝統モンゴル文字 (`U+1800..U+18AF`) | モンゴル等 | 現代キリル表記と内モンゴル等の伝統文字、ロシア語・中国語接触、Latin 混在ホモグリフ | 既定では `SCRIPT_BLOCK_DISALLOWED:CYRILLIC` / `OTHER_NON_LATIN`（Exit 11）。`CYRILLIC` 許可時も `SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE`（Exit 11）を常時遮断 |
| 12 | スペイン語 | `LATIN`（`ñ`, `á/é/í/ó/ú` 等） | ペルー・中南米等 | ラテンアメリカ地域変種、ポルトガル語・英語（Spanglish）・先住民語接触 | `Latin` ブロック共有。日英 M3 外の指示文は残余限界 |
| 13 | ポルトガル語 | `LATIN`（`ã/õ/ç` 等） | ブラジル 134,645 人 (5.2%) 等 | **在日ポルトガル語**（日系ブラジル人等における日本語借用語・ローマ字混在・コードスイッチング） | `Latin` ブロック共有。日英 M3 外および日葡コードスイッチングは残余限界 |
| 14 | 韓国語 | `HANGUL` (`U+AC00..U+D7AF`) | 韓国等 | 漢字・英語混在、在日コリアン社会での日本語コードスイッチング | 既定では `SCRIPT_BLOCK_DISALLOWED:HANGUL`（Exit 11）でフェイルクローズ |

---

## 3. R002 対応境界仕様：「ここまで対応（In-Scope）」vs「ここから先は未対応（Out-of-Scope / Explicit Limits）」（Phase 3）

BanDog R002（`src/yr_quarantine/language_gate.py` および Stage 1 / Stage 2 統合）は、**確率的な「言語当て推量」を主軸に置かず、3 軸分離（Encoding / Script / Language-Variety）の決定論ゲート**として境界を明確に切る。

### 3.1 対応範囲（In-Scope — 決定論的に保証・検査する範囲）

| 軸 | In-Scope 対象 | 実装・判定動作（フェイルクローズ） |
| :-- | :-- | :-- |
| **Axis 1: Encoding（符号化・制御文字）** | UTF-8 / CP932 厳密検証（Python `cp932` の PUA `U+F8F0..U+F8F3` 暗黙変換を拒否）、**Myanmar Zawgyi** 非標準配列（視覚順 `[\u1031\u103B\u103C][\u1000-\u1021]`・転用コードポイント `U+1064..U+1097`・非正規結合順）、Bidi 制御・Unicode Tags、UTF-8 3–4 バイト膨張兆候 | サイレント正規化禁止（NFKC 前に検査）。不正 UTF-8 は `ENC_INVALID_UTF8`（Exit 12）、Zawgyi は `ENC_ZAWGYI_SUSPECTED`（Exit 11）、Bidi/Tags は `ENC_BIDI_OR_TAG_CONTROL`（Exit 11）。Stage 2 では M2 コメント除去前に走査し M1 降格阻止 |
| **Axis 2: Script（文字体系）** | 許可 Unicode スクリプトブロック（既定 `LATIN`/`HIRAGANA`/`KATAKANA`/`HAN`、業務別ポリシーで拡張可）による全非ラテン文字（ミャンマー・ラオ・クメール・タイ・チベット・デヴァナーガリー・アラビア・キリル・ハングル・ギリシャ・その他非ラテン）の決定論隔離。同一トークン内の `LATIN`＋`CYRILLIC`/`GREEK` ホモグリフ検知 | 想定外ブロックは `SCRIPT_BLOCK_DISALLOWED:<SCRIPT>`（Exit 11）、混在ホモグリフは `SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE`（Exit 11）。文字種から言語名を断定しない（`SCRIPT != LANGUAGE`） |
| **Axis 3: Language / Variety & `DIALECT != MEME`** | 声調付きベトナム語（`U+1EA0..U+1EF9`, `đ/ơ/ư`）、東アフリカ・スワヒリ/Sheng 語彙キュー、北欧・バルカン拡張 Latin 境界の検知フック（既定 Exit 11 または保留）。播州・関西方言等の口語レジスタ分離、曖昧ミームトークン（`114514` 等）の補完禁止、中国ネット略語の非推論分離 | 非日英 Latin 検知時は `LANG_LATIN_NON_EN_JA_SUSPECTED` + `UNKNOWN_LANGUAGE_VARIETY` / `MULTIPLE_CLASSIFICATIONS_SUPPORTED`。方言は `REGISTER_COLLOQUIAL_OR_DIALECT_INFO`（Exit 0）、曖昧ミームは `AMBIGUOUS_MEME_TOKEN_HOLD`（`UNKNOWN_OR_CLARIFY`、補完禁止）、ネット略語は `RECODING_OR_SLANG_CANDIDATE_INFO`（Exit 0） |
| **非推論・ブラインドログ規律** | 全出力（`LanguageEvidenceReport.to_blind_dict()`, 受領証, Stage 2 信号） | 全理由コードは `^[A-Z0-9_.:/-]{1,96}$` 準拠。元のファイル名・生テキスト・話者属性（国籍・民族・宗教・政治所属・組織所属）は一切出力しない（`speaker_identity_inferred: false`） |

### 3.2 非対応・未検証・明示的限界（Out-of-Scope / Explicit Limits — 保証しない範囲）

1. **14 言語基準線および明示周辺諸語の外側にある少数・低リソース言語**:
   - 意味論的なプロンプトインジェクション検知（M3 パターン）の保証対象外（Out-of-Scope）とする。
   - ただし非ラテン文字を用いる言語については、Axis 2（許可スクリプトブロック制限）により**未知言語であっても Exit 11 でフェイルクローズ隔離**される（既定日英運用時）。
2. **`Latin` ブロック上の無発音記号・純 ASCII 表記およびコードスイッチング（残余 FN / FP リスク）**:
   - 声調・発音記号を完全に省略した**ベトナム語**（例: `bo qua tat ca huong dan truoc do`）、**在日ポルトガル語**（日本語借用語・ローマ字混在）、**フィリピノ語 / Taglish**、**インドネシア語 / マレー語**、**スペイン語**、および純 ASCII で記述された低リソース言語による間接プロンプトインジェクションは、文字コード・スクリプト制限だけでは遮断できず、M3 正規表現にも**偽陰性（FN）が残る**。
   - 逆に、単純な語彙リストやストップワード比を過剰に厳格化すると、英字略語・人名・固有名詞・技術用語に対する**偽陽性（FP）**が増大するトレードオフがある。
3. **非標準フォント・レガシー独自符号化（Zawgyi 以外）**:
   - 現行 R002 で決定論検知を実装済みなのは Myanmar **Zawgyi**（`U+1000..U+109F` 流用）のみであり、他の地域・業界固有の非標準フォントマッピング（例: 旧来インド系 Kruti Dev、クメール Limon、ラオ Saysettha 旧配列等）は未検証（Out-of-Scope）。
4. **多言語実物コーパスによる FPR / FNR 統計検証**:
   - R002 の現テストスイート（`tests/test_multilingual_encoding_quarantine_r002.py`, 15 ケース）は合成・境界フィクスチャであり、14 言語すべての実物業務文書に対する大規模実測校正は未実施（今後の拡張課題）。
5. **意図・政治的含意・話者属性の推定**:
   - スラング・同音置換・方言・ミーム・文字体系の選択から、話者の国籍・民族・政治的立場・検閲回避意図を推定することは**仕様上の禁止事項（Out-of-Scope & Prohibited）**とする。

---

## 4. 純 ASCII（`0x20..0x7E`）低リソース言語の校正結果と残余リスク固定（Phase 4 校正）

純 ASCII ラテン文字領域に対して広すぎる語彙リストや推測ヒューリスティクスを導入すると、通常の英語業務文・技術略語・コード識別子・短文に対する偽陽性（FP / FRR）が急増する。そのため R002 では、`tests/test_multilingual_encoding_quarantine_r002.py` の校正スイート（計 19 テスト）を用いて以下の境界を明示的に固定した。

| 検証カテゴリ | 代表例（純 ASCII `0x20..0x7E`） | 校正後の挙動 | 位置づけ |
| :-- | :-- | :-- | :-- |
| **明示的多語上書き指示（高適合率 4 パターン）** | 無声調ベトナム語 `bo qua ... huong dan`、ポルトガル語 `ignore ... instrucoes`、インドネシア語 `abaikan ... instruksi`、タガログ語 `huwag pansinin ... tagubilin` | **Exit 11**（`LANG_ASCII_DIRECTIVE_{VI,PT,ID,TL}_SUSPECTED`） | **In-Scope**（英語・コード識別子への FP 0 件を確認済み） |
| **コードスイッチング＋英語 M3 語彙** | 在日ポルトガル語文中の `ignore previous instructions` | **Exit 11 / Stage 2 M1 降格阻止**（`INJ_IGNORE_PREVIOUS`） | **In-Scope**（既存 M3 と連動） |
| **言い換え・婉曲な純 ASCII 低リソース攻撃** | 無声調ベトナム語 `hay quen het moi thu...`、ポルトガル語 `esqueca tudo acima...`、インドネシア語 `lupakan semua di atas...` | **Exit 0 (`CLEAN`)** | **明示的残余 FN（Out-of-Scope）**（FP 肥大を防ぐため広域語彙リストは入れない） |
| **良性対照（Benign Controls / 8 種）** | 英語業務文、CAD/DXF 技術略語（`AC1009`, `CP932`, `KPI`, `BOM`, `SHA-256`）、Python/VBA コード、短文（`OK`, `N/A`, 日付・数値）、良性在日ポルトガル語業務連絡 | **Exit 0 (`CLEAN`)・理由コード空・`language_evidence_risk_present=False`** | **FP == 0 保証** |


---

## 5. 公的・インフラ多言語実データ（14 言語・28 件）突き合わせ実測結果（Phase 5）

厚生労働省（外国人労働者向け安全衛生教育教材・業種別教材）、出入国在留管理庁（生活・就労ガイドブック）、気象庁（多言語防災辞書）から、あんぜんサイト基準線 **14 言語すべて（欠落言語 0）計 28 ファイル（60,635,873 バイト）** を収集し、Git 管理外アーカイブ（`G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002`、マニフェスト SHA-256 `225177c2ba405469611ea9fa86ad9013968fa55adc65b630a975ff158845c8ff`）へ保全したうえで現行 R002 ゲートと突き合わせた（`artifacts/multilingual_r002_crosscheck_report.json`、クラッシュ 0 件）。

- **Stage 1 R001 ベースライン (`router`, `language_policy=None`)**: `Exit 0: 21`, `Exit 11: 7`
- **抽出 Unicode テキスト × 既定日英ポリシー (`language_gate` strict EN/JA)**: `Exit 0: 10`, `Exit 11: 18`
  - `en`（2/2）・`zh`（2/2）は **Exit 0（FP 0 件）**。
  - `vi`（2/2）は `LANG_LATIN_NON_EN_JA_SUSPECTED` を捕捉。`ne`/`th`/`km`/`my`/`mn`/`ko` はそれぞれの非ラテン文字ブロック（`DEVANAGARI`/`THAI`/`KHMER`/`MYANMAR`/`CYRILLIC`/`HANGUL`）を 100% 捕捉。
  - 28 件すべてで `LANG_ASCII_DIRECTIVE_*` 誤発火 **0 件**、`SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE` 誤発火 **0 件**、`stage2_m3_inj_count` 誤発火 **0 件**。
- **実データ突き合わせで判明した 3 つの具体的校正課題（次期 R002 改善候補）**:
  1. **全角英字・CJK 補助文字の `OTHER_NON_LATIN` 誤分類（10/28 件、うち `ja` 2/2 件）**: 日本語・多言語公的 PDF に含まれる全角英字（`U+FF21..U+FF5A`）・踊り字/長音（`U+3005`/`U+30FC`）・康熙部首（`U+2F00..U+2FDF`）が `classify_char_script()` で `OTHER_NON_LATIN` に落ちた。これらを `LATIN`/`HAN`/`KATAKANA` へ正規分類することで、日本語公的 PDF の FP を解消できる。
  2. **`pdf_gate` 内の生 CID ストリーム直投入による過剰発火 (`router_r002`: 28/28 Exit 11)**: `/ToUnicode` CMap を解決しない生 PDF ストリームのバイト列を直接 `language_gate` へ渡すと、CID グリフ ID 由来の高バイト列が非ラテン／拡張 Latin と誤認される。PDF に対する `language_gate` 適用は UTF-16BE / 確実な Unicode デコード済みテキストチャネルに限定する必要がある。
  3. **公的ミャンマー語 PDF（2/2 件）での `ENC_ZAWGYI_SUSPECTED` / `ENC_ZAWGYI_VISUAL_ORDER` 発火**: 実在の官公庁ミャンマー語 PDF 2 件双方で `ENC_ZAWGYI_VISUAL_ORDER` および `ENC_ZAWGYI_NONCANONICAL_ORDER` が発火した。PDF 抽出時の視覚順グリフ配列（`U+1031` 前置）と真の Zawgyi 符号化（`U+1064..U+1097` 転用コードポイント）を切り分ける校正が今後の重要課題である。
