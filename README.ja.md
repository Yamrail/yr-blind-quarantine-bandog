# YamRail ブラインド検疫デーモン ＆ BanDog Stage 2

> **言語 / Language**: 日本語版技術ガイド（英語版正本: [`README.md`](README.md) — R001 凍結ファイル 36 件の一部として 1 バイトも変更せず維持しています）｜ **Jxiv R001 プレプリント 3 点セット**: [日本語正本 (`paper/BANDOG_JA_R001.md`)](paper/BANDOG_JA_R001.md) / [英語副本 (`paper/BANDOG_EN_R001.md`)](paper/BANDOG_EN_R001.md) / [和英対照表 (`paper/BANDOG_JA_EN_Alignment_R001.md`)](paper/BANDOG_JA_EN_Alignment_R001.md)｜ **クリーンルーム実装リファレンス**: [日本語 (`docs/CLEAN_ROOM_SPEC.ja.md`)](docs/CLEAN_ROOM_SPEC.ja.md) / [English (`docs/CLEAN_ROOM_SPEC.md`)](docs/CLEAN_ROOM_SPEC.md)

非実行・厳格なブラインドログ・4 箱の原子的なファイル検疫デーモンであり、`llama.cpp` の Vulkan iGPU オフロードおよび安全な CPU フォールバックを備えたアイドル連動型の局所 SLM（`BanDog Stage 2`）を統合しています。

### デュアルトラック採用方針（クリーンルーム実装 ＆ AGPL-3.0）

> 「デュアルトラック（Dual-track）」は 2 つの採用経路を指すものであり、デュアルライセンスではありません。本リポジトリのライセンスは **GNU AGPL-3.0-only**（SPDX: `AGPL-3.0-only`）単一ライセンスです。

1. **クリーンルーム実装に配慮した仕様公開（規制環境・閉域環境向け）**:
   外部 OSS ライブラリやビルド済みバイナリの持ち込みが規程で禁止された組織・閉域端末であっても、技術者は本プレプリント（日本語正本 [`paper/BANDOG_JA_R001.md`](paper/BANDOG_JA_R001.md)、英語副本 [`paper/BANDOG_EN_R001.md`](paper/BANDOG_EN_R001.md)、和英対照表 [`paper/BANDOG_JA_EN_Alignment_R001.md`](paper/BANDOG_JA_EN_Alignment_R001.md)、および同ディレクトリの各 PDF）と設計仕様書（`specs/`）に公開されているアルゴリズム・状態機械・数式・Stage 1 / Stage 2 M3 正規表現・凍結 v4d アンカー・`llama.cpp` 実行フラグ・`verdict_schema.json`・校正済み閾値表を、クリーンルーム実装仕様として利用できます。付録 B の合成テストベンチに対するバイト単位自動生成ツールの提供は既知課題 #6 で追跡しています。
2. **GNU AGPL-3.0-only リファレンス実装（オープン利用環境向け）**:
   外部オープンソースソフトウェアの利用が許可される環境向けに、本リポジトリは **GNU Affero General Public License v3.0 only**（SPDX: `AGPL-3.0-only`、[`LICENSE`](LICENSE) 参照）のもとで完全な Python 3.11+ 標準ライブラリ実装を提供します。

- **実行時依存方針**: Python 3.11+ 標準ライブラリおよび Win32 `ctypes` API のみ（`src/` 配下にサードパーティ製インポートは 0 件）。
- **非実行不変条件**: 未信頼ファイルを Office / PDF / CAD ビューアで開くことはなく、マクロ・スクリプト・DDE・外部ネットワーク通信を一切実行しません。
- **ブラインドログ不変条件**: 受領証・状態 JSON・監査ログは固定語彙の理由コード・SHA-256 ハッシュ・不透明な `job_id`・件数のみを記録し、元のファイル名・生文書テキスト・コード断片は一切出力しません。

---

## アーキテクチャ（4 箱の原子的契約 ＆ 2 レーン処理）

4 つのディレクトリ（4 箱）は同一のファイルシステムマウント上に配置し、状態遷移には原子的な `os.replace` を用います。

- `00_inbox/` — 未信頼ファイルの流入先。
- `10_quarantine/` — 非実行検査中の隔離領域（`10_quarantine/stage2_pending/` は Stage 2 のアイドル待ち行列を保持し、`20_clean/` へ早期露出させません）。
- `20_clean/` — クリーンな成果物のみ（`Exit 0`、または Stage 2 の `M3 -> M2 -> SLM -> M1` で無害と確認済み）。
- `90_escalated/` — ポリシー保留・能動コンテンツ・非対応形式・敵対的成果物（`Exit 10 / 11 / 12 / 13`）。
- `receipts/` — 不透明な `job_id` をキーとするブラインド JSON 受領証。

### Stage 1 決定論ゲート（`src/yr_quarantine/`）
- **マジックバイト優先ルータ**（`router.py`）: Zip Bomb の AND 条件（`ratio > 100 AND uncompressed > 16 MiB`）、Zip Slip／パストラバーサル（`Exit 13`）、CP932 メンバ名復号、補助 PNG/JPEG/プレーンテキスト許可リスト（`Exit 0`）、実行可能拡張子および実行形式マジック拒否リスト（`Exit 13`）。
- **Excel / Office ゲート**（`excel_gate.py`、`office_gate.py`）: OOXML 関係の分離（良性 `http/https/mailto` ハイパーリンク `Exit 0` vs 自動取得 `Exit 10` vs VBA＋外部関係複合 `Exit 13`）、真の DDE（`Exit 13`）、OLE2 CFB ウォーカー、Power Query M コード検査。
- **PDF ゲート v0.3.2**（`pdf_gate.py`）: 多段フィルタ復号（`/FlateDecode`、`/ASCII85Decode`、`/ASCIIHexDecode`）、増分更新走査、PDF 文字列／十六進／UTF-16BE／TJ 配列正規化＋M3 間接プロンプトインジェクション走査、Unicode Tags／Bidi／ZWSP 検出、線形時間 O(N) 状態機械による内容ストリーム偽装検査器（16 攻撃種／18 サブケース捕捉、`FN == 0`、良性対照 5/5 通過、`FP == 0`）。
- **DXF ゲート**（`dxf_gate.py`）: 非実行の ASCII / バイナリ DXF 検査（レガシー AC1009 / CP932 を含む）。

### Stage 2 BanDog エンジン ＆ アイドル・スケジューラ（`src/yr_bandog/`、`src/yr_quarantine/scheduler.py`）
- **固定実行時契約**: `Llama-3.2-1B-Instruct-Q4_K_M.gguf`（`sha256=6f85a640...`）、凍結 `v4d` 校正アンカー、単一 BOS、`temp=0.0`、`schemas/verdict_schema.json`、不変ガードレール順序 `M3 -> M2 -> SLM -> M1`。
- **iGPU 自動検出 ＆ フォールバック**: `auto_igpu_or_polite` は GPU デバイスを検出した場合に `tools/llama_igpu/llama-completion.exe`（Vulkan `-ngl 99`、`-t 2`、`IDLE_PRIORITY_CLASS`）を優先し、GPU バックエンド不在時は即座に CPU 穏当設定（`-ngl 0`、`-t 2`、`IDLE_PRIORITY_CLASS`）へ安全フォールバックします。
- **アイドル連動の先取り（プリエンプション）**: 利用者のアイドル時間（`user32.GetLastInputInfo`）とシステム CPU 使用率（`kernel32.GetSystemTimes`）を監視します。Stage 2 推論中に利用者が復帰した場合、子プロセスを確実に終了させ（ゾンビ 0 件）、ジョブを `10_quarantine/stage2_pending/` へ原子的に再投入します。

---

## セットアップ（ローカル実行環境 ＆ 外部コーパス）

大容量バイナリ・モデル重み・収集した第三者コーパスは意図的に Git 管理から除外しています（`.gitignore`）。

1. **モデル重み**: `Llama-3.2-1B-Instruct-Q4_K_M.gguf`（`sha256=6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`）を `../bandog_runtime_local/` に配置してください。
2. **推論バイナリ**:
   - GPU（推奨）: 公式 `ggml-org/llama.cpp` Windows x64 Vulkan リリース **`b13077`** を `tools/llama_igpu/` へ展開してください。
   - CPU フォールバック: 公式 `llama.cpp` Windows x64 CPU リリース **`b13045`** を `../bandog_runtime_local/llama_bin/` へ展開してください。
   - これ以降のビルドは未検証です。論文中の数値はこの 2 ビルドで実測しました。
3. **退避済み回帰コーパス**: `corpus_gov_independent/`、`corpus_infra_r3/`、`corpus_synth_pq/` を格納するローカル／外部コーパス保管先（例: `<EXTERNAL_CORPUS_ARCHIVE>`、Git 管理外）を環境変数 `YR_CORPUS_ROOT`（または `--corpus-root <dir>`）で指定してください。

---

## クイックスタート（ローカルパイロット ＆ CLI）

```powershell
# ブラインド状態と検出バックエンドを確認（4箱ディレクトリを初期化）
.\scripts\check_pilot_status.ps1

# フォアグラウンドでの手動パイロット起動（Ctrl+C で安全停止）
.\scripts\start_pilot_daemon.ps1

# CLI 直接起動
$env:PYTHONPATH = ".\src"
python -B -m yr_quarantine.daemon --root "$env:USERPROFILE\BanDog_Pilot" --mode once
python -B -m yr_quarantine.daemon --root "$env:USERPROFILE\BanDog_Pilot" --mode watch --idle-sec 180 --max-cpu 35 --quiet-hours 20:00-07:00
python -B -m yr_quarantine.daemon --root "$env:USERPROFILE\BanDog_Pilot" --status   # 厳格に読み取り専用（デーモン稼働中も安全）
```

注記: `--stability-wait-sec`（既定 1.0、0 で無効）は書き込み途中のファイルの取り込みを遅延します。同一ルートで実行できる `once`/`watch` インスタンスは 1 つだけです（二重起動は終了コード 4 で終了）。`--enable-stage2` 指定時に固定ローカル実行環境が利用できない場合、黙って Stage 1 のみで続行せず終了コード 3 で起動を拒否します。パイロット用ルートディレクトリは Git チェックアウトの外に配置してください。

任意のユーザーレベル Windows タスクスケジューラ登録（手動実行専用・自動インストールは行いません）:

```powershell
.\scripts\install_user_background_task.ps1 -Action Install -RootDir "$env:LOCALAPPDATA\YamRail\QuarantineBoxes" -QuietHours "20:00-07:00"
.\scripts\install_user_background_task.ps1 -Action Status
.\scripts\install_user_background_task.ps1 -Action Uninstall
```

---

## テスト実行 ＆ 回帰リプレイ

```powershell
$env:PYTHONPATH = ".\src"
python -B -m unittest tests.test_gates_v03 tests.test_gates_v031 tests.test_bandog_guardrails tests.test_bandog_slm_smoke tests.test_daemon_and_e2e tests.test_pdf_hardening_adversarial tests.test_idle_daemon_and_preemption tests.test_daemon_cli_and_igpu_discovery tests.test_sonnet_audit_fixes tests.test_sieve_interactions_and_edges tests.test_sonnet_pre_public_fixes tests.test_sieve_round2_independent -v

# 外部コーパス保管先に対する全 146 標本回帰リプレイ
$env:YR_CORPUS_ROOT = "<path-to-BanDog_Corpus_Archive>"
python -B scripts\run_full_146_replay.py --skip-p1-audit
```

### Rust 決定論コア (`rust/bandog-core/`)

ゼロ外部依存 Rust クレート（`std` のみ、`edition = "2021"`、`AGPL-3.0-only`）として、16 バイト L3 常駐ビットマスクゲート（`gate.rs`）・2-bit パック 4 状態配列（`state4.rs`）・読み取り専用 GGUF ヘッダコンパイラ（`tokenizer_profile.rs`）・64-bit ワードスキップ 128k Logit マスクカーネル（`logit_mask.rs`）を同梱しています:

```powershell
# オフラインでのリリース単体・不変条件テスト（外部クレート不使用）
cargo test --manifest-path rust/bandog-core/Cargo.toml --release --offline

# ネイティブ CLI バイナリのビルド
cargo build --manifest-path rust/bandog-core/Cargo.toml --release --offline

# 100k 件決定論ゲート計測（sorted / shuffled）および 128k プロファイル検証・マスク計測
cargo run --manifest-path rust/bandog-core/Cargo.toml --release --offline -- bench-gate --records 100000 --rounds 51 --order both
cargo run --manifest-path rust/bandog-core/Cargo.toml --release --offline -- verify-profile --profile-dir <profile-dir>
cargo run --manifest-path rust/bandog-core/Cargo.toml --release --offline -- bench-mask --profile-dir <profile-dir> --node executor --steps 100
```

---

## 既知の適用範囲限界 ＆ 運用セキュリティ要件（v0.3.4）

- **Stage 1 既定 vs Stage 2 任意有効化**: 既定では `python -B -m yr_quarantine.daemon` は Stage 1 決定論フェイルクローズモード（`Exit 11 -> 90_escalated/`）で動作します。アイドル連動の BanDog Stage 2 推論を有効にする場合は `--enable-stage2`（または `install_user_background_task.ps1` の `-EnableStage2`）を指定してください。
- **`receipts/` の ACL 要件**: 上書き受領証（`yr.blind_quarantine.override.v1`）は不変の SHA-256 連鎖を用います（暗号学的 HMAC / PKI 署名は v0.4 予定）。`receipts/` は運用者専用のファイルシステム ACL 下に配置してください。
- **既知の受容済み Stage 1 ギャップ（v0.4 ロードマップ）**: バイナリ `.xls` 内のレガシー BIFF8 Excel 4.0 XLM マクロシートはレコード単位の完全解析を行わず、生の `BoundSheet8` 走査により疑義のあるマクロシートを Exit 11 へ昇格させます（OOXML の `xl/macrosheets/` は検出します）。また OLE `embeddings/*` パッケージ内の非 MZ スクリプトペイロードも未対応ギャップです（埋込 MZ/ELF/LNK 実行ファイル、OLE VBA、マクロ付き OOXML は検出します）。
- **既知課題（非公開トラッカー上の未解決 7 件。ライセンス選定の Issue #7 は `AGPL-3.0-only` として確定・閉鎖済み。Stage 1 の決定論エラー／上限経路および既知課題の封じ込め経路はすべてフェイルクローズである一方、任意機能 Stage 2 の VBA stomping／部分可読サブセットおよび OLE `embeddings/*` の非 MZ ギャップは下記および論文 S05 に範囲限定）**: #1 BIFF8 XLM パーサ、#2 無署名受領証／鍵管理、#3 Stage 2 VBA 抽出は経験則の OVBA 走査（抽出不能は Exit 11 のまま）、#4 Stage 2 待ち行列の経年管理、#5 OS ファイル共有境界（スナップショット＋解放前再ハッシュ）、#6 再現性ドキュメント整備、#8 スキーマ ID 表記統一。
- **Stage 2 はマクロ安全性の保証ではない**: Stage 2 が判定対象とするのは Stage 1 の理由が OOXML VBA プロジェクト単独であるファイルのみであり、VBA *ソースコード*のみを読み取るため（無害なソースと悪意あるコンパイル済み p-code が混在する VBA stomping は検出不可）、かつ解放直前の SHA-256 が不変の場合のみ解放します。可読な VBA モジュールと不可読または部分復号モジュールが混在する場合、可読サブセットのみで判定され得ます。Stage 2 経由の `20_clean/` 出力はこの前提で扱ってください（既知課題 #3）。
- **プラットフォーム**: Stage 2 スケジューリングには Windows（`GetLastInputInfo`、`GetSystemTimes`）が必要です。CPU 負荷またはアイドル時間が取得不能な場合は実行せず延期します。
- **受領証とローカル状態**: `receipts/` には処理済み文書の SHA-256 ハッシュが記録されます。パイロット用ルートディレクトリを Git チェックアウト内に置かないでください（安全策として `.gitignore` で一般的な状態ファイルを除外しています）。

---

## ライセンス ＆ クリーンルームガイド

- **リファレンス実装のライセンス**: **GNU Affero General Public License v3.0 only（SPDX: `AGPL-3.0-only`）** — [`LICENSE`](LICENSE) を参照してください。本コードベースの改変およびネットワークサービスとしての提供はすべて `AGPL-3.0-only` に従います。
- **クリーンルーム再実装**: 設計仕様書（`specs/`）およびプレプリント論文（日本語正本 [`paper/BANDOG_JA_R001.md`](paper/BANDOG_JA_R001.md)、英語副本 [`paper/BANDOG_EN_R001.md`](paper/BANDOG_EN_R001.md)）では、決定論ゲートアルゴリズム・校正済み閾値・Stage 1 / Stage 2 M3 パターン表・凍結 v4d アンカー・`llama.cpp` 実行フラグ・`verdict_schema.json`・付録 B 合成ベンチマークレシピを公開しています。付録 B のバイト単位自動生成ツールのパッケージ化は既知課題 #6 で追跡しています。
- **サードパーティ要素（本リポジトリでは非配布）**: `llama.cpp`（MIT）および Llama 3.2 1B Instruct 重み（Meta Llama 3.2 Community License およびその利用規約）は、利用者自身が公式配布元から取得し、それぞれのライセンス条件に従う必要があります。評価に使用した官公庁・企業 PDF は第三者文書であり再配布しません。記載された製品名・組織名は各所有者に帰属します。
- **ソース提供範囲**: AGPL-3.0 第 13 条は、*改変した*バージョンとネットワーク経由で対話する利用者に対する対応ソースの提供を求めています。正確な条件は [`LICENSE`](LICENSE) を参照してください。

- **和英整合性チェック**: `python scripts/check_bilingual_invariants.py` は JA/EN 論文ペアおよび和英対照表（タグ・数値・ハッシュ・主張証憑対応表）を検証し、一次数値を `artifacts/*.json` と照合します。終了時は `FAIL 0` である必要があります。
