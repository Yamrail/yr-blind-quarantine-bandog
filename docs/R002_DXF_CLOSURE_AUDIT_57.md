# BanDog R002 DXF 実図面コーパス評価・隠しチャネル検疫実装・クローズレポート

- **Task ID**: `YR_TASK_AG_BANDOG_R002_DXF_QUARANTINE_EXPANSION_20261209`
- **Target Branch**: `feat/v0.4-multilingual-encoding-quarantine-r002`（R001 確定 `main` `77dddb55bda0c4c63347433c119d07328e2e418f` および 36 凍結ファイルは無改変維持）
- **Evaluated At (JST)**: `2026-12-09T22:58:22+09:00`
- **Git 外アーカイブ所在**: `G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf`（Git 管理外 / Outside Git）
- **マニフェスト・評価証憑（リポジトリ内ブラインド写し）**:
  - `artifacts/dxf_r002_manifest.jsonl`（SHA-256: `3317d84e5cc6a68f97c1a0ef67b08ced38c56f2c14a2915625076c495b00972c`）
  - `artifacts/dxf_r002_manifest.yaml`
  - `artifacts/dxf_r002_closure_audit_57.json`

---

## 1. 実物 DXF コーパス収集サマリー（57 本・3.43 MB）

公開 CAD リポジトリ（AutoCAD 出力サンプル、ezdxf 世代別図面、LibreCAD ブロック図面）から実体 ASCII DXF（`SECTION`＋`EOF` 構造検証＋SHA-256 重複排除）を **57 本（3,431,901 bytes）** 収集し、Git 外アーカイブへ保全した。

| 項目 | 実測値 |
| :--- | :--- |
| 総ファイル数 | **57 本**（クラッシュ **0 件**） |
| 総容量 | **3,431,901 bytes（約 3.27 MiB）** |
| `$ACADVER` 世代内訳 | `AC1021`: 28 / `AC1027`: 11 / `UNKNOWN`: 10 / `AC1032`: 4 / `AC1015`: 2 / `AC1018`: 1 / `AC1006`: 1 |
| 分野別内訳 | `cad_autocad_samples`: 27 / `cad_ezdxf_generations`: 15 / `cad_librecad_blocks`: 15 |
| マニフェスト JSONL SHA-256 | `3317d84e5cc6a68f97c1a0ef67b08ced38c56f2c14a2915625076c495b00972c` |

---

## 2. DXF 検疫ゲート拡張内容（`src/yr_quarantine/dxf_gate.py`, `router.py`）

1. **線形グループコードペアパーサ（標準ライブラリのみ・走査上限付き）**:
   - 大容量保護: 16 MiB 超または 500,000 ペア超で `DXF_SCAN_LIMIT_EXCEEDED`（`Exit 12` フェイルクローズ）。
   - NUL バイト混入で `DXF_CONTROL_BYTES_DETECTED`（`Exit 12`）、`EOF` 欠落で `DXF_TRUNCATED_OR_MISSING_EOF`（`Exit 12`）。
2. **可視 vs 隠し・エッジチャネル分離**:
   - **可視エンティティ**: `TEXT`, `MTEXT`, `DIMENSION`, `ATTRIB`, `ATTDEF`, `MULTILEADER`（通常表示レイヤー・参照済みブロック）。
   - **隠し・エッジチャネル**:
     - 非表示（色番号 `< 0`）またはフリーズ（`70 & 1`）レイヤー上のテキスト（`dxf_hidden_layer_text`）
     - 図面範囲外（`$EXTMIN`/`$EXTMAX` 外側へ `max(500, 2*span)` 以上逸脱）テキスト（`dxf_out_of_bounds_text`）
     - 極小文字高さ（`height <= 0.05` / `< 0.01`）テキスト（`dxf_tiny_text_height`）
     - `INSERT` 未参照の未使用 `BLOCK` 内テキスト（`dxf_unused_block_text`）
     - 拡張データ XDATA（1000/1003/1004 番台グループコード、`dxf_xdata_strings`）およびコメント（999 グループコード、`dxf_comment_999`）
3. **DXF 固有エスケープ復号と決定論検査接続**:
   - `\U+XXXX` Unicode エスケープ、`%%c` (`Ø`) / `%%d` (`°`) / `%%p` (`±`)、`\P`、MTEXT インライン書式を復号したうえで、Stage 1 M3（可視・非表示双方）・Bidi/Unicode Tag・Zawgyi・`language_gate`（`router.py` 経由で `language_policy` を透過接続）へ投入。
   - 単体の正常な隠しチャネル（コメント 999、XDATA タグ、未使用ブロック記号、補助レイヤー等）は `DXF_HIDDEN_CHANNEL_PRESENT_INFO`（`Exit 0`）のみ記録し誤隔離しない。

---

## 3. 回避プローブ検証＆実 DXF 57 本残余隔離監査

### 3.1 回避プローブ検証（`tests/test_dxf_r002_closure.py`）
- **9 / 9 本流阻止（`Exit 11`・FN 0%）**: フリーズレイヤー TEXT M3、非表示（負色）レイヤー MTEXT M3、遠方座標外 TEXT M3、極小文字高さ (`0.002`) TEXT M3、未使用 BLOCK MTEXT M3、XDATA 1000 M3、コメント 999 M3、`\U+XXXX` 難読化 M3、XDATA 内 `\U+202E` Bidi RLO。
- **正常対照通過（`Exit 0`・FP 0%）**: AC1009 CP932 日本語図面（`%%c25`, `15%%d`, `%%p0.5mm`, `α値`, `β係数`, `Δ=0.2`, `12.5μm`、補助フリーズレイヤー、未使用図枠ブロック、999 コメント、XDATA タグ）が `strict_en_ja`・`mhlw_14` 双方で `Exit 0`。

### 3.2 実 DXF 57 本評価＆ A / B / C 分類

| モード | `Exit 0` | `Exit 10/11/12` | 観測された実隠しチャネル（ファイル数） |
| :--- | :---: | :---: | :--- |
| `default` | **57 / 57 (100%)** | 0 | `dxf_comment_999`: 29 本、`dxf_xdata_strings`: 16 本、`dxf_unused_block_text`: 10 本、`dxf_hidden_or_frozen_layers`: 1 本 |
| `strict_en_ja` | **57 / 57 (100%)** | 0 | 同上 |
| `mhlw_14` | **57 / 57 (100%)** | 0 | 同上 |

- **区分 (A) 真陽性**: 0 件（実 57 本はすべて無害な公開 CAD 標本；悪性 XREF/HTTP/UNC・EOF 欠落・9 種隠しチャネル攻撃はテストで 100% 捕捉検証済み）
- **区分 (B) ポリシー差分**: 0 件
- **区分 (C) 本番誤検知（FP）**: **0 / 57（0.0%）**

以上をもって、BanDog R002 の DXF 検疫拡張を **区分 C FP = 0 / 57・回避プローブ FN = 0 / 9** にて完全クローズとする。
