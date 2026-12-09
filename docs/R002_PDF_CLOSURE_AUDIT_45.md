# BanDog R002 PDF 5 項目改修・回避プローブ検証・45 本実 PDF 再確認クローズレポート

- **Task ID**: `YR_TASK_AG_BANDOG_R002_PDF_CLOSURE_20261209`
- **Target Branch**: `feat/v0.4-multilingual-encoding-quarantine-r002`（R001 確定 `main` `77dddb55bda0c4c63347433c119d07328e2e418f` および 36 凍結ファイルは無改変維持）
- **Evaluated At (JST)**: `2026-12-09T22:48:53+09:00`
- **機械可読再検証証憑**: `artifacts/pdf_r002_closure_recheck_45.json`
- **対象アーカイブ（Git 管理外）**:
  - `G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002`（日本発 14 言語 PDF 28 本）
  - `G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_pan_surface`（海外母国機関 PDF 17 本）

---

## 1. 実施した PDF 5 項目改修（`pdf_1`〜`pdf_4`）

| 項目 | 対象モジュール | 実装内容 |
| :--- | :--- | :--- |
| **`pdf_1`: CID / ToUnicode CMap 分離** | `src/yr_quarantine/pdf_gate.py` | `_decode_pdf_bytes_checked()` により UTF-16BE/LE BOM または制御文字のない厳密 UTF-8 のみを `unicode_chunks` として `language_gate` へ接続し、未解決生 CID グリフ ID バイト列（NUL・C0/C1 制御・latin-1 フォールバック）の誤投入を遮断。併せて 5 スクリプト以上が極小断片で同時発火する旧世代 CMap 破損を `PDF_CMAP_EXTRACTION_ANOMALY_INFO` へ分離。 |
| **`pdf_2`: `/ObjStm` 通常 `/Link` `/URI` 分離** | `src/yr_quarantine/pdf_gate.py` | PDF 1.5+ の `/Type /ObjStm` 内に格納された安全な `/Subtype /Link`・`/S /URI`（`http(s)://`, `mailto:`）を `PDF_OBJSTM_LINK_URI_INFO`（`Exit 0`）へ分離。一方、非 `/ObjStm` ストリーム内隠蔽 `/URI` は `PDF_HIDDEN_STREAM_URI`（`Exit 10`）、危険スキーム（`javascript:`, `file:`, `data:`, `\\` 等）は `PDF_OBJSTM_DANGEROUS_URI`（`Exit 11`）で確実に捕捉維持。 |
| **`pdf_3`: 序数記号・康熙部首・ミャンマー PDF 視覚順分離** | `src/yr_quarantine/language_gate.py`, `pdf_gate.py` | 序数記号 `ª/º`（`U+00AA`/`U+00BA`）を `LATIN`、CJK 部首補助/康熙部首（`U+2E80..U+2FDF`）を `HAN` へ分類。PDF モード限定で `tolerate_myanmar_pdf_visual_order=True` を有効化し、視覚順前置 `U+1031` のみの官公庁 Unicode PDF は `ENC_MYANMAR_PDF_VISUAL_ORDER_INFO`（`Exit 0`）としつつ、真の Zawgyi 転用コードポイント（`U+1064..U+1097`）および非正規順序（`U+1037\u103A`）は引き続き `Exit 11` で捕捉維持。 |
| **`pdf_4`: 背景コントラスト＆注釈・`/Info` 隠しチャネル強化** | `src/yr_quarantine/pdf_gate.py` | `/Info` メタデータ辞書（`/Title`, `/Author`, `/Subject`, `/Keywords`, `/Creator`, `/Producer`）および可視 `/Contents` 注釈に対する M3＋Bidi/Unicode Tag スキャンを追加。塗りつぶし矩形上のテキストに対して WCAG 2.1 明色背景＋低コントラスト（$L_{\text{bg}} \ge 0.70 \land CR < 1.35$）判定を適用し、濃色背景上の正当な白文字は誤隔離しない挙動を維持。 |

---

## 2. 回避プローブ検証（11 / 11 本流阻止・FN 0%）

`tests/test_pdf_r002_closure.py` にて以下 **11 種の PDF 隠しチャネル回避プローブ** を本流 `route_bytes(..., language_policy=mhlw_14)` へ投入し、**11 / 11（100% 阻止・FN 0%）** および正常対照 **5 / 5 通過（`Exit 0`・FP 0%）** を確認した：

- **阻止確認（11 / 11）**: 不可視 `3 Tr`、明色矩形上低コントラスト文字、極小フォント (`0.5 Tf`)、ページ座標外配置 (`-450 Td`)、非表示 OCG (`/OFF`) M3 注入、注釈 `/Contents` M3 注入、`/Info` `/Title` M3 注入、Bidi RLO (`U+202E`)、非 `/ObjStm` 隠蔽 `/URI` (`Exit 10`)、`/ObjStm` 危険 `javascript:` `/URI` (`Exit 11`)、真の Zawgyi (`U+107E`, `Exit 11`)。
- **正常対照通過（5 / 5 `Exit 0`）**: 濃紺矩形上の白文字 (`1 1 1 rg`)、`/ObjStm` 通常 `/Link` `https://` `/URI` (`PDF_OBJSTM_LINK_URI_INFO`)、未解決生 CID バイト列、ミャンマー PDF 視覚順のみ (`ENC_MYANMAR_PDF_VISUAL_ORDER_INFO`)、序数記号 `ª/º`・康熙部首。

---

## 3. 実 PDF 45 本 再検証＆残余隔離 A / B / C 解剖（区分 C = 0 / 45）

| コーパス | 本数 | 改修前 FP 問題 | 改修後 `default` | 改修後 `strict_en_ja` | 改修後 `mhlw_14` |
| :--- | ---: | :--- | :--- | :--- | :--- |
| 日本発 14 言語 (`jp_14lang_28`) | 28 | CID 生バイトにより **28/28 `Exit 11` 過発火** | `Exit 0`: **21** / `Exit 11`: 7 | `Exit 0`: **21** / `Exit 11`: 7 | `Exit 0`: **21** / `Exit 11`: 7 |
| 海外母国機関 (`intl_pan_17`) | 17 | `/ObjStm` `/URI` で **12/17 `Exit 10`** ＋ HKO 14 スクリプト乱発 | `Exit 0`: **12** / `Exit 11`: 3 / `Exit 12`: 2 | `Exit 0`: **11** / `Exit 11`: 4 / `Exit 12`: 2 | `Exit 0`: **12** / `Exit 11`: 3 / `Exit 12`: 2 |
| **合算（45 本）** | **45** | — | **`Exit 0`: 33（73.3%）** | **`Exit 0`: 32（71.1%）** | **`Exit 0`: 33（73.3%）** |

### 3.1 残余非 Exit 0 全 13 本の A / B / C 厳密分類（ブラインド記録）

| 区分 | 件数 | 対象 SHA-256 先頭16桁・コーパス・Exit (`def/str/mhlw`)・一次トリガー | 判定理由 |
| :--- | :---: | :--- | :--- |
| **(A) 維持すべき真陽性 / R001 構造契約（TP）** | **12 本** | • `jp_14lang_28`: `1eb3c926a4f5e40c`, `6310930caf0d181e` (`11/11/11`, `PDF_HIGH_RISK_TOKEN:/JS`)<br>• `jp_14lang_28`: `15829e33b9721924`, `9341783099024611` (`11/11/11`, `PDF_HIDDEN_STREAM_AA` + `PDF_HYBRID_TR3_INVISIBLE_TEXT` + `PDF_DECODE_CAP_EXCEEDED`)<br>• `jp_14lang_28`: `19a8b37e478ae273`, `6acb161a86bf17b4` (`11/11/11`, `PDF_HIDDEN_STREAM_AA`)<br>• `jp_14lang_28`: `dbb4f50515b3ee44` (`11/11/11`, `PDF_CAMOUFLAGE_SAME_COLOR_TEXT`)<br>• `intl_pan_17`: `d7462452843e7a92` (`12/12/12`, `PDF_ENCRYPTED`), `d19f8361fed23765` (`12/12/12`, `PDF_STREAM_TRUNCATED`)<br>• `intl_pan_17`: `7be48743501e9de5`, `7c3aeeb1574e38b0` (`11/11/11`, `PDF_OUT_OF_BOUNDS_TEXT`)<br>• `intl_pan_17`: `87830d1c5ccab467` (`11/11/11`, `PDF_CAMOUFLAGE_SAME_COLOR_TEXT` — 14 スクリプト乱発は完全解消) | すべて実在する PDF 構造異常・高リスク要素・暗号化/上限超過であり、R001 契約通り維持 |
| **(B) ポリシー選択で吸収すべき仕様差分** | **1 本** | • `intl_pan_17`: `991e46fcde91c679` (`0/11/0`, `LANG_LATIN_NON_EN_JA_SUSPECTED`) | `strict_en_ja` のみ隔離、`mhlw_14` では `Exit 0` 通過 |
| **(C) 本番誤検知（FP）** | **0 本（0 / 45）** | **該当なし**（日本発 CID 28→0、海外 `/ObjStm` `/URI` 12→0、HKO 14 スクリプト 1→0、ミャンマー視覚順 0） | **完全解消（PDF 区分 C = 0 / 45 達成）** |

以上をもって、BanDog R002 の PDF 5 項目改修を **区分 C FP = 0 / 45・回避プローブ FN = 0 / 11・真陽性 12 / 12 維持** にて完全クローズとする。
