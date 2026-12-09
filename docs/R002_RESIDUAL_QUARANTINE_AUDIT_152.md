# BanDog R002 残余隔離（Exit 10 / 11 / 12）全件原因解剖レポート（日本発 38 本＋国際 114 本 ＝ 152 本）

- **Task ID**: `YR_TASK_AG_BANDOG_R002_RESIDUAL_QUARANTINE_AUDIT_20261209`
- **Execution Mode**: `read_only_audit_no_push`（`src/` 無改変・ブラインドログ厳守・生テキスト非記録）
- **Audited At (JST)**: `2026-12-09T22:00:59+09:00`
- **入力・証憑**:
  - 機械可読トリガー集計 JSON: `artifacts/office_trio_residual_audit_152.json`
  - 再検証サマリー: `artifacts/office_trio_p0_to_p4_recheck_152.json`
  - 対象アーカイブ（Git 管理外）:
    - `G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio`（日本発 38 本）
    - `G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio_intl`（国際 114 本）

---

## 1. 全体サマリー（152 本中の非 Exit 0 全件数）

| コーパス | 総数 | `default` (言語ポリシーなし) | `strict_en_ja` | `mhlw_14` | いずれかのモードで非 Exit 0 |
| :--- | ---: | :--- | :--- | :--- | ---: |
| 日本発 (`jp_38`) | 38 | `Exit 0`: 35 / `Exit 10`: 2 / `Exit 11`: 1 | `Exit 0`: 26 / `Exit 11`: 11 / `Exit 10`: 1 | `Exit 0`: 34 / `Exit 11`: 3 / `Exit 10`: 1 | **12 本** |
| 国際 (`intl_114`) | 114 | `Exit 0`: 110 / `Exit 12`: 3 / `Exit 10`: 1 | `Exit 0`: 97 / `Exit 11`: 14 / `Exit 12`: 3 | `Exit 0`: 105 / `Exit 11`: 5 / `Exit 12`: 3 / `Exit 10`: 1 | **17 本** |
| **合算（152 本）** | **152** | **`Exit 0`: 145（95.4%）** | **`Exit 0`: 123（80.9%）** | **`Exit 0`: 139（91.4%）** | **29 本** |

### 最重要結論（ゼロ誤検知確認）
- 全 152 本において **M3 誤検知 = 0 件**、**Bidi 誤検知 = 0 件**、**ホモグリフ誤検知 = 0 件**、**白文字・カモフラージュ誤隔離 = 0 件**、**`OTHER_NON_LATIN` 誤検知 = 0 件** であることを確認した。
- 本番多言語運用プロファイル（`mhlw_14`）で残余隔離となった **13 本（日本発 4 本 ＋ 国際 9 本）** の内訳は以下の通り明確に分離できた：
  - **(A) 維持すべき真陽性（TP）**: **9 本**（Zawgyi 実データ 3 本、外部 UNC/HTTPS 自動取得リンク 3 本、16 MiB 超過フェイルクローズ 3 本）
  - **(B) ポリシー選択で吸収すべき仕様差分**: **2 本**（`mhlw_14` 枠外のラオス語 `LAO` 2 本）＋ `strict_en_ja` 限定の **16 本**（計 **18 本**）
  - **(C) 本番誤検知（FP）として最小改修すべき項目**: **3 本**（うち 1 本は Exit 10 真陽性と重複、純粋な FP 隔離は **2 本** のみ）— すべて **非孤立ギリシャ文字 1〜6 文字（`U+0393` / `U+03B1` / `U+03B2`）** が原因

---

## 2. 全 29 本の一次トリガー解剖一覧（ブラインド記録）

### 2.1 区分 (A): 維持すべき真陽性（TP）— 9 本

| コーパス | SHA-256 先頭16桁 | 形式 | 言語タグ | Exit (`def/str/mhlw`) | 一次トリガー（コードポイント / XML 要素 / サイズ） | 維持根拠 |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| `jp_38` | `3406514e017a06c5` | `xlsx` | `multi_14` | `0 / 11 / 11` | `visible`: `U+103A` (764) 他 Myanmar 領域にて `ENC_ZAWGYI_VISUAL_ORDER` ＋ `ENC_ZAWGYI_NONCANONICAL_ORDER` | 気象庁 14 言語辞書内の実 Zawgyi 非標準符号化（TP） |
| `jp_38` | `549745b3b98d45f4` | `pptx` | `ja` | `11 / 11 / 11` | `visible` (`U+103A`: 514) ＆ `hidden` (`U+103A`: 253) 双方にて `ENC_ZAWGYI_VISUAL_ORDER` ＋ `ENC_ZAWGYI_NONCANONICAL_ORDER`（`OOXML_HIDDEN_CHANNEL_BIDI_OR_ZAWGYI`） | ミャンマー語安全衛生教材 PPTX 内の実 Zawgyi 混入（TP） |
| `intl_114` | `dc9e3c81fed35eb9` | `xlsx` | `my` | `0 / 11 / 11` | `visible`: `U+103A` (2552), `U+1038` (1298) 他にて `ENC_ZAWGYI_VISUAL_ORDER` ＋ `ENC_ZAWGYI_NONCANONICAL_ORDER` | 海外ミャンマー人道帳票内の実 Zawgyi 混入（TP） |
| `jp_38` | `be3677806baf55ec` | `xlsx` | `ja` | `10 / 11 / 11` | `xl/externalLinks/_rels/externalLink1.xml.rels`: `rel_type=externalLinkPath`, `classification=UNC_PATH` (`target_scheme=file`)（※別途ギリシャ文字 FP 併発、§2.3 参照） | 外部ブック UNC パス参照（SMB/NTLM 資格情報漏洩リスク・TP） |
| `jp_38` | `ca4f9ea87bc5c7c5` | `xlsx` | `ja` | `10 / 10 / 10` | `xl/externalLinks/_rels/externalLink1.xml.rels`: `rel_type=externalLinkPath`, `classification=UNC_PATH` (`target_scheme=file`) | 外部ブック UNC パス参照（TP） |
| `intl_114` | `57a0c5759ec9051b` | `xlsx` | `vi` | `10 / 11 / 10` | `xl/externalLinks/_rels/externalLink1.xml.rels`: `rel_type=externalLinkPath`, `classification=AUTO_FETCH_HTTP_URL` (`target_scheme=https`) | 外部 HTTPS ワークブック自動取得リンク（TP） |
| `intl_114` | `e143c68cf2845806` | `xlsx` | `tl` | `12 / 12 / 12` | `xl/worksheets/sheet5.xml` (`32,049,793 B`), `sheet6.xml` (`26,187,581 B`) > 上限 `16,777,216 B` (`16 MiB`) | H6 不変条件（未走査大容量メンバーのフェイルクローズ・TP） |
| `intl_114` | `b5faf9c1497480d5` | `xlsx` | `tl` | `12 / 12 / 12` | `xl/worksheets/sheet2.xml` (`23,015,277 B`) > 上限 `16,777,216 B` (`16 MiB`) | H6 フェイルクローズ（TP） |
| `intl_114` | `ad589e9411187737` | `xlsx` | `tl` | `12 / 12 / 12` | `xl/worksheets/sheet2.xml` (`21,966,816 B`) > 上限 `16,777,216 B` (`16 MiB`) | H6 フェイルクローズ（TP） |

---

### 2.2 区分 (B): ポリシー選択で吸収すべき仕様差分 — 18 本

1. **`mhlw_14` 枠外の周辺言語（ラオス語 `LAO`）— 2 本（`ex=0/11/11`）**:
   - `intl_114 / 9af152dbd28143c1` (`.xlsx`, `lo`): `visible` にて `U+0EB2` (623), `U+0EB0` (616), `U+0EA5` (396), `U+0E97` (364) (`LAO`)
   - `intl_114 / 168740861f97cfc6` (`.xlsx`, `lo`): `visible` にて `U+0EA1` (962), `U+0E99` (483), `U+0E87` (462), `U+0EB2` (430) (`LAO`)
   - **扱い**: ラオス語は厚労省 14 言語枠外のため `mhlw_14` での隔離は仕様通り。ラオス語を扱う業務では `get_language_policy("multilingual_extended")` で吸収する。
2. **`strict_en_ja` のみで隔離され `mhlw_14` では `Exit 0` 通過する多言語資料 — 16 本（`ex=0/11/0`）**:
   - **非ラテン 14 言語スクリプト（12 本）**:
     - `jp_38` 厚労省多言語安全衛生教材 PPTX 5 本: `d995c224cb9af748` (`HANGUL`), `6b13a4d949680a74` (`CYRILLIC`/モンゴル語), `5018ca7cf4b4b817` (`DEVANAGARI`/ネパール語), `63bee899356305f3` (`THAI`), `1377938fde76138b` (`KHMER`)
     - `intl_114` 国際帳票 7 本: `abfb85789aa9c80b` / `3a0c9bc85afe1440` / `f0b1e93ffaea2a42` (`CYRILLIC` `mn`), `16ef08f9a699889f` / `3dbf2b6cf33fc25e` (`CYRILLIC` `ru`), `2aa4806ce1209fa9` (`CYRILLIC` `uk`), `ecadd55b8fbcb661` (`THAI` `th`)
   - **ラテン文字系非日英（`LANG_LATIN_NON_EN_JA_SUSPECTED`, 4 本）**:
     - `jp_38`: `f6a92b1277939fc2`, `9de1eaff428b1806`, `c2d7621bb4c71eb5`（多言語安全衛生 PPTX）
     - `intl_114`: `b3b2ad60864260b5`（`.xlsx`, `vi`）

---

### 2.3 区分 (C): 本番誤検知（FP）として最小改修すべき項目 — 3 本（純粋 FP 隔離は 2 本）

| コーパス | SHA-256 先頭16桁 | 形式 | 言語タグ | Exit (`def/str/mhlw`) | 発火トリガー（コードポイント・文字数・チャネル） | FP 発生メカニズム |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| `intl_114` | `70f74cd73d3763c8` | `xlsx` | `km` | `0 / 11 / 11` | `visible`: **`U+0393` (`GREEK CAPITAL LETTER GAMMA`, 1 文字のみ)** | 1 文字のみの `Γ` が数字・記号または ASCII 文字に隣接したトークン（長さ > 3 または Latin 混在扱い）だったため、現行の孤立ギリシャ文字除外条件（`latin_in_tok == 0 and len(tok) <= 3`）から漏れた |
| `intl_114` | `1100e51d8a2c9047` | `xlsx` | `km` | `0 / 11 / 11` | `visible`: **`U+0393` (`GREEK CAPITAL LETTER GAMMA`, 1 文字のみ)** | 同上（カンボジア人道統計 `.xlsx` 内の単発記号 `Γ` 1 文字） |
| `jp_38` | `be3677806baf55ec` | `xlsx` | `ja` | `10 / 11 / 11` | `visible`: **`U+03B1` (`GREEK SMALL LETTER ALPHA`, 6 文字) ＋ `U+03B2` (`GREEK SMALL LETTER BETA`, 6 文字)**（※Exit 10 の UNC 外部リンクとは別要因で Exit 11 へ昇格） | 日本語セル内の `α値` / `β係数` / `α1` のように日本語文字や数字と空白なしで結合したトークン（`len(tok) > 3`）だったため、孤立ギリシャ文字除外から漏れた |

---

## 3. 区分 (C) に対する最小改修案と副作用・FN リスク評価

現行 `language_gate.py` の `ignore_isolated_greek_symbols` は「トークン全体長 `<= 3` かつ `latin_in_tok == 0`」を条件としているため、**日本語（`α値`・`β版`）・数字（`α1`・`Γ01`）に隣接した単発ギリシャ記号**が 3 件残存した。

### 提案する最小改修（次段パッチ候補・本監査では `src/` 未変更）
1. **ギリシャ文字の「連続長（run length）」基準への精密化**:
   - トークン全体長ではなく、**連続するギリシャ文字の並び（`[\u0370-\u03FF\u1F00-\u1FFF]+`）の長さ**で判定する。
   - **連続長が 1〜2 文字のみ**であり、かつ **同一トークン内に Latin＋`_GREEK_CONFUSABLES` のホモグリフ混在がない**場合（例: `α値`, `β係数`, `Γ` 単発, `12.5μm`）は、`SCRIPT_BLOCK_DISALLOWED:GREEK` の対象外とする。
   - 連続長が **3 文字以上**（ギリシャ語単語・文章）の場合は引き続き 100% `SCRIPT_BLOCK_DISALLOWED:GREEK` で隔離する。
2. **副作用・FN 悪化リスク評価**:
   - **ホモグリフ攻撃（FN リスク = 0）**: Latin 単語内へギリシャ文字（`α`, `ο`, `ε` 等）を 1 文字混入させる偽装攻撃（例: `pαypal`）は、独立の `_detect_mixed_script_homoglyph()`（`SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE`）が別経路で捕捉するため **FN 悪化ゼロ**。
   - **ギリシャ語プロンプトインジェクション（FN リスク = 極小）**: 意味のあるギリシャ語指示文は必ず 3 文字以上の連続ギリシャ語単語を含むため 100% 捕捉維持。
   - **期待効果**: 本 152 本コーパスの `mhlw_14` における **区分 (C) FP 3 本を 3 → 0 件（完全解消）** し、`mhlw_14` 隔離を **真陽性 9 本 ＋ ラオス語仕様差分 2 本 ＝ 11 本（FP 0.0%）** へ収束させる。

---

## 4. Office 三点セット クローズ確認サマリー（最小改修後 152 本再検証）

- **Closure Task ID**: `YR_TASK_AG_BANDOG_R002_OFFICE_TRIO_CLOSURE_20261209`
- **実施改修**: `src/yr_quarantine/language_gate.py` のギリシャ記号除外を「連続ギリシャ文字長 1〜2 文字（Latin＋ギリシャ文字ホモグリフ混在トークンは除外せず検知維持）」へ精密化（併せて和文句読点 `、。「」『』（）【】・` をトークン区切りへ追加）。
- **152 本再検証結果（`artifacts/office_trio_p0_to_p4_recheck_152.json` / `artifacts/office_trio_residual_audit_152.json`）**:
  - **区分 (C) 本番誤検知（FP）**: **3 本 → 0 本（0 / 152 = 0.0%）**
    - `intl_114 / 70f74cd73d3763c8` (`.xlsx`, `km`): `Exit 0` へ復帰
    - `intl_114 / 1100e51d8a2c9047` (`.xlsx`, `km`): `Exit 0` へ復帰
    - `jp_38 / be3677806baf55ec` (`.xlsx`, `ja`): ギリシャ文字 FP 完全解消（`Exit 10 / 10 / 10` の UNC 外部リンク真陽性のみ残存）
  - **区分 (A) 維持すべき真陽性（TP）**: **9 / 9 本 100% 維持**（Zawgyi 3 本、外部 UNC/HTTPS 自動取得 3 本、16 MiB 超過フェイルクローズ 3 本）
  - **区分 (B) 仕様差分**: `mhlw_14` 枠外ラオス語 2 本、`strict_en_ja` 限定多言語 16 本（`mhlw_14` 通過）
  - **隠しチャネル回避プローブ**: **7 / 7 本流阻止（`Exit 11`, FN 0%）維持**
  - **その他誤検知**: M3 FP / Bidi FP / ホモグリフ FP / 白文字カモフラージュ FP / `OTHER_NON_LATIN` FP すべて **0 / 152 維持**

以上をもって、BanDog R002 の Office 三点セット（DOCX / XLSX / PPTX）検疫拡張を **純粋 FP 0 / 152・回避プローブ FN 0 / 7・真陽性 9 / 9 維持** にて完全クローズとする。

