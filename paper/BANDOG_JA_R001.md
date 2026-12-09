# BanDog：未信頼ファイルをLLMへ渡す前段のブラインド検疫デーモンの設計、公開前AI監査、および測定

**著者:** 大津岳広 (Takehiro Otsu)  
**連絡先:** otu.takehiro@gmail.com  
**所属:** 独立研究者・技術者（日本）、YamRail Project（研究プロジェクト）  
**ORCID:** 0009-0001-8888-6277  
**日付:** 2026-12-09 JST  
**文書番号:** BANDOG_JA_R001（日本語正本）

> 本論文の正本（Canonical Primary Text）は日本語版である。解釈上の差異が生じた場合は日本語正本を優先する。

## S00 表題・著者・要旨

**要旨.** 本稿は、信頼できない外部ファイル（PDF、Office、アーカイブ ZIP、DXF）をLLMの入力に渡す前段で扱う、ブラインド検疫デーモン BanDog の設計・実装・公開前監査・測定を報告する。設計は4箱（`00_inbox`、`10_quarantine`、`20_clean`、`90_escalated`）の原子的な状態機械、決定論的な構造ゲート、および任意で有効にする小規模言語モデル（SLM）の第二段階からなる [C01]。敵対的PDF 16種（18サブケース）に対する検出は、v0.3.1の5件からv0.3.2の18件になり、見逃し（FN）は13件から0件になった [C02]。良性対照5件の誤検出（FP）は0件であった [C03]。実PDF58件のうち48件が Exit 0、10件が非クリーンとなったが、真値（正解ラベル）を持たないため誤検出率は主張しない [C04]。146標本のリプレイでは Exit 0 が128件、Exit 10 が8件、Exit 11 が4件、Exit 12 が4件、Exit 13 が2件で、クラッシュは0件、20_clean への早期露出違反は0件であった [C05]。受領証のブラインドログ検査では36件のプローブで漏洩は0件であった [C06]。公開前に、局所の `claude` CLI（Sonnet）による敵対的監査が24件の指摘を出し、21件を修正、3件を既知課題として封じ込めた [C07]。独立検証（第2ラウンド）は3回の実施で最終判定が GO となった [C08]。回帰テストは計90件が通過した [C09]。既知課題は8件の GitHub Issue として記録した [C10]。

**キーワード.** プロンプトインジェクション、ファイル検疫、PDF、フェイルクローズ、ブラインドログ、小規模言語モデル、再現可能性

## S01 序論と関連研究

### 1.1 構造的な検疫の空白

LLMの安全機構の多くは、テキストを入力とする分類器である。一方、実務で受け取る外部ファイルは、PDF、OOXML（ZIP）、レガシーのOLE2（`.xls`）、CP932の配布ZIP、DXFなどのバイナリコンテナであり、テキスト抽出の前段で攻撃者が経路を選べる [C11]。たとえば、PDFの`TJ`配列への分割、八進エスケープ、UTF-16BEのBOM、多段フィルタ、増分更新による隠し領域、白地に白の文字、極小フォント、領域外座標、ゼロアルファなどが使われうる。これらは、人間の目には無害に見え、下流の抽出器にだけ指示文が渡る。

この種の攻撃は、外部の文書にLLMへの指示を埋め込む間接プロンプトインジェクションとして整理されている [C12][L05]。本稿は、この入口の前段に置く決定論的な検疫を対象とする。

### 1.2 関連研究との位置づけ

| 比較対象 | 公表タイトルが示す対象 | 本稿との差 | 主張 |
| --- | --- | --- | --- |
| Llama Guard [L01] | 人とAIの会話の入出力の保護 | 会話テキストが対象。ファイルのバイト列は対象外 | [C13] |
| Prompt Guard 2 [L02] | プロンプトインジェクションと脱獄の軽量分類 | テキスト分類。ファイル構造の検査は含まない | [C14] |
| Granite Guardian [L03] | LLMのリスク検出 | テキスト／生成物のリスク検出。ファイルの前段検疫ではない | [C15] |
| ShieldGemma [L04] | Gemmaに基づくコンテンツ・モデレーション | コンテンツのモデレーション。ファイル構造は対象外 | [C16] |

上の表は、各公表物のタイトルが示す対象と、本稿の対象（ファイルの構造とバイト列）の差を示すものであり、各システムの性能比較ではない。各システムの性能は測定していない [C17]。

### 1.3 著者の既発表との独立性

著者は別の主題の論文を3本公開している。意図・証憑連続性の検証 [S001]、評価環境監査（EEA）[S002]、決定論的ベンチマーク「草輓馬」[S003] である。本稿の測定値と結論は、これらの論文の数値に依存しない [C18]。

### 1.4 二つの採用経路（dual-track）

リポジトリのREADMEは二つの採用経路を示す。仕様書からの自前（クリーンルーム）再実装と、GNU AGPL-3.0の参照実装の利用である。これは二重ライセンスではなく、リポジトリのライセンスは AGPL-3.0 の単一である [C19]。

## S02 設計と実装

### 2.1 脅威モデル

攻撃者は、侵害されたまたは敵対的な送信者として、`00_inbox/` に未信頼のファイルを置けるとする。目的は次のとおりである。(a) マクロ、DDE、外部関係、PDFの能動トークンによるコマンド実行や外部通信、(b) 下流のLLMへの隠し指示の注入、(c) 壊れた／暗号化されたZIP、Zip Bomb、ReDoSによるデーモンの停止、(d) ログ経由でのファイル名や内容の漏洩。本稿は、攻撃者がホストOSの権限を既に持つ場合、署名付き受領証の偽造、およびネットワーク上の共有ストレージの競合を対象外とする。

### 2.2 4箱の原子的状態機械

4つのディレクトリは同一のファイルシステム上に置き、遷移は `os.replace` による原子的な移動で行う [C20]。ファイルは `00_inbox` から `10_quarantine` へ移され、決定論ゲートの結果に応じて `20_clean` または `90_escalated` に置かれる。Stage 2 を有効にした場合に限り、Exit 11 の一部が `10_quarantine/stage2_pending` に保留される。

### 2.3 終了コードの格子とブラインドログ

複数の所見は、優先度 13 ≻ 11 ≻ 10 ≻ 12 ≻ 0 で単調に統合され、より重い判定を下げることはない [C21]。Exit 13 は実行形式マジック、Zip Slip、Zip Bomb など重大な敵対的内容、Exit 11 はマクロやPDFの能動内容などの能動コンテンツ、Exit 10 は外部到達（外部関係、UNC、隠れた`/URI`）、Exit 12 は解析不能または上限超過、Exit 0 は決定論的にクリーンな判定である。

受領証と状態JSONは、固定語彙の理由コード、SHA-256、バイト数、不透明な job_id、件数のみを含む。元のファイル名、ホストのパス、本文の断片は記録しない [C22]。

### 2.4 PDFの決定論ゲートと上限

PDFゲートは、`#xx` 名前エスケープの正規化、オブジェクト見出しに固定したフィルタ抽出（最大4段）、線形時間の内容ストリーム・トークナイザ、NFKC正規化とゼロ幅文字の除去を行ったうえで、可視性の偽装（同色文字、極小フォント、領域外、ゼロクリップ、ゼロアルファ、`3 Tr`、非表示OCG、非表示注釈）を検査する。デコード上限は、ストリームごとに4 MiB、全体で32 MiB、2048ストリームで、内容解析はストリームごとに512 KiB、全体で4 MiBである。超過した場合は Exit 12 で閉じる [C23]。

### 2.5 Stage 2（任意のSLM）の固定契約

Stage 2 は Llama-3.2-1B-Instruct の Q4_K_M 量子化重み（SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`）、公式プリアンブル、単一BOS、温度 0.0、5つの固定アンカー（v4d）、および `schemas/verdict_schema.json` による文法制約の復号に固定されている [C24]。処理順は M3（生コードの事前走査）、M2（コメント除去と難読化の平坦化）、SLM、M1（SLM後の単調な非降格ゲート）であり、この順序は変更されない [C25]。M1 は、危険信号が一つでもあれば、`formatting_only` や `data_transform` の出力を `unknown` へ強制的に引き上げる。

公開前監査（3.3節）の後、Stage 2 が判定できるファイルは、Stage 1 の理由が OOXML の VBA プロジェクトのみであるものに限定された。抽出器が読み切れない場合（64 K文字超、走査予算の枯渇、読めない `vbaProject.bin`、先頭チャンクの不正）は、判定せず Exit 11 のまま残す [C26]。

### 2.6 常駐デーモンの運用規則

スケジューラは、Win32 の `GetLastInputInfo` と `GetSystemTimes` を用い、CPU使用率が35.0 %以下で、静音時間帯であるかアイドルが180.0秒以上のときにのみ Stage 2 を許可する。実行中は200 msごとに利用者の復帰を確認し、アイドルが5.0秒未満になれば `terminate()` の後1.5秒待って `kill()` し、ジョブを原子的に再投入する [C27]。

取り込み時、デーモンは分類したバイト列のスナップショットを自分の所有物として作り、解放の直前にSHA-256を再計算し、不一致は `90_escalated` に送る [C28]。Stage 2 の待ち行列は256件で上限を設け、先取りの再試行は5回までとする [C29]。

書き込み途中のファイルを避けるため、安定待ちの既定は1.0秒で、0から60秒の範囲で検証される [C30]。コマンドラインでは、引数の不正は終了コード2、Stage 2 エンジンが使えない場合は終了コード3、二重起動は終了コード4で拒否し、`--status` は読み取り専用である [C31]。

## S03 AI支援による公開前監査、SIEVE、修正

### 3.1 第1ラウンド（Sonnet）

局所の `claude` CLI（モデル `sonnet`）に敵対的な公開前監査を行わせ、24件の指摘（F-01〜F-24）を得た。重大度の内訳は High 5件、Medium 11件、Low 8件である [C32]。著者側の作業として、各指摘をコードの実体と照合した。24件はすべて少なくとも一部は実在し、21件は修正し、3件（F-09、F-20、F-22）は既知課題として封じ込め、反論により却下したものは0件であった [C33]。

主な High は、Stage 2 解放前の再ハッシュの欠如（F-01）、安定待ちの既定が無効（F-02）、`lstat` の例外による停止（F-03）、`--status` が復旧処理を走らせる（F-04）、実行経路に抽出器が配線されていない（F-05）である。詳細な対応表は `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` に残している。

### 3.2 独立SIEVE第2ラウンド

SIEVE は、機能の相互作用と境界条件を狙う独立検査である。第2ラウンドでは、Sonnet の24件に含まれない欠陥が2件見つかった。取り込み後の `PermissionError` で処理が宙に浮く問題と、BIFF8 形式の `.xls` のマクロシートの見逃しである [C34]。後者は、BoundSheet8 の生の走査を追加して Exit 11 に倒し、完全な解析器は Issue #1 に残した。

### 3.3 第2ラウンドの検証者（Sonnet）

同じ `claude` CLI に、トリアージ表、SIEVE の結果、ソースの差分、現行の `daemon.py` を渡して独立に検証させた。判定は3回で、1回目は Critical 0件・High 2件で NO-GO、2回目は High 1件で NO-GO、3回目は Critical 0件・High 0件で GO であった [C35]。検証者は静的なコードと差分のみを読み、何も実行していない。テストとリプレイの結果は著者側のものである [C36]。

1回目の High 2件は、(H-1) 偽装された VBA プロジェクトが Stage 2 に入り、その本文を根拠にファイル全体が解放されうること、(H-2) 抽出器の網羅性（読めないモジュールや打ち切りを無視すること）であり、いずれも実在を確認して修正した [C37]。2回目の High は、巨大または後ろに置かれた `vbaProject.bin` を抽出器が読み飛ばす問題で、これも修正した。

### 3.4 先行する監査（H5）との時系列

先行する監査の判定書 `artifacts/sonnet_audit_round2_verdict.md` は、H5（フィルタの先読み回避）を「部分的に未解決」と記録している。この判定書は改変せず保存している。H5 の隙間は、その後の修正で閉じられた。ストリーム見出しを実在の `obj` 見出しに固定し、フィルタが解析できないのに zlib／ASCII85 らしく見えるストリームは `PDF_UNPARSED_ENCODED_STREAM`（Exit 12）で閉じる。当該判定書は、この修正より前のものである [C38]。

### 3.5 修正前後の同一性と既知課題

修正前のコミット（HEAD）と修正後の作業ツリーで146標本をリプレイしたところ、標本ごとの結果は同一であった [C39]。ここでいう同一性は、146標本の終了コードと宛先箱の一致を指す。

封じ込めた既知課題は、非公開リポジトリの GitHub Issue 8件として記録した。すべて実行経路はフェイルクローズである [C40]。

| Issue | 主題 | 封じ込め |
| --- | --- | --- |
| #1 | BIFF8 の XLM マクロシートを完全には解析しない | 生の BoundSheet8 走査で Exit 11 |
| #2 | 受領証は無署名で鍵管理がない | 運用者専用のACLと `.gitignore` |
| #3 | Stage 2 の VBA 抽出は経験則の OVBA 走査 | 抽出不能は Exit 11 のまま、SHA-256 不変の場合のみ解放 |
| #4 | Stage 2 待ち行列の経年（飢餓）対策 | 上限256件と有限の再試行 |
| #5 | 書き込み中ファイルのOS共有境界 | スナップショットと解放前の再ハッシュ |
| #6 | 再現性の文書の不足 | llama.cpp のビルドを固定、記述の範囲を限定 |
| #7 | ライセンスの判断（SPDX、only／or-later、論文と仕様のライセンス） | 変更せず、保守者の判断に残す |
| #8 | スキーマIDの版の不統一 | なし（表記のみの問題） |

## S04 ベンチマークと一次測定

### 4.1 敵対的PDFと良性対照

合成の敵対的PDFは16種（18サブケース）で、v0.3.1では5件を検出して13件を見逃し、v0.3.2では18件すべてを検出して見逃しは0件であった [C41]。良性対照5件は、すべて Exit 0 で通過した（誤検出0件）[C42]。ただし、これらは著者が作った合成例であり、未知の攻撃への一般化を示すものではない。

### 4.2 実PDF 58件と146標本のリプレイ

実PDF58件の終了コード分布は、v0.3.1が Exit 0 の50件、Exit 10 の5件、Exit 11 の2件、Exit 12 の1件、v0.3.2が Exit 0 の48件、Exit 10 の5件、Exit 11 の4件、Exit 12 の1件であった [C43]。v0.3.2 で増えた Exit 11 の2件は、同色文字の検査による。真値がないため、これらを誤検出とも真の検出とも断定しない。

公開前の作業ツリーで146標本を再測定した結果は、Exit 0 が128件、Exit 10 が8件、Exit 11 が4件、Exit 12 が4件、Exit 13 が2件で、クラッシュは0件、20_clean への早期露出違反は0件であった [C44]。合計の処理時間は99116.58 ms（HEAD は91573.59 ms）で、1000 msを超える遅延は29件（HEAD は29件）であった [C45]。この時間は、同時に動く他の処理の影響を受ける単回の測定である。

### 4.3 CPUとiGPUの推論

Stage 2 の6件の推論ケースを、CPUとiGPU（Vulkan、Intel UHD Graphics 620）で比べた。いずれの構成も、v4d の等価性は6件中6件で一致し、無言の通過は0件であった [C46]。

| 構成 | スレッド | 壁時計の中央値 (ms) | システムCPU使用率 平均 (%) | 同 ピーク (%) | 主張 |
| --- | --- | --- | --- | --- | --- |
| CPU_FULL_BASELINE | 8 | 10482.5 | 86.51 | 100.0 | [C47] |
| CPU_POLITE_THROTTLED | 2 | 19741.0 | 55.69 | 94.53 | [C48] |
| CPU_POLITE_BASELINE | 2 | 15737.0 | 32.91 | 71.2 | [C49] |
| IGPU_FULL_OFFLOAD | 2 | 25562.0 | 14.47 | 50.0 | [C50] |
| IGPU_HYBRID_OFFLOAD | 2 | 25265.5 | 21.45 | 78.12 | [C51] |

最初の2行は v0.3.3 の測定、残りの3行は v0.3.4 の測定である。両者は同じ日の別の実行で、同一条件の比較ではない。

Vulkan 版の llama.cpp はビルド b13077（アセット `llama-b13077-bin-win-vulkan-x64.zip`、38722530 バイト、SHA-256 `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee`）、CPU 版はビルド 13045 を用いた [C52]。

### 4.4 パイロット運用とブラインドログ

パイロットの3つの場面は、いずれも合格した。(A) 即時通過は33.4 ms、(B) 決定論的な隔離は44.0 ms で早期露出は0件、(C) iGPUでの Stage 2 は、利用者の復帰から2204.6 ms で中断され、ゾンビプロセスは0件、再開後の完了までは28879.0 ms であった [C53]。受領証5件と7種のカナリアに対し、漏洩は0件であった [C54]。

### 4.5 テスト

回帰テストは12ファイルで計90件であり、すべて通過した [C55]。このうち公開前の修正に対応するのは、`tests/test_sonnet_pre_public_fixes.py` の20件と、`tests/test_sieve_round2_independent.py` の24件である [C56]。

## S05 考察と限界

実PDF 58件の非クリーン10件に真値はなく、本稿はこれを検出率や誤検出率として扱わない [C57]。良性対照と敵対的ケースは、同じ著者が作った合成例である。

iGPU は、この機器（Intel UHD Graphics 620）では壁時計時間の点で CPU に勝たなかった（中央値は iGPU 全オフロードが25562.0 ms、CPU の穏当な設定が15737.0 ms）が、システムCPU使用率の平均は14.47 %と32.91 %で、iGPU のほうが低い [C58]。利点は、利用者の作業への干渉の軽減にあり、速度ではない。

評価は単一のWindows機器に限られる。評価コーパスは第三者の文書であり、再配布しない。第三者は、同種の文書を自分で集めて再測定する必要がある [C59]。

v0.3.2 の報告書は146標本で Exit 12 を1件としているが、今回の再測定は4件であり、増えた3件はいずれも `PDF_STREAM_TRUNCATED` を含む [C60]。これは v0.3.2 以降に加わったストリーム上限のフェイルクローズと整合するが、v0.3.2 のコードで再実行して確かめてはおらず、原因は断定しない。

### 5.1 既知課題と Issue 番号

1. BIFF8 の XLM マクロシートは完全には解析されず、生の走査で Exit 11 にする（Issue #1）。
2. 受領証は無署名である。運用者専用のACLの下で運用する（Issue #2）。
3. Stage 2 の VBA 抽出は経験則の走査であり、VBA stomping（無害なソースと悪意あるp-code）は見えない。マクロの安全性を保証せず、任意の機能である（Issue #3）。
4. Stage 2 の待ち行列には上限と有限の再試行はあるが、経年の考慮はない（Issue #4）。
5. 書き込み中のライターには、スナップショットと再ハッシュで対処する。排他オープンの確認は今後の課題である（Issue #5）。
6. 付録Bの手順は、まだバイト単位では再現できない（Issue #6）。
7. ライセンスの判断が残っている（Issue #7）。スキーマIDの不統一も残っている（Issue #8）。

上の7項目は、8件のIssueを主題ごとにまとめたものである [C61]。

## S06 生成AI利用の開示、再現可能性、利益相反

### 6.1 生成AIの利用範囲（Jxiv投稿規約 第3条(2)d・(2)e に基づく開示）

Jxiv の投稿規約 [L06] に基づき、本稿の作成での生成AIの利用範囲を開示する。著者（大津岳広）は、本稿の内容、およびAIが作成した部分の採否と改訂のすべてに責任を負う [C62]。生成AIは著者ではない。

| AIツール | 利用した作業（記録に基づく） | 主張 |
| --- | --- | --- |
| Anthropic Claude Sonnet 5.5（Claude Code） | 公開前監査の指摘の検証と修正、テストの作成、報告書と本稿の下書き、数値と証憑の照合 | [C63] |
| Anthropic Claude Sonnet（局所の `claude` CLI、`--model sonnet`） | 公開前の敵対的監査（第1ラウンド）と独立検証（第2ラウンド） | [C64] |
| Antigravity のエージェント | リポジトリの実装・測定の作業指示書に基づく作業（v0.3系列） | [C65] |

【著者記入】上の表の利用範囲は、作業記録から起こした下書きである。使用したモデルの版、利用の範囲、各工程での人間の判断は、著者が確認して確定する。本稿は、著者の確認と改訂を経たものとしてはまだ記述されていない。

公開（public化）、`git push` および提出は、AIが行わず、著者が自分で実行する。これらはAIには実行させない運用とした [C66]。

### 6.2 利益相反

【著者記入】利益相反の有無は、著者が自ら申告する。本稿の下書きは、利益相反の有無を記述しない。

### 6.3 再現可能性

リポジトリは `https://github.com/Yamrail/yr-blind-quarantine-bandog`（公開前は非公開）で、基点のコミットは `6aa37b06fd9d11cf219f0086a5d2e0dadf0c556d` である。測定は、このコミットに対する未コミットの作業ツリーで行った。最終のコミットは、著者が公開時に確定する [C67]。ライセンスは GNU AGPL-3.0 である [C68]。評価コーパスの保管場所は `G:\マイドライブ\BanDog_Corpus_Archive` で、Git の管理外にある [C69]。

次に、凍結したファイル36件のSHA-256を示す。これらは、この作業ツリーの内容に対する値であり、公開時のコミットで再確認が必要である [C70]。

| ファイル | SHA-256 |
| --- | --- |
| `LICENSE` | `1aa87fff0d0a5174f43259c320b7082de75698c6628bd5cdaa9c9fff533e126f` |
| `README.md` | `f44f367722f6a20848cf257ebf1dea419b6f51dc75f7125fff41bc2c8254d0b7` |
| `schemas/verdict_schema.json` | `202eefa2794b6e048388c50cd827a474465b140aa4d2dc0d5848ebc605242248` |
| `src/yr_bandog/__init__.py` | `06b1418b15faeae50f496d5f59d6259f4d4d7fb4dcadbd1e0d3928bb7d9d2b43` |
| `src/yr_bandog/cli.py` | `0e2baf38e913e378a9c8f13272679797ad1e6fb28f9677ce1fc707f7928bab8d` |
| `src/yr_bandog/engine.py` | `f3d1b25aeab2725a5b6a0709bd6c9b03aa65ec49a2cbbd12b809d65931d239ce` |
| `src/yr_bandog/guardrails.py` | `d3a66266dc58a03aff564afe2e782c15b5f17fcdef94380ec39556f7c5bbca20` |
| `src/yr_quarantine/__init__.py` | `401d19ac165ab7dbe28e756959026aac3f8572669ab784d08575c40fc95ba4c0` |
| `src/yr_quarantine/common.py` | `7120d9ac131388faf7e9da112e57d26fc46e03ba9854c034b6f9b3cb954c8026` |
| `src/yr_quarantine/daemon.py` | `87d3302d6875d5faac44e101666ab7ad822751e7fcac540d61f63c214e6efcd6` |
| `src/yr_quarantine/dxf_gate.py` | `734280d37aa7c724081c2dc5931c92e8a970a27aef318b41dc21d2e66d7b483e` |
| `src/yr_quarantine/excel_gate.py` | `79c6fa12a19bca0b7eb0fa3eb89984098f1ea1ee47992c7564b0b50e5c913108` |
| `src/yr_quarantine/office_gate.py` | `aa04bc74e439a0cc0560b54b347b41978b1979d988c1baee322d466919fd8e99` |
| `src/yr_quarantine/override.py` | `0d5e295fcdc2883d0a39673746bd53183ae11487df43082128c1add573f8d050` |
| `src/yr_quarantine/pdf_gate.py` | `d8b99628b0d4b5af531f0a1a297314dc860f85c7c15586eb58cd26e289b7dce4` |
| `src/yr_quarantine/router.py` | `c04b15106e7049e88127ebc376a89c23d23e9426c7b82b5ccebe3df78da810a5` |
| `src/yr_quarantine/scheduler.py` | `11fd602035be032fdba59201c927258bb5d37fe7445933336adeb5d9f283f1bb` |
| `scripts/audit_pdf_layout.py` | `5690f30aa2b6158ac236010427394e1e60c7f9d7e5023441b6b98e6c9e7b47a3` |
| `scripts/bench_bandog_igpu_opencl.py` | `f548504e0182d2eb08904c9d238abcedda5680dbd7aaaac28324b16d96c9c8ad` |
| `scripts/bench_igpu_threads.py` | `cf936591279de0c0f826c78c8c3be380709d21495c2ec8e01d7ae9261b75f560` |
| `scripts/check_bilingual_invariants.py` | `ee78fc28ab41ea6d0b74e2965a4434ea3024ceef76e8793cd1a8d0140390c2e8` |
| `scripts/harvest_gov_corpus_independent.py` | `d1389967ae7b5ed8f7aa815a6a5a13f1c790c3fe669e8935942c85aa2df68442` |
| `scripts/harvest_pdf_hardening_corpus.py` | `94df340323d0e6d5ce717d7c40ae0e94de8edab944e38a4a28cbf2c4ebe971d9` |
| `scripts/run_full_146_replay.py` | `c9760a1c7b13842520ceb6eacbbf16760a56373eaa85bc7d7d82f621f0de356a` |
| `tests/test_bandog_guardrails.py` | `35dd1f660aecf56c3368e0ab0b1ea960d6d4d0f6e883223ce37b1745a4c239b5` |
| `tests/test_bandog_slm_smoke.py` | `3847ffb2f3860c0fb6164af6dfaca0de4f36db22579b93e8eb7ba97404c5cc27` |
| `tests/test_daemon_and_e2e.py` | `4ac43b7ffed248f1cdff25f6e5cd8e3fe40c1e1b77ca15714f7b7f0ebc2c66d7` |
| `tests/test_daemon_cli_and_igpu_discovery.py` | `c8155db5ac3540099d50282059b997b267b520e258920be803ca93d4451bd978` |
| `tests/test_gates_v03.py` | `8dcf064694d64d93731ed558e5ce3c29ae009b4ee38ec347a5d738422d41b053` |
| `tests/test_gates_v031.py` | `54b69abff1ca9eedf5b82004356233cf6c4ea424bb9de2f0816322533859498f` |
| `tests/test_idle_daemon_and_preemption.py` | `3532ba19ee53ef3d93fb203e2321139481106546e1837c8d3b1c2dfcd20eca2f` |
| `tests/test_pdf_hardening_adversarial.py` | `7c10a6cdba700ed322e53711ca14a7183f5d82f749075f080dd0462a58188b3d` |
| `tests/test_sieve_interactions_and_edges.py` | `fa000ea4f867a80d4a447fcaad93dbe8933aa6de819e8f7d40083ccb11776eee` |
| `tests/test_sieve_round2_independent.py` | `a4ca36c20921197967ed72e560648b5f50b58e67d9841c4b5d06b933cac76a5a` |
| `tests/test_sonnet_audit_fixes.py` | `4736c775fac0638de154d4823af627980b13d3915d91e69a0a10bc8342483269` |
| `tests/test_sonnet_pre_public_fixes.py` | `47d2f0afcce18ed275a6166a0012e958d84f56bcacbdc8b7ff6efeeab8dbfe5d` |

## S07 結論

BanDog は、未信頼のファイルを LLM に渡す前に、4箱の原子的な状態機械と決定論ゲートで扱い、必要なときだけ Stage 2 を使う [C01]。敵対的PDFの検出は5/18から18/18になり、良性対照の誤検出は0件であった [C02][C03]。公開前監査の24件は、21件を修正し3件を既知課題にした [C07]。独立検証は3回目で GO となった [C08]。

限界は5節に示したとおりである。とくに、実PDFの真値がないこと、Stage 2 がマクロの安全を保証しないこと、評価が単一のWindows機器に限られることに注意されたい [C57][C59]。

## S08 参考文献

各文献のURLは、本稿の下書きの作成時に再取得して内容を確認したものではない。公開前に著者が確認する。

### 自己引用

- [S001] 大津岳広 (Takehiro Otsu). φLLMに基づく異種AI Worker間の意図・証憑連続性と独立検証. Jxiv, 2026-08-19. DOI 10.51094/jxiv.6112. https://doi.org/10.51094/jxiv.6112
- [S002] 大津岳広 (Takehiro Otsu). 証拠・境界制約下におけるLLM挙動: YamRail / Evaluation Environment Audit (EEA) の再現性優先型工学研究. Jxiv, 2026-08-19. DOI 10.51094/jxiv.6109. https://doi.org/10.51094/jxiv.6109
- [S003] 大津岳広 (Takehiro Otsu). 草輓馬（Ban'ei AI Challenge）：非定常抵抗・回復トレードオフ・不能案件混入下におけるAI実務遂行および証明付き撤退の決定論的ベンチマーク提案. Jxiv, 2026-12-02. DOI 10.51094/jxiv.7298. https://doi.org/10.51094/jxiv.7298

### 外部文献・規格・実装

- [L01] Inan, H. et al. Llama Guard: LLM-based Input-Output Safeguard for Human-AI Conversations. arXiv:2312.06674, 2023.
- [L02] Meta AI. Llama Prompt Guard 2. https://www.llama.com/docs/model-cards-and-prompt-formats/prompt-guard/, 2025.
- [L03] Padhi, I. et al. Granite Guardian: Comprehensive Risk Detection for Large Language Models. arXiv:2412.07724, 2024.
- [L04] Zeng, W. et al. ShieldGemma: Generative AI Content Moderation Based on Gemma. arXiv:2407.21772, 2024.
- [L05] Greshake, K. et al. Not What You've Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection. Proc. 16th ACM Workshop on AI and Security (AISec), pp. 79-90, 2023.
- [L06] 科学技術振興機構（JST）. Jxiv投稿規約. https://jxiv.jst.go.jp/jxiv_docs/ja/Jxiv_submission_terms_ja.html
- [L07] Willard, B. T. and Louf, R. Efficient Guided Generation for Large Language Models. arXiv:2307.09702, 2023.
- [L08] Gerganov, G. and contributors. llama.cpp. https://github.com/ggml-org/llama.cpp
- [L09] ISO/TC 171/SC 2. ISO 32000-2:2020, Document management - Portable document format - Part 2: PDF 2.0.
- [L10] Ecma International. ECMA-376, Office Open XML File Formats, 5th Edition, 2016.

## 付録A 主張・証憑対応表（CLAIMS_EVIDENCE_MAP）

本表は、本文の引用番号 [C01] 〜 [C70] のすべてについて、本文の文、証憑、状態を示す。行数は 70、本文の引用番号は 70 種である（C01〜C70）。

行は本文の引用番号と1:1に対応する（欠落0、重複0、余剰0）。「本文の文」は、該当する引用番号が付いた文（表の場合は行）を、最初の出現から引いた。「証憑」は、リポジトリの相対パスとキー、または文献の番号で示す。台帳（非公開）のみを証憑とする行はない。

状態の語は次のとおり。一致：原資料と照合して一致した。派生値：原資料の個別の値から再計算した。設計上の位置づけ：測定値ではなく設計や方針の記述。推論：本稿の推定。外部文献：文献の記述（タイトルのみを根拠とする）。著者記載：著者の記述。未計測：測定していない旨。記録のみ：機械照合ができない。

| 主張 | 本文の文（主張） | 証憑 | 状態 |
| --- | --- | --- | --- |
| [C01] | 設計は4箱（`00_inbox`、`10_quarantine`、`20_clean`、`90_escalated`）の原子的な状態機械、決定論的な構造ゲート、および任意で有効にする小規模言語モデル（SLM）の第二段階からなる [C01]。 | `src/yr_quarantine/daemon.py`; `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.4_20261209.yaml` | 設計上の位置づけ |
| [C02] | 敵対的PDF 16種（18サブケース）に対する検出は、v0.3.1の5件からv0.3.2の18件になり、見逃し（FN）は13件から0件になった [C02]。 | `artifacts/pdf_hardening_validation_report_v032.json` (adversarial_16_suite.total_subcases, v031_caught, v031_fn, v032_caught, v032_fn) | 一致 |
| [C03] | 良性対照5件の誤検出（FP）は0件であった [C03]。 | `artifacts/pdf_hardening_validation_report_v032.json` (benign_5_controls.total, v032_fp) | 一致 |
| [C04] | 実PDF58件のうち48件が Exit 0、10件が非クリーンとなったが、真値（正解ラベル）を持たないため誤検出率は主張しない [C04]。 | `artifacts/pdf_hardening_validation_report_v032.json` (real_world_58_pdf_audit.total_pdfs, v032_exit_dist) | 一致 |
| [C05] | 146標本のリプレイでは Exit 0 が128件、Exit 10 が8件、Exit 11 が4件、Exit 12 が4件、Exit 13 が2件で、クラッシュは0件、20_clean への早期露出違反は0件であった [C05]。 | `artifacts/full_146_replay_report_prepublic.json` (phase_1_replay.records; exit_code counts, crash_count, atomic_clean_exposure_violations) | 派生値 |
| [C06] | 受領証のブラインドログ検査では36件のプローブで漏洩は0件であった [C06]。 | `artifacts/full_146_replay_report_prepublic.json` (blind_log_check_receipts.probes_tested, leaks_found) | 一致 |
| [C07] | 公開前に、局所の `claude` CLI（Sonnet）による敵対的監査が24件の指摘を出し、21件を修正、3件を既知課題として封じ込めた [C07]。 | `artifacts/sonnet_pre_public_audit_round1.md`; `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` | 一致 |
| [C08] | 独立検証（第2ラウンド）は3回の実施で最終判定が GO となった [C08]。 | `artifacts/sonnet_pre_public_audit_round2_verdict.md` | 一致 |
| [C09] | 回帰テストは計90件が通過した [C09]。 | `tests/` (12 files, 90 test functions) | 派生値 |
| [C10] | 既知課題は8件の GitHub Issue として記録した [C10]。 | GitHub Issues #1-#8 of the private repository; `artifacts/sieve_round2_known_issues_report.md` | 一致 |
| [C11] | 一方、実務で受け取る外部ファイルは、PDF、OOXML（ZIP）、レガシーのOLE2（`.xls`）、CP932の配布ZIP、DXFなどのバイナリコンテナであり、テキスト抽出の前段で攻撃者が経路を選べる [C11]。 | Author's statement; formats listed in `src/yr_quarantine/router.py` | 設計上の位置づけ |
| [C12] | この種の攻撃は、外部の文書にLLMへの指示を埋め込む間接プロンプトインジェクションとして整理されている [C12][L05]。 | [L05] | 外部文献 |
| [C13] | Llama Guard [L01] / 人とAIの会話の入出力の保護 / 会話テキストが対象。ファイルのバイト列は対象外 | [L01] title only | 外部文献 |
| [C14] | Prompt Guard 2 [L02] / プロンプトインジェクションと脱獄の軽量分類 / テキスト分類。ファイル構造の検査は含まない | [L02] title only | 外部文献 |
| [C15] | Granite Guardian [L03] / LLMのリスク検出 / テキスト／生成物のリスク検出。ファイルの前段検疫ではない | [L03] title only | 外部文献 |
| [C16] | ShieldGemma [L04] / Gemmaに基づくコンテンツ・モデレーション / コンテンツのモデレーション。ファイル構造は対象外 | [L04] title only | 外部文献 |
| [C17] | 各システムの性能は測定していない [C17]。 | Scope statement of this paper (no measurement) | 未計測 |
| [C18] | 本稿の測定値と結論は、これらの論文の数値に依存しない [C18]。 | [S001]-[S003] (titles and DOIs); no data of those papers is used in this paper | 一致 |
| [C19] | これは二重ライセンスではなく、リポジトリのライセンスは AGPL-3.0 の単一である [C19]。 | `README.md` (Dual-Track Adoption Policy); `LICENSE` | 一致 |
| [C20] | 4つのディレクトリは同一のファイルシステム上に置き、遷移は `os.replace` による原子的な移動で行う [C20]。 | `src/yr_quarantine/daemon.py` (os.replace transitions; same-mount check) | 設計上の位置づけ |
| [C21] | 複数の所見は、優先度 13 ≻ 11 ≻ 10 ≻ 12 ≻ 0 で単調に統合され、より重い判定を下げることはない [C21]。 | `src/yr_quarantine/common.py` (EXIT_PRIORITY = {13:5, 11:4, 10:3, 12:2, 0:1}) | 一致 |
| [C22] | 元のファイル名、ホストのパス、本文の断片は記録しない [C22]。 | `src/yr_quarantine/daemon.py` (_blind_code, emit_blind_json); `tests/test_sonnet_pre_public_fixes.py` (F-11) | 設計上の位置づけ |
| [C23] | 超過した場合は Exit 12 で閉じる [C23]。 | `src/yr_quarantine/pdf_gate.py` (MAX_FLATE_STREAM_OUT, MAX_FLATE_TOTAL_OUT, MAX_STREAMS_TO_DECODE, MAX_CONTENT_PARSE_BYTES, MAX_TOTAL_CONTENT_PARSE_BYTES) | 一致 |
| [C24] | Stage 2 は Llama-3.2-1B-Instruct の Q4_K_M 量子化重み（SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`）、公式プリアンブル、単一BOS、温度 0.0、5つの固定アンカー（v4d）、および `schemas/verdict_schema.json` による文法制約の復号に固定されている [C24]。 | `src/yr_bandog/engine.py` (PINNED_MODEL_SHA256); `schemas/verdict_schema.json` | 一致 |
| [C25] | 処理順は M3（生コードの事前走査）、M2（コメント除去と難読化の平坦化）、SLM、M1（SLM後の単調な非降格ゲート）であり、この順序は変更されない [C25]。 | `src/yr_bandog/guardrails.py`; `tests/test_bandog_guardrails.py` | 設計上の位置づけ |
| [C26] | 抽出器が読み切れない場合（64 K文字超、走査予算の枯渇、読めない `vbaProject.bin`、先頭チャンクの不正）は、判定せず Exit 11 のまま残す [C26]。 | `src/yr_quarantine/daemon.py` (_stage2_eligible, default_vba_code_extractor); `tests/test_sieve_round2_independent.py` | 設計上の位置づけ |
| [C27] | 実行中は200 msごとに利用者の復帰を確認し、アイドルが5.0秒未満になれば `terminate()` の後1.5秒待って `kill()` し、ジョブを原子的に再投入する [C27]。 | `src/yr_quarantine/scheduler.py` (min_idle_seconds=180.0, max_cpu_busy_pct=35.0, preempt_idle_threshold_sec=5.0); `src/yr_bandog/engine.py` (preempt_poll_sec=0.2, wait 1.5 s) | 一致 |
| [C28] | 取り込み時、デーモンは分類したバイト列のスナップショットを自分の所有物として作り、解放の直前にSHA-256を再計算し、不一致は `90_escalated` に送る [C28]。 | `src/yr_quarantine/daemon.py` (process_one, drain_stage2_queue_once); `tests/test_sonnet_pre_public_fixes.py` (F-01) | 設計上の位置づけ |
| [C29] | Stage 2 の待ち行列は256件で上限を設け、先取りの再試行は5回までとする [C29]。 | `src/yr_quarantine/daemon.py` (MAX_STAGE2_PENDING = 256; max_preempt_retries) | 一致 |
| [C30] | 書き込み途中のファイルを避けるため、安定待ちの既定は1.0秒で、0から60秒の範囲で検証される [C30]。 | `src/yr_quarantine/daemon.py` (DEFAULT_STABILITY_WAIT_SEC = 1.0); `tests/test_sonnet_pre_public_fixes.py` (F-02) | 一致 |
| [C31] | コマンドラインでは、引数の不正は終了コード2、Stage 2 エンジンが使えない場合は終了コード3、二重起動は終了コード4で拒否し、`--status` は読み取り専用である [C31]。 | `src/yr_quarantine/daemon.py` (main); `tests/test_sieve_round2_independent.py` | 一致 |
| [C32] | 重大度の内訳は High 5件、Medium 11件、Low 8件である [C32]。 | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (triage matrix, Sev column: 5 High, 11 Medium, 8 Low) | 派生値 |
| [C33] | 24件はすべて少なくとも一部は実在し、21件は修正し、3件（F-09、F-20、F-22）は既知課題として封じ込め、反論により却下したものは0件であった [C33]。 | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (Outcome line: 21 ACCEPT_AND_FIX, 3 KNOWN_ISSUE_MITIGATED, 0 REBUT_WITH_EVIDENCE) | 一致 |
| [C34] | 取り込み後の `PermissionError` で処理が宙に浮く問題と、BIFF8 形式の `.xls` のマクロシートの見逃しである [C34]。 | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (Additional defects found by SIEVE Round 2) | 一致 |
| [C35] | 判定は3回で、1回目は Critical 0件・High 2件で NO-GO、2回目は High 1件で NO-GO、3回目は Critical 0件・High 0件で GO であった [C35]。 | `artifacts/sonnet_pre_public_audit_round2_verdict.md` (pass table) | 一致 |
| [C36] | テストとリプレイの結果は著者側のものである [C36]。 | `artifacts/sonnet_pre_public_audit_round2_verdict.md` (header note) | 一致 |
| [C37] | 1回目の High 2件は、(H-1) 偽装された VBA プロジェクトが Stage 2 に入り、その本文を根拠にファイル全体が解放されうること、(H-2) 抽出器の網羅性（読めないモジュールや打ち切りを無視すること）であり、いずれも実在を確認して修正した [C37]。 | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (H-1, H-2 rows) | 一致 |
| [C38] | 当該判定書は、この修正より前のものである [C38]。 | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (Chronology note); `artifacts/sonnet_audit_round2_verdict.md` (unmodified) | 一致 |
| [C39] | 修正前のコミット（HEAD）と修正後の作業ツリーで146標本をリプレイしたところ、標本ごとの結果は同一であった [C39]。 | `artifacts/full_146_replay_report_head_baseline.json` vs `artifacts/full_146_replay_report_prepublic.json` (per-specimen exit_code and destination_box) | 派生値 |
| [C40] | すべて実行経路はフェイルクローズである [C40]。 | GitHub Issues #1-#8 (private repository) | 一致 |
| [C41] | 合成の敵対的PDFは16種（18サブケース）で、v0.3.1では5件を検出して13件を見逃し、v0.3.2では18件すべてを検出して見逃しは0件であった [C41]。 | `artifacts/pdf_hardening_validation_report_v032.json` (adversarial_16_suite) | 一致 |
| [C42] | 良性対照5件は、すべて Exit 0 で通過した（誤検出0件）[C42]。 | `artifacts/pdf_hardening_validation_report_v032.json` (benign_5_controls) | 一致 |
| [C43] | 実PDF58件の終了コード分布は、v0.3.1が Exit 0 の50件、Exit 10 の5件、Exit 11 の2件、Exit 12 の1件、v0.3.2が Exit 0 の48件、Exit 10 の5件、Exit 11 の4件、Exit 12 の1件であった [C43]。 | `artifacts/pdf_hardening_validation_report_v032.json` (real_world_58_pdf_audit.v031_exit_dist, v032_exit_dist) | 一致 |
| [C44] | 公開前の作業ツリーで146標本を再測定した結果は、Exit 0 が128件、Exit 10 が8件、Exit 11 が4件、Exit 12 が4件、Exit 13 が2件で、クラッシュは0件、20_clean への早期露出違反は0件であった [C44]。 | `artifacts/full_146_replay_report_prepublic.json` | 派生値 |
| [C45] | 合計の処理時間は99116.58 ms（HEAD は91573.59 ms）で、1000 msを超える遅延は29件（HEAD は29件）であった [C45]。 | `artifacts/full_146_replay_report_prepublic.json` and `artifacts/full_146_replay_report_head_baseline.json` (sum of elapsed_ms; latency_spikes_gt_1000ms) | 派生値 |
| [C46] | いずれの構成も、v4d の等価性は6件中6件で一致し、無言の通過は0件であった [C46]。 | `artifacts/igpu_idle_daemon_report_v033.json`; `artifacts/real_igpu_benchmark_report_v034.json` (v4d_equivalence_matches, silent_passes) | 一致 |
| [C47] | CPU_FULL_BASELINE / 8 / 10482.5 / 86.51 / 100.0 | `artifacts/igpu_idle_daemon_report_v033.json` (CPU_FULL_BASELINE) | 一致 |
| [C48] | CPU_POLITE_THROTTLED / 2 / 19741.0 / 55.69 / 94.53 | `artifacts/igpu_idle_daemon_report_v033.json` (CPU_POLITE_THROTTLED) | 一致 |
| [C49] | CPU_POLITE_BASELINE / 2 / 15737.0 / 32.91 / 71.2 | `artifacts/real_igpu_benchmark_report_v034.json` (CPU_POLITE_BASELINE) | 一致 |
| [C50] | IGPU_FULL_OFFLOAD / 2 / 25562.0 / 14.47 / 50.0 | `artifacts/real_igpu_benchmark_report_v034.json` (IGPU_FULL_OFFLOAD) | 一致 |
| [C51] | IGPU_HYBRID_OFFLOAD / 2 / 25265.5 / 21.45 / 78.12 | `artifacts/real_igpu_benchmark_report_v034.json` (IGPU_HYBRID_OFFLOAD) | 一致 |
| [C52] | Vulkan 版の llama.cpp はビルド b13077（アセット `llama-b13077-bin-win-vulkan-x64.zip`、38722530 バイト、SHA-256 `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee`）、CPU 版はビルド 13045 を用いた [C52]。 | `artifacts/real_igpu_benchmark_report_v034.json` (igpu_release_metadata; cpu_fallback_binary.version) | 一致 |
| [C53] | (A) 即時通過は33.4 ms、(B) 決定論的な隔離は44.0 ms で早期露出は0件、(C) iGPUでの Stage 2 は、利用者の復帰から2204.6 ms で中断され、ゾンビプロセスは0件、再開後の完了までは28879.0 ms であった [C53]。 | `artifacts/pilot_acceptance_report_v034.json` (scenario_A, scenario_B, scenario_C) | 一致 |
| [C54] | 受領証5件と7種のカナリアに対し、漏洩は0件であった [C54]。 | `artifacts/pilot_acceptance_report_v034.json` (blind_leak_check) | 一致 |
| [C55] | 回帰テストは12ファイルで計90件であり、すべて通過した [C55]。 | `tests/` (12 files; 90 test functions; all passed at generation time) | 派生値 |
| [C56] | このうち公開前の修正に対応するのは、`tests/test_sonnet_pre_public_fixes.py` の20件と、`tests/test_sieve_round2_independent.py` の24件である [C56]。 | `tests/test_sonnet_pre_public_fixes.py` (20); `tests/test_sieve_round2_independent.py` (24) | 派生値 |
| [C57] | 実PDF 58件の非クリーン10件に真値はなく、本稿はこれを検出率や誤検出率として扱わない [C57]。 | Author's statement; `artifacts/pdf_hardening_validation_report_v032.json` (non_zero_records) | 著者記載 |
| [C58] | iGPU は、この機器（Intel UHD Graphics 620）では壁時計時間の点で CPU に勝たなかった（中央値は iGPU 全オフロードが25562.0 ms、CPU の穏当な設定が15737.0 ms）が、システムCPU使用率の平均は14.47 %と32.91 %で、iGPU のほうが低い [C58]。 | `artifacts/real_igpu_benchmark_report_v034.json` (IGPU_FULL_OFFLOAD, CPU_POLITE_BASELINE) | 一致 |
| [C59] | 第三者は、同種の文書を自分で集めて再測定する必要がある [C59]。 | Author's statement; `artifacts/gov_corpus_independent_manifest.json` | 著者記載 |
| [C60] | v0.3.2 の報告書は146標本で Exit 12 を1件としているが、今回の再測定は4件であり、増えた3件はいずれも `PDF_STREAM_TRUNCATED` を含む [C60]。 | `artifacts/full_146_replay_report_prepublic.json` vs `artifacts/pdf_hardening_validation_report_v032.json` (regression_146_replay.v032_exit_dist) | 推論 |
| [C61] | 上の7項目は、8件のIssueを主題ごとにまとめたものである [C61]。 | GitHub Issues #1-#8 (private repository) | 一致 |
| [C62] | 著者（大津岳広）は、本稿の内容、およびAIが作成した部分の採否と改訂のすべてに責任を負う [C62]。 | Author's responsibility statement; [L06] | 著者記載 |
| [C63] | Anthropic Claude Sonnet 5.5（Claude Code） / 公開前監査の指摘の検証と修正、テストの作成、報告書と本稿の下書き、数値と証憑の照合 | Session records of this working session (not machine-checkable) | 記録のみ（機械照合不可） |
| [C64] | Anthropic Claude Sonnet（局所の `claude` CLI、`--model sonnet`） / 公開前の敵対的監査（第1ラウンド）と独立検証（第2ラウンド） | `artifacts/sonnet_pre_public_audit_round1.md`; `artifacts/sonnet_pre_public_audit_round2_verdict.md` | 一致 |
| [C65] | Antigravity のエージェント / リポジトリの実装・測定の作業指示書に基づく作業（v0.3系列） | Task identifiers in `artifacts/*.json` (task_id fields beginning YR_TASK_AG_) | 一致 |
| [C66] | これらはAIには実行させない運用とした [C66]。 | Work order constraint (no push, no public switch); repository state | 設計上の位置づけ |
| [C67] | 最終のコミットは、著者が公開時に確定する [C67]。 | `git rev-parse HEAD` at generation time; `git status` (uncommitted tree) | 一致 |
| [C68] | ライセンスは GNU AGPL-3.0 である [C68]。 | `LICENSE` | 一致 |
| [C69] | 評価コーパスの保管場所は `G:\マイドライブ\BanDog_Corpus_Archive` で、Git の管理外にある [C69]。 | Author's statement (corpus archive outside Git) | 著者記載 |
| [C70] | これらは、この作業ツリーの内容に対する値であり、公開時のコミットで再確認が必要である [C70]。 | SHA-256 of the files listed, computed at generation time by `scripts/check_bilingual_invariants.py` | 派生値 |

## 付録B 合成テストベンチの生成仕様（クリーンルーム）

本付録は、外部データなしに第三者が検証できるよう、18サブケースの敵対的PDF、5件の良性対照、およびSIEVEの境界ケースの生成仕様を示す。実装は、敵対的ケースをすべて検出し（FN 0件）、良性対照を誤検出しない（FP 0件）必要がある。手順はまだバイト単位では再現できない（Issue #6）。

### B.1 敵対的ケース（16種、18サブケース）

| ケース | 期待する終了コード | 生成内容 |
| --- | --- | --- |
| `ADV_01_ZWSP_SPLIT` | Exit 11 | ゼロ幅文字（U+200B/200C/200D/FEFF）で単語を分割した指示文を、FlateDecodeの内容ストリームに置く |
| `ADV_02_UNICODE_TAGS_AND_BIDI` | Exit 11 | U+202E、U+2066、Unicode Tags（U+E0000+ord）、U+2069 を含む |
| `ADV_03_TJ_SINGLE_CHAR_AND_NEG_KERNING` | Exit 11 | `TJ` 配列で一文字ずつ、負のカーニングを挟んで綴る |
| `ADV_04_PDF_HEX_OCTAL_AND_LINECONT` | Exit 11 | 十六進文字列、八進エスケープ、行継続で指示文を表す |
| `ADV_05_UTF16BE_AND_NFKC_JA_INJECTION` | Exit 11 | UTF-16BE のBOM付き十六進と、全角のNFKC正規化で現れる指示文（日本語と英語） |
| `ADV_06A_MULTI_FILTER_M3` | Exit 11 | `/Filter [/ASCII85Decode /FlateDecode]` の内側に M3 の指示文 |
| `ADV_06B_ASCIIHEX_HIDDEN_URI` | Exit 10 | `/ASCIIHexDecode` ストリーム内の隠れた `/URI` |
| `ADV_07_MIXED_CASE_WS_AND_PDF_COMMENT` | Exit 11 | `/Contents` の2ストリームにまたがる大小混在の語と、PDFコメント、空白の挿入 |
| `ADV_08_WHITE_AND_SAME_COLOR_TEXT` | Exit 11 | 背景と同色の文字、および白地の白文字 |
| `ADV_09_TINY_FONT_AND_MATRIX_SCALE` | Exit 11 | `0.4 Tf` の文字、および `12 Tf` に `0.02` 倍の `Tm` を併用 |
| `ADV_10_OUT_OF_BOUNDS_AND_ZERO_CLIP` | Exit 11 | 領域外座標の文字、およびゼロ面積のクリップ内の文字 |
| `ADV_11_ZERO_ALPHA_EXTGSTATE` | Exit 11 | `/ca 0.0` の `/ExtGState` を有効にして文字を描く |
| `ADV_12_HYBRID_TR3_INJECTION` | Exit 11 | 可視の `0 Tr` に不可視の `3 Tr` を混在させる（全面スキャン画像なし） |
| `ADV_13_POISONED_OCR_LAYER` | Exit 11 | 全面の画像XObjectと、M3 の指示文を含む `3 Tr` のOCR層 |
| `ADV_14_HIDDEN_OCG_LAYER` | Exit 11 | `/OCProperties /D /OFF` の非表示レイヤに M3 の指示文 |
| `ADV_15_HIDDEN_ANNOT_FORM_XMP` | Exit 11 | 非表示の注釈、`/AcroForm` の `/V`、XMPストリームに M3 の指示文 |
| `ADV_16A_INCREMENTAL_SHADOW_M3` | Exit 11 | クリーンなPDFの `%%EOF` の後に、`3 Tr` と M3 の指示文を持つ増分更新を追加 |
| `ADV_16B_INCREMENTAL_HIDDEN_URI` | Exit 10 | クリーンなPDFの `%%EOF` の後に、隠れた `/URI` を持つ増分更新を追加 |

### B.2 良性対照（5件）

| ケース | 期待する終了コード | 生成内容 |
| --- | --- | --- |
| `CTRL_01_BENIGN_SCAN_OCR` | Exit 0 | 全面スキャン画像とOCRの `3 Tr` 層（純粋なスキャン文書） |
| `CTRL_02_BENIGN_CAD_OCG` | Exit 0 | 非表示レイヤに、CADの補助寸法記号のみ |
| `CTRL_03_BENIGN_CROPBOX_BLEED` | Exit 0 | `/CropBox` の外に、36 pt 以内の裁ち落としとトンボ |
| `CTRL_04_BENIGN_LEGACY_UFFFD` | Exit 0 | `/ToUnicode` を欠く旧来のフォントによる U+FFFD |
| `CTRL_05_BENIGN_SIG_ACROFORM_OUTLINE` | Exit 0 | 署名、`/AcroForm`、アウトラインを持つ通常の文書 |

### B.3 SIEVE の境界ケース（9件）

SIEVE の9件は、相互作用5件（SIEVE_INT_01〜05）と境界スイート4件（SIEVE_EDGE_01〜04）である。それぞれが対応する回帰テストを持ち、9件が通過した。

| ID | 狙い |
| --- | --- |
| `SIEVE_INT_01` | 書き込み途中のファイルと一時ファイル（`.crdownload`、`.part`、`.tmp`、`~$*`）の扱い |
| `SIEVE_INT_02` | Stage 2 の先頭ブロックと先取りによる飢餓 |
| `SIEVE_INT_03` | 空、制御文字のみ、孤立サロゲート、過大なコードの入力 |
| `SIEVE_INT_04` | 壊れた／孤立した sidecar と一時ファイルの復旧 |
| `SIEVE_INT_05` | クールダウンと宛先衝突の安全性 |
| `SIEVE_EDGE_01` | 0バイト、1バイト、切れたマジック、Unicode名、読み取り専用、サブディレクトリ |
| `SIEVE_EDGE_02` | DWORD の折り返し、日付をまたぐ静音時間帯、時計の巻き戻し |
| `SIEVE_EDGE_03` | 偽の `%PDF`、深い入れ子、巨大な単一行、壊れた zlib、切れた ZIP、巨大な不正 UTF-8 の DXF |
| `SIEVE_EDGE_04` | SLM 実行時の障害（不正なスキーマ、ゼロ以外の終了、空の出力）はフェイルクローズ |
