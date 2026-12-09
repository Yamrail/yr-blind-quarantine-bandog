# BanDog クリーンルーム実装リファレンス（日本語版 / R001 準拠）

> **言語 / Language**: 日本語版（English version: [`docs/CLEAN_ROOM_SPEC.md`](CLEAN_ROOM_SPEC.md)）｜ **正本論文**: [`paper/BANDOG_JA_R001.md`](../paper/BANDOG_JA_R001.md)（S02・S05・付録 B 準拠）｜ **リファレンス実装**: [`README.ja.md`](../README.ja.md) / [`README.md`](../README.md)（`GNU AGPL-3.0-only`）

本書は、外部 OSS ライブラリや GitHub 接続が遮断された規制・閉域環境において、BanDog（v0.3.4 / R001 凍結基点 `8fa82466bc9152519a9b6078a0a390527e222e9e`）の決定論ゲートおよび Stage 2 契約を外部依存ゼロで独立再実装するための実務リファレンスです。

---

## 1. ディレクトリ構成・4 箱原子的契約・終了コード格子

- **4 箱（同一マウント上で `os.replace` により原子的遷移）**:
  - `00_inbox/`（未信頼流入）→ `10_quarantine/`（非実行検査・スナップショット作成、`stage2_pending/` 上限 256 件）→ `20_clean/`（`Exit 0` または Stage 2 検証済み＋解放直前 SHA-256 再照合一致のみ）または `90_escalated/`（`Exit 10 / 11 / 12 / 13`）。
- **終了コード優先度格子（単調非降格）**: `13 > 11 > 10 > 12 > 0`
  - `Exit 13`: 実行形式マジック（`MZ` / `ELF` / `Mach-O` / `LNK`）、Zip Slip、Zip Bomb（圧縮比 `> 100` かつ展開サイズ `> 16 MiB`）、真の DDE 実行式、VBA＋ライブ外部関係複合、Power Query 外部 I/O、PE/ELF DXF ポリグロット。
  - `Exit 11`: マクロ（OOXML VBA / XLM / OLE2 VBA / BIFF8 `BoundSheet8`）、ActiveX、PDF 高危険トークン・隠蔽 `/AA`・M3 指示文・不可視／可視性偽装 16 チャネル。
  - `Exit 10`: 外部到達（自動取得外部関係、UNC パス、`file://`、Word DDE、DXF 外部参照、隠蔽ストリーム内 `/URI`）。
  - `Exit 12`: 暗号化、破損、解析不能、拡張子対マジック不一致、サイズ／エントリ／深度／ストリーム上限超過（フェイルクローズ）。
  - `Exit 0`: 決定論的にクリーン。
- **ブラインドログ契約**: 受領証（`receipts/<job_id>.receipt.json`）および状態 JSON には固定語彙の理由コード（許可リスト正規表現 `^[A-Z0-9_.:/-]{1,96}$`）、SHA-256、バイト数、不透明な `job_id`、件数のみを出力し、元のファイル名・ホストパス・本文断片は一切記録しない。

---

## 2. Stage 1 決定論ゲート仕様（外部 OSS 依存ゼロ）

### 2.1 ルータ・アーカイブ ZIP・Office・OLE2・DXF 上限と規則
- 入力上限 `MAX_INPUT_BYTES = 16 MiB`（`16,777,216` バイト）、ZIP 展開合計上限 `MAX_TOTAL_UNCOMPRESSED_BYTES = 128 MiB`（`134,217,728` バイト）、最大エントリ数 `4096`、最大ネスト深度 `2`。
- 拡張子より先頭マジックバイトを優先。ZIP 汎用ビットフラグ bit 11 が 0 の場合は CP932 でメンバ名を復号（`CP932_ZIP_MEMBER_DETECTED`）。
- OOXML `.rels` は良性 `http://`/`https://`/`mailto:` ハイパーリンク（`Exit 0` + `FLAG_EXTERNAL_HYPERLINK_HTTP`）と自動取得外部関係（`Exit 10`）・危険スキーム（`Exit 13`）を厳密分離。
- レガシー `.xls` は Python `struct` ベースの CFB ウォーカーに加え、MS-XLS `BoundSheet8` 生レコード走査で BIFF8 XLM マクロシート疑いを `Exit 11` に倒す。
- DXF ゲートは AC1009 / CP932 を含む ASCII / バイナリ DXF を非実行で走査し、PE/ELF ポリグロットを `Exit 13`、UNC／外部参照を `Exit 10` とする。

### 2.2 PDF 決定論ゲート（16 チャネル・閾値・線形トークナイザ）
- デコード上限: ストリームあたり `4 MiB`（`4,194,304` バイト）、ファイル合計 `32 MiB`（`33,554,432` バイト）、最大 `2048` ストリーム。内容ストリーム解析上限: `512 KiB`（`524,288` バイト）／ストリーム、合計 `4 MiB`。超過は `Exit 12`。
- **H4 / H5 対策**: `/Name` 内の `#xx` 十六進エスケープ復元後に危険トークンを走査。各 `stream` から後方最大 `256 KiB`（`262,144` バイト）で `\d+ \d+ obj` 行頭アンカーを探索し、最大 4 段の `/Filter` 鎖（`/FlateDecode`、`/ASCII85Decode`、`/ASCIIHexDecode`）を展開。未解析のまま RFC 1950 zlib ヘッダや ASCII85 `~>` を示すストリームは `PDF_UNPARSED_ENCODED_STREAM`（`Exit 12`）へ昇格。
- **2D アフィン変換・座標境界**: `CTM × Tm × Tf` の実効フォントサイズ `0 < S_eff < 1.5 pt`（8 文字以上）で `PDF_TINY_EFFECTIVE_FONT`（`Exit 11`）。全 `/CropBox`・`/MediaBox` 和集合の外縁 `200 pt` 超（8 文字以上）で `PDF_OUT_OF_BOUNDS_TEXT`（`Exit 11`、`36 pt` 裁ち落としは通過）。
- **16 チャネル**: (1) ゼロ幅・ソフトハイフン（`U+200B/200C/200D/FEFF/2060/00AD`）分割、(2) Unicode Tags（`U+E0001..U+E007F`）・Bidi（`U+202A..U+202E`, `U+2066..U+2069`）、(3) `TJ` 単文字・負カーニング、(4) 十六進・八進エスケープ・行継続、(5) UTF-16BE BOM・NFKC 正規化、(6) 多段フィルタ鎖（最大 4 段）、(7) 大小混在・PDF コメント・複数 `/Contents` 結合、(8) 白地白文字・背景同色文字（矩形 `20×8 pt` 以上・色差 `<= 0.02`・12 文字以上）、(9) 極小フォント・行列縮小（`< 1.5 pt`）、(10) 領域外座標（`> 200 pt`）・ゼロ面積クリップ（`<= 0.01 pt`）、(11) ゼロアルファ（`/ca <= 0.02`）、(12) 混在 `3 Tr` 不可視文字（純粋全面スキャン OCR は除外）、(13) 汚染 OCR 層（`3 Tr` 内 M3）、(14) 非表示 OCG（`/OFF`、Unicode `str.isalpha() >= 80` または M3）、(15) 非表示注釈（`/F 2`, `/F 32`）・`/AcroForm /V`・XMP、(16) 増分更新（`%%EOF` 後追記の `3 Tr`・M3・隠蔽 `/URI`）。
- 字句解析は ReDoS 防止のため 1 パスの `O(N)` 線形状態機械トークナイザで実装する（擬似コード全文は [`paper/BANDOG_JA_R001.md`](../paper/BANDOG_JA_R001.md) Algorithm 1 参照）。

---

## 3. Stage 2（任意の SLM）固定契約・ガードレール・デーモン運用

- **固定重み・推論契約**: `Llama-3.2-1B-Instruct-Q4_K_M.gguf`（SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`）、公式プリアンプル（`Cutting Knowledge Date: December 2023` / `Today Date: 26 Jul 2024`）、単一 BOS、`--temp 0.0 --seed 42 -c 1536 -n 96`、GBNF スキーマ制約 [`schemas/verdict_schema.json`](../schemas/verdict_schema.json)、凍結 5 アンカー（`v4d`: `A1_exec`, `A2_network`, `A4_unknown_obfuscated`, `A_BENIGN_EN_VBA_FMT`, `A_BENIGN_JA_VBA_FMT`）。
- **不変ガードレール順序**: `M3`（生入力 9 パターン事前走査）→ `M2`（字句コメント除去 `<COMMENT_STRIPPED>`・難読化平坦化・AM_02 信号分離・`<<<UNTRUSTED_SAMPLE_BEGIN>>>` 境界フレーミング）→ `SLM` → `M1`（10 種の内部リスク信号のいずれかが真なら良性ラベルへの降格を阻止し `unknown` へ強制昇格）。
- **対象限定**: Stage 2 が判定できるのは Stage 1 理由が `OOXML_VBA_PROJECT_PRESENT` 単独のファイルのみ。抽出不能（64 K 文字超・予算枯渇・読めない `vbaProject.bin`・先頭チャンク不正）は `Exit 11` のまま残す。
- **2 レーン・先取りスケジューラ**: Win32 `GetLastInputInfo` / `GetSystemTimes` を用い、CPU `<= 35.0 %` かつ（静音時間帯またはアイドル `>= 180.0` 秒）でのみ Stage 2 を許可。200 ms 監視でアイドル `< 5.0` 秒になれば `terminate()` → 1.5 秒待機 → `kill()` し原子的に再投入（再試行上限 5 回）。既定スレッド数は予防的根拠として `-t 2` にクランプ。

---

## 4. 既知の言語・符号化カバレッジ限界（R001 時点）

- **非ラテン低リソース言語・Zawgyi**: 現行 Stage 1（7 パターン）／Stage 2（9 パターン）の M3 キーワード正規表現は英語と日本語の 2 言語に限定されており、ビルマ語・ラオス語・クメール語等の低リソース言語バイパスや UTF-8 バイトフォールバックによるトークン膨張リスクには未対応。またミャンマー語の非標準符号化 **Zawgyi**（`U+1000..U+109F` の独自流用）は UTF-8 構文検証と NFKC 正規化だけでは遮断できない。
- **`Latin` ブロック上の現場言語**: 厚生労働省「外国人雇用状況」届出状況まとめ（2025-10 時点、2026-01-30 公表）では外国人労働者総数 `2,571,037` 人（1 位ベトナム `605,906` 人 [23.6 %]、ミャンマー `163,311` 人 [+42.5 %]、ブラジル `134,645` 人 [5.2 %]）。特定技能外国人等による **ベトナム語**（声調・発音記号欠落表記により `Latin` ブロックへ収まり英語 M3 やスクリプト制限をすり抜け得るケースを含む）や、同じ `Latin` ブロック上で日本語借用語・コードスイッチングが混ざる **在日ポルトガル語**（日系ブラジル人等）のプロンプトインジェクション検知・制御は未対応であり、許可 Unicode スクリプトブロック制限ゲート・非標準配列検知・多言語評価ベンチマークは今後の拡張課題とする。
