# BanDog R002 仕上げ：実 DXF 1,257 本広域収集・検疫ゲート実装・回避プローブ検証・全件監査クローズレポート

- **Task ID**: `YR_TASK_AG_BANDOG_R002_DXF_1000PLUS_FINALE_20261209`
- **Target Branch**: `feat/v0.4-multilingual-encoding-quarantine-r002`（R001 確定 `main` `77dddb55bda0c4c63347433c119d07328e2e418f` および 36 凍結ファイルは無改変維持）
- **Evaluated At (JST)**: `2026-12-09T23:36:05+09:00`
- **Git 外アーカイブ所在**: `G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf_1000plus`（Git 管理外 / Outside Git）
- **マニフェスト・監査証憑（リポジトリ内ブラインド写し）**:
  - `artifacts/dxf_1000plus_r002_manifest.jsonl`（SHA-256: `5ab8cd739a5f0ce8f5a07ffec38d6cd845993385f2d39c5cb65b1d340e41e31d`）
  - `artifacts/dxf_1000plus_r002_manifest.yaml`
  - `artifacts/dxf_1000plus_finale_audit.json`
- **収集・監査スクリプト**:
  - `scripts/harvest_dxf_1000plus_r002.py`
  - `scripts/audit_dxf_1000plus_r002.py`

---

## 1. 実 DXF 1,257 本 広域収集サマリー（4 系統・100.3 MiB）

ZIP 内 DXF 自動展開（親 ZIP URL・内部相対パス・実 DXF SHA-256 記録）および SHA-256 重複排除付きレジューム収集により、**ユニーク実 DXF 1,257 本（105,189,461 bytes / 約 100.32 MiB）** を Git 外アーカイブへ保全した。

| 軸 | 内訳 |
| :--- | :--- |
| **総ユニーク DXF 数** | **1,257 本**（ASCII DXF: **1,249** / Binary DXF: **8**、クラッシュ **0 件**） |
| **4 系統別件数** | `track_1_jp_public_civil_and_standards`: 110 / `track_2_global_and_jp_manufacturer_cad_parts`: 941 / `track_3_gis_survey_and_open_data_portals`: 17 / `track_4_bim_3d_and_multilingual_oss_cad`: 189 |
| **`$ACADVER` 世代網羅** | `AC1003` (1), `AC1006` (1), `AC1009` (14), `AC1012` (2), `AC1014` (4), `AC1015` (202), `AC1018` (17), `AC1021` (429), `AC1024` (367), `AC1027` (110), `AC1032` (42), `BINARY` (8), `UNKNOWN` (60) |
| **エンコード実測** | `ASCII`: 1,215 / `UTF-8`: 22 / `CP932_OR_LEGACY`: 12 / `BINARY`: 8 |

---

## 2. DXF 検疫ゲート実装拡張（`dxf_gate.py` / `router.py`）

- **全チャネル抽出**: 可視エンティティ（`TEXT`, `MTEXT`, `DIMENSION`, `ATTRIB`, `ATTDEF`, `MULTILEADER`, `ACAD_TABLE`）＋隠し/エッジチャネル（非表示負色/フリーズレイヤー、未使用 `BLOCK`、XDATA 1000 番台、コメント 999、極小文字高さ、遠方座標外、24bit True Color `420`・透過性 `440`）。
- **GIS / 測量大座標系 FP 防止**: `$EXTMIN`/`$EXTMAX` が欠落していても、実体クラウドの **IQR バウンディングボックス（Q1〜Q3）からの相対逸脱**で遠方座標を判定するため、UTM/平面直角座標系（数万〜数百万オーダー）での誤発火を根絶。
- **エスケープ復号＆文字コード吸収**: `\U+XXXX` および CP932 MIF `\M+1XXXX`・`%%c`/`%%d`/`%%p`・MTEXT 書式を復号して M3 / Bidi / Zawgyi / `language_gate` へ接続。UTF-8 → CP932 → CP1252 の段階デコードで欧州/国内レガシー図面の誤隔離を防止し、NUL 制御バイト・Binary DXF・16 MiB/500,000 ペア超過は `Exit 12` フェイルクローズ。

---

## 3. 回避プローブ検証（12 / 12 阻止・FN 0%）＆ 1,257 本全件監査（区分 C = 0 / 1,257）

### 3.1 回避プローブ＆正常対照（`tests/test_dxf_r002_closure.py`）
- **回避プローブ 12 / 12 阻止（FN 0%）**: フリーズレイヤー M3、Off（負色）レイヤー M3、遠方座標外 TEXT M3、極小文字高さ M3、未使用 BLOCK MTEXT M3、XDATA 1000 M3、コメント 999 M3、`\U+XXXX` 難読化 M3、Bidi RLO、Zawgyi ミャンマー語、True Color 白＋M3 複合（`DXF_CAMOUFLAGE_TRUECOLOR_COMPOSITE`）、NUL 制御バイト/Binary DXF (`Exit 12`)。
- **正常対照 100% 通過（FP 0%）**: GIS 大座標系（UTM `532400, 3948100`）、AC1009 CP932 土木標準図（`%%c`/`%%d`/`%%p`/`α`/`β`/`Δ`/`μm`）、メーカー部品 XDATA/ATTRIB カタログ URL・図枠外設計メモ。

### 3.2 実 DXF 1,257 本 全件監査結果（`artifacts/dxf_1000plus_finale_audit.json`）

| モード | `Exit 0` | `Exit 12` | `Exit 11` | 実図面内で走査した隠しチャネル出現数 |
| :--- | ---: | ---: | ---: | :--- |
| `default` | **1,249** | 8 | 0 | `dxf_comment_999`: **556 本**、`dxf_xdata_strings`: **505 本**、`dxf_unused_block_text`: **47 本**、`dxf_hidden_or_frozen_layers`: **33 本**、`dxf_hidden_layer_text`: **4 本**、`dxf_tiny_text_height`: **1 本** |
| `strict_en_ja` | **1,239** | 8 | 10 | 同上 |
| `mhlw_14` | **1,248** | 8 | 1 | 同上 |

### 3.3 非 Exit 0 全 18 本の A / B / C 厳密分類（ブラインド記録）

| 区分 | 件数 | 対象（SHA-256 先頭16桁）と一次トリガー | 判定 |
| :--- | :---: | :--- | :--- |
| **(A) 維持すべき真陽性（TP）** | **8 本** | `b07027ee1c77706b`, `e32574bd85fda88e`, `240298cb6760971e`, `486501688eae1ba6`, `1e7a904d67bc7036`, `c65782683815ff0f`, `177a97e5dc86ca10`, `bdbe44e042bc6f56` (`ex=12/12/12`, `UNSUPPORTED_OR_REJECTED_MAGIC:DXF_BINARY`) | 実 Binary DXF のフェイルクローズ（TP 維持） |
| **(B) ポリシー選択・仕様合致** | **10 本** | • `b476d3e53fe24c1d` (`AC1009`, `ex=0/11/11`): 単一トークン内に Latin `ABC` と 3 連続ギリシャ文字 `U+03B1 U+03B2 U+03B3` が混在するエンコード試験図面（`SCRIPT_BLOCK_DISALLOWED:GREEK` + `SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE`、仕様通り捕捉）<br>• `strict_en_ja` 限定 9 本（`ex=0/11/0`）: 欧州拡張ラテン 7 本＋ハングル 2 本（`mhlw_14` で全件 `Exit 0` 通過） | ポリシー選択およびホモグリフ/ギリシャ語仕様に完全合致 |
| **(C) 本番誤検知（FP）** | **0 本（0 / 1,257）** | **該当なし**（M3 FP 0、Bidi/Zawgyi FP 0、GIS 大座標 FP 0、TrueColor FP 0、CP932/CAD 記号 FP 0） | **区分 C = 0 / 1,257 達成** |

---

## 4. R002 全 3 ドメイン統合クローズ実績

| 対象ドメイン | 実データ評価数 | 区分 C（純粋 FP） | 回避プローブ（FN） | 状態 |
| :--- | :---: | :---: | :---: | :---: |
| **Office 三点セット（DOCX/XLSX/PPTX）** | **152 本（20 言語）** | **0 / 152 (0.0%)** | **0 / 7 (100% 阻止)** | クローズ済 |
| **PDF** | **45 本（19 言語）** | **0 / 45 (0.0%)** | **0 / 11 (100% 阻止)** | クローズ済 |
| **DXF（CAD 図面）** | **1,257 本（4 系統・全世代）** | **0 / 1,257 (0.0%)** | **0 / 12 (100% 阻止)** | **クローズ完了** |
| **R002 総合計** | **1,454 本** | **0 / 1,454 (0.0%)** | **0 / 30 (100% 阻止)** | **全ドメイン完遂** |
