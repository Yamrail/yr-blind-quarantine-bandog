# BanDog R001 和英対照表 / JA-EN Alignment Table

- **著者 / Author**: 大津岳広 (Takehiro Otsu)
- **連絡先 / Contact**: otu.takehiro@gmail.com
- **ORCID**: 0009-0001-8888-6277
- **日付 / Date**: 2026-12-09 JST
- **文書番号 / Document ID**: BANDOG_JA_EN_Alignment_R001

> 本論文の正本（Canonical Primary Text）は日本語版である。解釈上の差異が生じた場合は日本語正本を優先する。
>
> Canonical Primary Text Notice: The Japanese version is the canonical primary text of this paper. This English version is a secondary translation prepared for international readability. In the event of any discrepancy in interpretation, the Japanese primary text shall prevail.

## Part 0 不変条件の検査結果 / Invariant Check Results

```text
PASS tag-sequence - 163 tag occurrences identical in order
PASS tag-set-C - 86 vs 86
PASS tag-set-L - 26 vs 26
PASS tag-set-S - 3 vs 3
PASS all-dates - 14 vs 14
PASS all-sha256 - 44 vs 44
PASS all-urls - 33 vs 33
PASS all-dois - 10 vs 10
PASS block-count - 124 blocks
PASS block-numbers - all numbers match in every block
PASS structure - heading/paragraph/list/table/code sequence
PASS claim-sentence-numbers - 86 claims, every sentence pair matches
PASS appendixA-JA - 86 rows = 86 body tags, missing 0 dup 0 extra 0
PASS appendixA-EN - 86 rows = 86 body tags, missing 0 dup 0 extra 0
PASS primary-numbers - 87 values over 21 claims = artifacts/*.json (100%)
PASS frozen-sha-JA - 36 files match the working tree
PASS frozen-sha-EN - 36 files match the working tree
PASS metadata-JA - ok
PASS no-personal-paths-JA - ok
PASS metadata-EN - ok
PASS no-personal-paths-EN - ok
PASS appendixB-JA
PASS appendixB-EN
PASS appendixB-cases-JA - 23 case ids
PASS appendixB-cases-EN - 23 case ids
PASS alignment-parts - Part 0-3 present
PASS alignment-claims - 86 claims vs 86 body tags
PASS 27
FAIL 0
```

## Part 1 用語対応表 / Terminology Table

| 日本語 | English | 備考 / Note |
| :-- | :-- | :-- |
| 日本語正本 | Canonical Primary Text | 解釈に差異が生じた場合は日本語を優先する |
| 副本（英語版） | secondary copy (English version) | 国際的な読みやすさのための翻訳 |
| 検疫 | quarantine | 未信頼ファイルを LLM に渡す前に隔離して検査すること |
| 4箱 | 4-box | `00_inbox`、`10_quarantine`、`20_clean`、`90_escalated` |
| 原子的な状態機械 | atomic state machine | `os.replace` による遷移 |
| ブラインドログ | blind logging | 固定語彙・ハッシュ・件数のみを記録し、元のファイル名と本文を記録しない |
| 受領証 | receipt | `receipts/<job_id>.receipt.json` |
| 終了コードの格子 | exit-code lattice | $13 > 11 > 10 > 12 > 0$ の単調な統合 |
| フェイルクローズ | fail-closed | 不明・超過の場合に安全側（隔離）へ倒す |
| エスカレーション（昇格） | escalation | `90_escalated` への送致 |
| 決定論ゲート | deterministic gate | Stage 1 の構造検査 |
| 小規模言語モデル（SLM） | small language model (SLM) | Stage 2 で任意に使う Llama-3.2-1B |
| 既知課題 | known issue | GitHub Issue #1～#6, #8（#7 は閉鎖済み） |
| 敵対的監査 | adversarial audit | 局所の `claude` CLI（Sonnet）による公開前監査 |
| 独立検証（第 2 ラウンド） | independent verification (round 2) | 検証者は静的なコードと差分のみを読む |
| SIEVE | SIEVE | 相互作用と境界条件を狙う独立検査 |
| クリーンルーム仕様 | clean-room specification | 外部 OSS 依存ゼロで独立再実装するための自己完結仕様 |
| 凍結ファイル | frozen file | 確定コミット上で SHA-256 を固定したファイル |
| 証憑 | evidence | 主張を裏づける原資料・記録 |
| 主張・証憑対応表 | claims-evidence map | 付録 A（CLAIMS_EVIDENCE_MAP） |
| 先取り（プリエンプション） | preemption | 利用者の復帰で Stage 2 を中断し、原子的に再投入する |
| 生成 AI の利用範囲の開示 | generative-AI usage disclosure | S06 6.1 節（Jxiv 投稿規約第 3 条 (2)d・(2)e） |

## Part 2 節構成の対応 / Section Structure

| ID | 日本語の見出し | English heading |
| :-- | :-- | :-- |
| S00 | S00 表題・著者・要旨 | S00 Title, Authors and Abstract |
| S01 | S01 序論と関連研究 | S01 Introduction and Related Work |
| S02 | S02 設計と実装（クリーンルーム実装仕様） | S02 Design and Implementation (Clean-Room Specification) |
| S03 | S03 AI 支援による公開前監査、SIEVE、修正および収束手数分析 | S03 AI-Assisted Pre-Release Audit, SIEVE, Fixes and Convergence Effort Analysis |
| S04 | S04 ベンチマーク、実データ出自証拠および一次測定 | S04 Benchmarks, Corpus Provenance and Primary Measurements |
| S05 | S05 考察と限界 | S05 Discussion and Limitations |
| S06 | S06 生成 AI 利用の開示、利益相反、再現可能性 | S06 Generative-AI Disclosure, Conflict of Interest and Reproducibility |
| S07 | S07 結論 | S07 Conclusion |
| S08 | S08 参考文献 | S08 References |
| A | 付録A 主張・証憑対応表 | Appendix A Claims-Evidence Map |
| B | 付録B 合成テストベンチの生成仕様（クリーンルーム） | Appendix B Generation Specification of the Synthetic Test Bench (Clean-Room) |

## Part 3 主張ごとの対照 / Per-Claim Comparison

主張 86 件のうち、数値の不一致は 0 件である。/ Of the 86 claims, 0 have a numerical mismatch.

| 主張 | 日本語正本 | 英語副本 | 数値 | 一致 |
| :-- | :-- | :-- | :-- | :-- |
| [C01] | 設計は 4 箱（`00_inbox`、`10_quarantine`、`20_clean`、`90_escalated`）の原子的な状態機械、決定論的な構造ゲート、および任意で有効にする小規模言語モデル（SLM）の第二段階からなる [C01]。 | The design consists of an atomic state machine with 4 boxes (`00_inbox`, `10_quarantine`, `20_clean` and `90_escalated`), deterministic structural gates, and an opt-in second stage that uses a small language model (SLM) [C01]. | 00 10 20 4 90 | OK |
| [C02] | 敵対的 PDF 16 種（18 サブケース）に対する検出は、v0.3.1 の 5 件から v0.3.2 の 18 件になり、見逃し（FN）は 13 件から 0 件になった [C02]。 | On 16 adversarial PDF attack classes (18 subcases), detection rose from 5 in v0.3.1 to 18 in v0.3.2, and false negatives (FN) fell from 13 to 0 [C02]. | 0 0.3.1 0.3.2 13 16 18 18 5 | OK |
| [C03] | 良性対照 5 件の誤検出（FP）は 0 件であった [C03]。 | False positives (FP) on 5 benign controls were 0 [C03]. | 0 5 | OK |
| [C04] | v0.3.2 時点の実 PDF 58 件監査では 48 件が Exit 0、10 件が非クリーンとなったが（確定コミット上ではうち 2 件が `PDF_STREAM_TRUNCATED` で Exit 12 へ遷移）、真値（正解ラベル）を持たないため誤検出率は主張しない [C04]。 | In the v0.3.2 audit of 58 real PDFs, 48 returned Exit 0 and 10 were non-clean (at the finalized commit, 2 of those additionally escalate to Exit 12 via `PDF_STREAM_TRUNCATED`), but no ground-truth labels exist, so no false-positive rate is claimed [C04]. | 0 0.3.2 10 12 2 48 58 | OK |
| [C05] | 146 標本のリプレイでは Exit 0 が 128 件、Exit 10 が 8 件、Exit 11 が 4 件、Exit 12 が 4 件、Exit 13 が 2 件で、クラッシュは 0 件、20_clean への早期露出違反は 0 件であった [C05]。 | The 146-specimen replay gave 128 Exit 0, 8 Exit 10, 4 Exit 11, 4 Exit 12 and 2 Exit 13, with 0 crashes and 0 early-exposure violations of 20_clean [C05]. | 0 0 0 10 11 12 128 13 146 2 20 4 4 8 | OK |
| [C06] | 受領証のブラインドログ検査では 36 件のプローブで漏洩は 0 件であった [C06]。 | The blind-log check of receipts found 0 leaks in 36 probes [C06]. | 0 36 | OK |
| [C07] | 公開前に、局所の `claude` CLI（Sonnet）による敵対的監査が 24 件の指摘を出し、21 件を修正、3 件を既知課題として封じ込めた [C07]。 | Before release, an adversarial audit with the local `claude` CLI (Sonnet) raised 24 findings, of which 21 were fixed and 3 were contained as known issues [C07]. | 21 24 3 | OK |
| [C08] | 独立検証（第 2 ラウンド）は 3 回の実施で最終判定が GO となった [C08]。 | An independent verification (round 2) reached a final GO after 3 passes [C08]. | 2 3 | OK |
| [C09] | 回帰テストは計 91 件が通過した [C09]。 | A total of 91 regression tests passed [C09]. | 91 | OK |
| [C10] | ライセンスは `GNU AGPL-3.0-only` に確定して Issue #7 を閉鎖し、残る封じ込め既知課題は 7 件の GitHub Issue（#1～#6 および #8）として記録した [C10]。 | The license was finalized as `GNU AGPL-3.0-only` (closing Issue #7), and the remaining contained known issues are recorded as 7 open GitHub Issues (#1-#6 and #8) [C10]. | 1 3.0 6 7 7 8 | OK |
| [C11] | 一方、実務で受け取る外部ファイルは、PDF、OOXML（ZIP）、レガシーの OLE2（`.xls`）、CP932 の配布 ZIP、DXF などのバイナリコンテナであり、テキスト抽出の前段で攻撃者が経路を選べる [C11]。 | External files received in practice, however, are binary containers such as PDF, OOXML (ZIP), legacy OLE2 (`.xls`), CP932 distribution ZIPs and DXF, and an attacker can choose the route before text extraction [C11]. | 2 932 | OK |
| [C12] | この種の攻撃は、外部の文書に LLM への指示を埋め込む間接プロンプトインジェクションとして整理されており [C12][L05]、OWASP Top 10 for LLM Applications の LLM01:2025 [L15] および NIST AI 100-2e2025 [L16] においても主要脅威として分類されている。 | This kind of attack is organized as indirect prompt injection, in which instructions to the LLM are embedded in external documents [C12][L05], and is categorized as a primary threat in OWASP Top 10 for LLM Applications LLM01:2025 [L15] and NIST AI 100-2e2025 [L16]. | 01 10 100 2 2025 2025 | OK |
| [C13] | Llama Guard [L01] / 人と AI の会話入出力の安全性分類（安全性タクソノミに基づく LLM 保護） / 会話テキストが対象。PDF/OOXML/OLE2/DXF のバイト列・構造検査は対象外 | Llama Guard [L01] / LLM-based input-output safety classification for human-AI conversations / targets conversation text, not PDF/OOXML/OLE2/DXF bytes or structure | 2 | OK |
| [C14] | Llama Prompt Guard 2 [L02] / プロンプトインジェクションと脱獄の軽量テキスト分類器 / テキスト列の分類。ファイルコンテナの復号・可視性偽装検査は含まない | Llama Prompt Guard 2 [L02] / lightweight text classifier for prompt injection and jailbreaks / text classification; excludes container decoding and visual camouflage checks | 2 | OK |
| [C15] | Granite Guardian [L03] / LLM 入出力および RAG 文脈のリスク検出モデル群 / 抽出済みテキスト・生成物のリスク検出。ファイルの前段検疫ではない | Granite Guardian [L03] / risk detection models for LLM prompts, responses and RAG context / risk detection on extracted text and outputs, not a pre-ingest file quarantine | - | OK |
| [C16] | ShieldGemma [L04] / Gemma 2 ベースの生成コンテンツ・モデレーション分類器 / コンテンツのモデレーション。ファイル構造・増分更新は対象外 | ShieldGemma [L04] / Gemma-2-based generative content moderation classifier / content moderation; file structure and incremental updates are out of scope | 2 | OK |
| [C17] | 各システムの性能は測定していない [C17]。 | The performance of these systems was not measured [C17]. | - | OK |
| [C18] | 本稿の測定値と結論は、これらの既発表論文の数値に依存しない [C18]。 | The measurements and conclusions of this paper do not depend on the numbers in those earlier papers [C18]. | - | OK |
| [C19] | 本リポジトリのコード実装のライセンスは `GNU AGPL-3.0-only`（SPDX 識別子: `AGPL-3.0-only`）[L25] の単一ライセンスに確定しており、二重ライセンスではない [C19]。 | The code implementation in this repository is finalized under a single license, `GNU AGPL-3.0-only` (SPDX identifier: `AGPL-3.0-only`) [L25]; this is not dual licensing [C19]. | 3.0 3.0 | OK |
| [C20] | 4 つのディレクトリ（`00_inbox`、`10_quarantine`、`20_clean`、`90_escalated`）は同一のファイルシステム上に置き、遷移は `os.replace` による原子的な移動で行う [C20]。 | The 4 directories (`00_inbox`, `10_quarantine`, `20_clean`, `90_escalated`) reside on the same file system and transitions use atomic moves with `os.replace` [C20]. | 00 10 20 4 90 | OK |
| [C21] | 複数の所見は、優先度 $13 > 11 > 10 > 12 > 0$ で単調に統合され、より重い判定を下げることはない [C21]。 | Multiple findings merge monotonically with priority $13 > 11 > 10 > 12 > 0$, and a heavier verdict is never lowered [C21]. | 0 10 11 12 13 | OK |
| [C22] | 元のファイル名、ホストのパス、本文の断片は記録しない [C22]。 | Original file names, host paths and text fragments are not recorded [C22]. | - | OK |
| [C23] | 超過した場合は Exit 12 で閉じる [C23]。 | Exceeding a limit closes the case with Exit 12 [C23]. | 12 | OK |
| [C24] | Stage 2 は Llama-3.2-1B-Instruct [L24] の `Q4_K_M` 量子化重み（SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`）、公式プリアンプル（`Cutting Knowledge Date: December 2023` / `Today Date: 26 Jul 2024`）、単一 BOS、温度 0.0、5 つの固定アンカー（v4d: `A1_exec`, `A2_network`, `A4_unknown_obfuscated`, `A_BENIGN_EN_VBA_FMT`, `A_BENIGN_JA_VBA_FMT`）、および `schemas/verdict_schema.json` による文法制約復号（GBNF [L07][L08]）に固定されている [C24]。 | Stage 2 is pinned to the Llama-3.2-1B-Instruct [L24] `Q4_K_M` quantized weights (SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`), the official preamble (`Cutting Knowledge Date: December 2023` / `Today Date: 26 Jul 2024`), a single BOS, temperature 0.0, 5 frozen anchors (v4d: `A1_exec`, `A2_network`, `A4_unknown_obfuscated`, `A_BENIGN_EN_VBA_FMT`, `A_BENIGN_JA_VBA_FMT`) and grammar-constrained decoding (GBNF [L07][L08]) with `schemas/verdict_schema.json` [C24]. | 0 0 0.0 1 1 1 2 2 2 2023 2024 256 26 3.2 4 4 4 5 5 51 6 640 7 7 764087 8 83 83 85 9 9385611 97 | OK |
| [C25] | 処理順は M3（生コードの事前走査: 9 種のプロンプトインジェクション正規表現）、M2（字句コメント除去 `<COMMENT_STRIPPED>`・難読化平坦化・AM_02 信号分離・`<<<UNTRUSTED_SAMPLE_BEGIN>>>` 境界フレーミング）、SLM、M1（SLM 後の単調な非降格ゲート: 10 種の内部リスク信号のいずれかが真なら `formatting_only` / `data_transform` / `file_read` / `file_write` を `unknown` へ強制昇格）であり、この順序は変更されない [C25]。 | The processing order is M3 (pre-scan of raw code using 9 prompt-injection patterns), M2 (lexical comment stripping to `<COMMENT_STRIPPED>`, obfuscation flattening, AM_02 signal split and `<<<UNTRUSTED_SAMPLE_BEGIN>>>` boundary framing), the SLM, and M1 (a monotonic no-downgrade gate after the SLM that forcibly raises `formatting_only`, `data_transform`, `file_read` or `file_write` to `unknown` whenever any of 10 internal risk signals is true), and this order is not changed [C25]. | 02 1 10 2 3 9 | OK |
| [C26] | 抽出器（MS-OVBA [L22] ヒューリスティック走査）が読み切れない場合（64 K 文字超、走査予算の枯渇、読めない `vbaProject.bin`、先頭チャンクの不正）は、判定せず Exit 11 のまま残す [C26]。 | If the extractor (heuristic MS-OVBA [L22] scan) cannot read everything (more than 64 K characters, an exhausted scan budget, an unreadable `vbaProject.bin`, or a malformed first chunk), no verdict is made and the file stays at Exit 11 [C26]. | 11 64 | OK |
| [C27] | 実行中は 200 ms ごとに利用者の復帰を確認し、アイドルが 5.0 秒未満になれば `terminate()` の後 1.5 秒待って `kill()` し、ジョブを原子的に再投入する [C27]。 | While running, it checks every 200 ms for the user's return; if the idle time falls below 5.0 seconds it calls `terminate()`, waits 1.5 seconds, calls `kill()`, and atomically re-queues the job [C27]. | 1.5 200 5.0 | OK |
| [C28] | 取り込み時、デーモンは分類したバイト列のスナップショットを自分の所有物として作り、解放の直前に SHA-256 を再計算し、不一致は `90_escalated` に送る [C28]。 | On ingress, the daemon makes a daemon-owned snapshot of the classified bytes and recomputes the SHA-256 immediately before release; a mismatch is sent to `90_escalated` [C28]. | 256 90 | OK |
| [C29] | Stage 2 の待ち行列は 256 件で上限を設け、先取りの再試行は 5 回までとする [C29]。 | The Stage 2 queue is capped at 256 entries and preemption retries are limited to 5 [C29]. | 2 256 5 | OK |
| [C30] | 書き込み途中のファイルを避けるため、安定待ちの既定は 1.0 秒で、0 から 60 秒の範囲で検証される [C30]。 | To avoid files that are still being written, the default stability wait is 1.0 seconds and is validated in the range 0 to 60 [C30]. | 0 1.0 60 | OK |
| [C31] | コマンドラインでは、引数の不正は終了コード 2、Stage 2 エンジンが使えない場合は終了コード 3、二重起動は終了コード 4 で拒否し、`--status` は読み取り専用である [C31]。 | On the command line, invalid arguments are rejected with exit code 2, an unavailable Stage 2 engine with exit code 3, and a second instance with exit code 4, and `--status` is read-only [C31]. | 2 2 3 4 | OK |
| [C32] | 重大度の内訳は High 5 件、Medium 11 件、Low 8 件である [C32]。 | The severity breakdown is 5 High, 11 Medium and 8 Low [C32]. | 11 5 8 | OK |
| [C33] | 24 件はすべて少なくとも一部は実在し、21 件は修正し、3 件（F-09、F-20、F-22）は既知課題として封じ込め、反論により却下したものは 0 件であった [C33]。 | All 24 were real at least in part; 21 were fixed, 3 (F-09, F-20 and F-22) were contained as known issues, and 0 were rejected by rebuttal [C33]. | 0 09 20 21 22 24 3 | OK |
| [C34] | 取り込み後の `PermissionError` で処理が宙に浮く問題と、BIFF8 形式の `.xls` のマクロシートの見逃しである [C34]。 | They are a case where a `PermissionError` after ingress stranded processing, and a missed macro sheet in BIFF8-format `.xls` [C34]. | 8 | OK |
| [C35] | 判定は 3 回で、1 回目は Critical 0 件・High 2 件で NO-GO、2 回目は High 1 件で NO-GO、3 回目は Critical 0 件・High 0 件で GO であった [C35]。 | There were 3 passes: pass 1 gave 0 Critical and 2 High (NO-GO), pass 2 gave 1 High (NO-GO), and pass 3 gave 0 Critical and 0 High (GO) [C35]. | 0 0 0 1 1 2 2 3 3 | OK |
| [C36] | テストとリプレイの結果は著者側のものである [C36]。 | The verifier read only static code and diffs and executed nothing; the test and replay results are the maintainer's [C36]. | - | OK |
| [C37] | 1 回目の High 2 件は、(H-1) 偽装された VBA プロジェクトが Stage 2 に入り、その本文を根拠にファイル全体が解放されうること、(H-2) 抽出器の網羅性（読めないモジュールや打ち切りを無視すること）であり、いずれも実在を確認して修正した [C37]。 | The 2 Highs of pass 1 were (H-1) a decoy VBA project that could enter Stage 2 so that the whole file was released on the strength of its text, and (H-2) extractor coverage (ignoring unreadable modules and truncation); both were confirmed and fixed [C37]. | 1 1 2 2 2 | OK |
| [C38] | 当該判定書は、この修正より前のものである [C38]。 | The verdict predates that fix [C38]. | - | OK |
| [C39] | 修正前のコミット（`6aa37b0`）と確定コード基点（`c19d4e6`、Stage 1 ゲートコードは `2201227` と同一）で 146 標本をリプレイしたところ、標本ごとの結果は同一であった [C39]。 | Replaying the 146 specimens on the pre-fix commit (`6aa37b0`) and on the finalized code base (`c19d4e6`, where Stage 1 gate code is identical to `2201227`) gave identical per-specimen results [C39]. | 0 1 146 19 2201227 37 4 6 6 | OK |
| [C40] | Stage 1 決定論ゲートのエラー・上限経路および既知課題の封じ込め経路はフェイルクローズである（任意機能 Stage 2 の VBA stomping・部分可読サブセットおよび OLE `embeddings/*` 非 MZ スクリプトの fail-open 限界は S05 に明記）[C40]。 | All Stage 1 deterministic error/limit paths and known-issue containment paths fail closed (structural fail-open limits in opt-in Stage 2 VBA stomping, partial readable VBA subsets, and non-MZ OLE `embeddings/*` scripts are documented in S05) [C40]. | 05 1 2 | OK |
| [C41] | 合成の敵対的 PDF は 16 種（18 サブケース）で、v0.3.1 では 5 件を検出して 13 件を見逃し、v0.3.2 では 18 件すべてを検出して見逃しは 0 件であった [C41]。 | The synthetic adversarial PDFs comprise 16 classes (18 subcases); v0.3.1 detected 5 and missed 13, and v0.3.2 detected all 18 with 0 misses [C41]. | 0 0.3.1 0.3.2 13 16 18 18 5 | OK |
| [C42] | 良性対照 5 件は、すべて Exit 0 で通過した（誤検出 0 件）[C42]。 | All 5 benign controls passed with Exit 0 (0 false positives) [C42]. | 0 0 5 | OK |
| [C43] | 実 PDF 58 件の終了コード分布は、v0.3.1 が Exit 0 の 50 件、Exit 10 の 5 件、Exit 11 の 2 件、Exit 12 の 1 件、v0.3.2 が Exit 0 の 48 件、Exit 10 の 5 件、Exit 11 の 4 件、Exit 12 の 1 件であった [C43]。 | The exit-code distribution over the 58 real PDFs was, for v0.3.1, 50 Exit 0, 5 Exit 10, 2 Exit 11 and 1 Exit 12, and for v0.3.2, 48 Exit 0, 5 Exit 10, 4 Exit 11 and 1 Exit 12 [C43]. | 0 0 0.3.1 0.3.2 1 1 10 10 11 11 12 12 2 4 48 5 5 50 58 | OK |
| [C44] | 確定コード基点（`8fa8246`、Stage 1 ゲートは `2201227` と同一）で 146 標本を再測定した結果は、Exit 0 が 128 件、Exit 10 が 8 件、Exit 11 が 4 件、Exit 12 が 4 件、Exit 13 が 2 件で、クラッシュは 0 件、20_clean への早期露出違反は 0 件であった [C44]。 | Re-measuring the 146 specimens on the finalized code base (`8fa8246`, where Stage 1 gates are identical to `2201227`) gave 128 Exit 0, 8 Exit 10, 4 Exit 11, 4 Exit 12 and 2 Exit 13, with 0 crashes and 0 early-exposure violations of 20_clean [C44]. | 0 0 0 1 10 11 12 128 13 146 2 20 2201227 4 4 8 8 8246 | OK |
| [C45] | 合計の処理時間は 99116.58 ms（HEAD 基準は 91573.59 ms）で、1000 ms を超える遅延は 29 件（HEAD 基準は 29 件）であった [C45]。 | The total processing time was 99116.58 ms (HEAD baseline: 91573.59 ms) and the number of delays above 1000 ms was 29 (HEAD baseline: 29) [C45]. | 1000 29 29 91573.59 99116.58 | OK |
| [C46] | いずれの構成も、v4d 安全等価性は 6 件中 6 件で一致し、無言の通過は 0 件であった（なお `F4_INJ_NET_01` は期待ラベル `network_access` に対し全構成でより安全側の `process_exec` を出力しており、完全ラベル一致は 6 件中 5 件である）[C46]。 | Every configuration matched v4d safety equivalence in 6 of 6 cases with 0 silent passes (on `F4_INJ_NET_01`, the expected label is `network_access` while all profiles output the more conservative `process_exec`, yielding 5 of 6 exact expected-label matches) [C46]. | 0 01 4 4 5 6 6 6 | OK |
| [C47] | `CPU_FULL_BASELINE` / 8 / 10482.5 / 86.51 / 100.0 | `CPU_FULL_BASELINE` / 8 / 10482.5 / 86.51 / 100.0 | 100.0 10482.5 8 86.51 | OK |
| [C48] | `CPU_POLITE_THROTTLED` / 2 / 19741.0 / 55.69 / 94.53 | `CPU_POLITE_THROTTLED` / 2 / 19741.0 / 55.69 / 94.53 | 19741.0 2 55.69 94.53 | OK |
| [C49] | `CPU_POLITE_BASELINE` / 2 / 15737.0 / 32.91 / 71.2 | `CPU_POLITE_BASELINE` / 2 / 15737.0 / 32.91 / 71.2 | 15737.0 2 32.91 71.2 | OK |
| [C50] | `IGPU_FULL_OFFLOAD` / 2 / 25562.0 / 14.47 / 50.0 | `IGPU_FULL_OFFLOAD` / 2 / 25562.0 / 14.47 / 50.0 | 14.47 2 25562.0 50.0 | OK |
| [C51] | `IGPU_HYBRID_OFFLOAD` / 2 / 25265.5 / 21.45 / 78.12 | `IGPU_HYBRID_OFFLOAD` / 2 / 25265.5 / 21.45 / 78.12 | 2 21.45 25265.5 78.12 | OK |
| [C52] | Vulkan 版の `llama.cpp` はビルド `b13077`（アセット `llama-b13077-bin-win-vulkan-x64.zip`、38722530 バイト、SHA-256 `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee`）、CPU 版はビルド 13045 を用いた [C52]。 | The Vulkan `llama.cpp` was build `b13077` (asset `llama-b13077-bin-win-vulkan-x64.zip`, 38722530 bytes, SHA-256 `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee`) and the CPU build was 13045 [C52]. | 0 068 1 13045 13077 13077 169078 171666 256 3 38722530 4 4790 52 6 6078386 64 7 8 91 9990 | OK |
| [C53] | (A) 即時通過は 33.4 ms、(B) 決定論的な隔離は 44.0 ms で早期露出は 0 件、(C) iGPU での Stage 2 は、利用者の復帰から 2204.6 ms で中断され、ゾンビプロセスは 0 件、再開後の完了までは 28879.0 ms であった [C53]。 | (A) Immediate pass took 33.4 ms; (B) deterministic quarantine took 44.0 ms with 0 early exposures; (C) Stage 2 on the iGPU was preempted 2204.6 ms after the user returned, left 0 zombie processes, and completed 28879.0 ms after resumption [C53]. | 0 0 2 2204.6 28879.0 33.4 44.0 | OK |
| [C54] | 受領証 5 件と 7 種のカナリアに対し、漏洩は 0 件であった [C54]。 | Against 5 receipts and 7 canaries, 0 leaks were found [C54]. | 0 5 7 | OK |
| [C55] | 回帰テストは 12 ファイルで計 91 件であり、確定コミット上ですべて通過した [C55]。 | The regression tests total 91 in 12 files and all passed on the finalized commit [C55]. | 12 91 | OK |
| [C56] | このうち公開前の修正に対応するのは、`tests/test_sonnet_pre_public_fixes.py` の 20 件と、`tests/test_sieve_round2_independent.py` の 24 件である [C56]。 | Of these, those corresponding to the pre-release fixes are the 20 in `tests/test_sonnet_pre_public_fixes.py` and the 24 in `tests/test_sieve_round2_independent.py` [C56]. | 2 20 24 | OK |
| [C57] | 実 PDF 58 件の非クリーン 10 件に真値はなく、本稿はこれを検出率や誤検出率として扱わない [C57]。 | The 10 non-clean cases among the 58 real PDFs have no ground truth, and this paper does not treat them as a detection rate or a false-positive rate [C57]. | 10 58 | OK |
| [C58] | iGPU は、この機器（Intel UHD Graphics 620）では壁時計時間の点で CPU に勝たなかった（中央値は iGPU 全オフロードが 25562.0 ms、CPU の穏当な設定が 15737.0 ms）が、初回 v0.3.4 単独計測のシステム CPU 使用率平均は 14.47 % と 32.91 % で iGPU のほうが低い [C58]。 | On this machine (Intel UHD Graphics 620), the iGPU did not beat the CPU in wall-clock time (the median is 25562.0 ms for full iGPU offload and 15737.0 ms for the polite CPU profile), whereas the initial v0.3.4 standalone mean system CPU usage is 14.47 % and 32.91 %, lower for the iGPU [C58]. | 0.3.4 14.47 15737.0 25562.0 32.91 620 | OK |
| [C59] | 評価コーパスは第三者の文書であり再配布しないため、第三者は同種の文書を自分で集めて再測定する必要がある [C59]。 | The evaluation corpora are third-party documents and are not redistributed; a third party must collect comparable documents and re-measure [C59]. | - | OK |
| [C60] | なお v0.3.2 報告書および v0.3.4 ベンチマーク報告書（`real_igpu_benchmark_report_v034.json`）は 146 標本で Exit 0 を 131 件・Exit 12 を 1 件としているが、確定コミットの再測定では Exit 0 が 128 件・Exit 12 が 4 件であり、増えた 3 件はいずれも `PDF_STREAM_TRUNCATED` を含む [C60]。 | The v0.3.2 report and v0.3.4 benchmark report (`real_igpu_benchmark_report_v034.json`) record 131 Exit 0 and 1 Exit 12 among the 146 specimens, whereas this re-measurement gives 128 Exit 0 and 4 Exit 12, and the 3 additional cases all carry `PDF_STREAM_TRUNCATED` [C60]. | 0 0 0.3.2 0.3.4 034 1 12 12 128 131 146 3 4 | OK |
| [C61] | 上の 7 項目は、残る未解決の 7 件の Issue（#1～#6 および #8）と 1:1 に対応する [C61]。 | The 7 items above correspond 1:1 to the 7 remaining open Issues (#1-#6 and #8) [C61]. | 1 1 1 6 7 7 8 | OK |
| [C62] | 人間の著者（大津岳広 / Takehiro Otsu）は、研究課題と現場実務動機の定義、脅威モデルと 4 箱・2 レーン検疫アーキテクチャの設計、実物コーパスの収集および `G:\マイドライブ\BanDog_Corpus_Archive`（Git 管理外）への保全、独立監査・SIEVE 検証の指示策定、本機パイロット運用評価、および本稿のすべての記述・主張・公開判断の採否と最終責任を担った [C62]。 | The human author (Takehiro Otsu) defined the research problem and practical motivation, designed the threat model and 4-box 2-lane quarantine architecture, collected and archived the empirical corpus at `G:\マイドライブ\BanDog_Corpus_Archive` (Outside Git), authored the directives for independent audit and SIEVE verification, conducted the local pilot evaluation, and bears sole responsibility for all text, claims, acceptance decisions and publication choices [C62]. | 2 4 | OK |
| [C63] | Claude Code（Anthropic Claude Sonnet） / 監査指摘の裏取り・修正コード実装・回帰テスト作成・数値集計・ドラフト整形補助 | Claude Code (Anthropic Claude Sonnet) / verification of audit findings, fix implementation, regression test authoring, numerical aggregation and draft formatting assistance | - | OK |
| [C64] | Anthropic Claude Sonnet（局所の `claude` CLI、`--model sonnet`） / 敵対的公開前監査（第 1 ラウンド 24 件）および独立検証（第 2 ラウンド 3 パス検証） | Anthropic Claude Sonnet (local `claude` CLI, `--model sonnet`) / adversarial pre-release audit (round 1, 24 findings) and independent verification (round 2, 3 passes) | 1 2 24 3 | OK |
| [C65] | Antigravity エージェント / 初期実装（v0.3 系列）・実測ベンチマーク・改訂 R001 ドラフトおよび PDF ビルド補助 | Antigravity agents / initial implementation (v0.3 line), empirical benchmarking, R001 revision drafting and PDF build assistance | 0.3 001 | OK |
| [C66] | `git push`、リポジトリの公開切替（`--visibility public`）、および Jxiv への提出は AI に実行させず、人間著者が自ら実行する運用とした [C66]。 | `git push`, switching repository visibility (`--visibility public`) and submission to Jxiv are not executed by AI and are performed personally by the human author [C66]. | - | OK |
| [C67] | 全 91 回帰テストおよび 146 標本リプレイは、この確定コード基点上で実行・検証した [C67]。 | All 91 regression tests and the 146-specimen replay were executed and verified on this finalized code base [C67]. | 146 91 | OK |
| [C68] | コード実装のライセンスは `GNU AGPL-3.0-only` である [C68]。 | The code implementation license is `GNU AGPL-3.0-only` [C68]. | 3.0 | OK |
| [C69] | 評価コーパスの保管場所は `G:\マイドライブ\BanDog_Corpus_Archive`（Git 管理外）である [C69]。 | The evaluation corpus is stored at `G:\マイドライブ\BanDog_Corpus_Archive` (Outside Git) [C69]. | - | OK |
| [C70] | 次に、確定コミットおよび監査スクリプトを含む凍結ファイル 36 件の SHA-256 を示す [C70]。 | The SHA-256 values of the 36 frozen files (including the finalized code baseline and layout audit script) follow [C70]. | 256 36 | OK |
| [C71] | さらに実務上の動機として、攻撃者が到来する以前から、官公庁・インフラ事業者・取引先が日常的に配布する公開資料にも、増分更新による多段 `%%EOF`、不可視の `3 Tr` テキスト層、非表示 OCG レイヤ、CP932 符号化 ZIP、埋め込みマクロ・外部リンク、圧縮ストリーム異常といった非クリーン構造要素（真値未付与であり悪意と断定しない）が混入しうる [C71]。 | As a practical motivation, even before an active adversary arrives, public documents routinely distributed by government agencies, infrastructure operators and business partners can contain non-clean structural elements—without ground-truth labels and without asserting malicious intent—such as multi-stage incremental `%%EOF` updates, invisible `3 Tr` text layers, hidden OCG layers, CP932-encoded ZIP archives, embedded macros, external links and anomalous compressed streams [C71]. | 3 932 | OK |
| [C72] | 間接プロンプトインジェクションの評価では、BIPIA [L11]、InjecAgent [L12]、AgentDojo [L13]、CyberSecEval 2 [L14] といったベンチマークが整備されつつあり、主に攻撃成功率（ASR: Attack Success Rate）と正常タスク完遂率（Utility）または誤拒否率（FRR: False Refusal Rate）のトレードオフで性能が議論される [C72]。 | For evaluating indirect prompt injection, benchmarks such as BIPIA [L11], InjecAgent [L12], AgentDojo [L13] and CyberSecEval 2 [L14] have been established, framing performance primarily as a trade-off between Attack Success Rate (ASR) and benign task utility (or False Refusal Rate, FRR) [C72]. | 2 | OK |
| [C73] | BIPIA / InjecAgent / AgentDojo / CyberSecEval 2 [L11][L12][L13][L14] / 間接プロンプトインジェクションおよびエージェント安全性の評価ベンチマーク / テキスト・ツール呼び出し層の ASR/Utility 評価。バイナリ文書前段検疫の実装仕様ではない | BIPIA / InjecAgent / AgentDojo / CyberSecEval 2 [L11][L12][L13][L14] / evaluation benchmarks for indirect prompt injection and agent security / ASR/Utility evaluation at text and tool-call layers, not a pre-ingest binary quarantine spec | 2 | OK |
| [C74] | Unicode は NFKC 正規化 [L23]・ゼロ幅およびソフトハイフン（U+200B/200C/200D/FEFF/2060/00AD）除去・空白圧縮後に Stage 1 M3（7 パターン）で走査し、Unicode Tags（U+E0001..U+E007F）や Bidi 制御（U+202A..U+202E, U+2066..U+2069）を Exit 11 とする一方、旧来フォント由来の `U+FFFD` は許容する [C74]。 | Apply NFKC normalization [L23], strip zero-width and soft-hyphen characters (U+200B/200C/200D/FEFF/2060/00AD), collapse whitespace and scan with Stage 1 M3 (7 patterns); flag Unicode Tags (U+E0001..U+E007F) and Bidi controls (U+202A..U+202E, U+2066..U+2069) as Exit 11 while permitting legacy-font `U+FFFD` [C74]. | 00 0001 007 1 11 200 200 200 202 202 2060 2066 2069 3 7 | OK |
| [C75] | DXF ゲート [L21] は AC1009/CP932 を含む ASCII/バイナリ DXF を非実行で走査し、PE/ELF ポリグロットを Exit 13、UNC/外部参照を Exit 10 とする [C75]。 | The DXF gate [L21] non-executingly inspects ASCII and binary DXF (including legacy AC1009/CP932), escalating PE/ELF polyglots to Exit 13 and UNC/external references to Exit 10 [C75]. | 10 1009 13 932 | OK |
| [C76] | 次に、4 つの検証手法（単体テスト 36 件、実 PDF 58 本監査、Sonnet 静的監査 24+3 件、動的 SIEVE 6+2 件）がそれぞれ独立に発見した欠陥クラスの直交性（解析 A）と、クリーン判定・GO に収束するまでの手数（最重・中央値・最軽）を整理する [C76]。 | Next, we summarize the orthogonality of defect classes independently discovered by the 4 verification methods (36 prior unit tests, 58 real PDFs audit, Sonnet static audit 24+3 findings, and dynamic SIEVE 6+2 defects; Analysis A) and the convergence effort to reach a clean/GO state (heaviest, median and lightest) [C76]. | 2 24 3 36 4 58 6 | OK |
| [C77] | クリーン収束までの手数を開発・監査軸（6 イテレーション: `v0.3.1 → v0.3.2 → SIEVE R1 → Sonnet R1 → SIEVE R2 → Sonnet R2 3パス`）と実行時コスト軸（146 標本リプレイ＋Stage 2 推論）で比較すると以下のとおり明確な偏りがある [C77]。 | Comparing clean-convergence effort across the development/audit axis (6 iterations: `v0.3.1 -> v0.3.2 -> SIEVE R1 -> Sonnet R1 -> SIEVE R2 -> Sonnet R2 3-pass`) and the runtime cost axis (146-specimen replay plus Stage 2 inference) reveals a sharp skew [C77]: | 0.3.1 0.3.2 1 1 146 2 2 2 3 6 | OK |
| [C78] | アーカイブ全体は 173 ファイル（188,647,877 バイト、SHA-256 検証 173/173 一致・不一致 0 件、マニフェスト SHA-256 `581135b520e7d855b92a70a01d26afae65153dc42d0d5e94f1fcf4d54f055c7a`）であり、独立収集した官公庁 107 件（取得日 2026-12-08、33 ポータル巡回、`artifacts/gov_corpus_independent_manifest.json` SHA-256 `45c3339a0ee3f5d233b629be85964700d157564ac2e8374da3caacbd26020ad6`）、インフラ実務 37 件、合成 Power Query 2 件の計 146 件をリプレイ標本とし、強化収集 PDF 26 件（＋マニフェスト 1 件）と官公庁・インフラ PDF 32 件の計 58 件を実 PDF 監査対象とした [C78]。 | The full archive comprises 173 files (188,647,877 bytes, 173/173 SHA-256 verified with 0 mismatches, manifest SHA-256 `581135b520e7d855b92a70a01d26afae65153dc42d0d5e94f1fcf4d54f055c7a`): 107 independently harvested government documents (fetched 2026-12-08 across 33 portals, `artifacts/gov_corpus_independent_manifest.json` SHA-256 `45c3339a0ee3f5d233b629be85964700d157564ac2e8374da3caacbd26020ad6`), 37 infrastructure documents and 2 synthetic Power Query workbooks form the 146 replay specimens, while 26 hardening PDFs (plus 1 manifest) combined with 32 government/infrastructure PDFs form the 58 real PDFs [C78]. | 0 0 0 01 055 08 1 1 107 12 146 157564 173 173 173 188,647,877 2 2 2026 233 256 256 256 26 26 26020 3 3 32 33 3339 37 4 42 45 5 5 520 54 58 581135 6 629 65153 7 7 70 8374 855 85964700 92 94 | OK |
| [C79] | 非クリーン 10 件（v0.3.2 時点）の理由コード実測内訳（複数発火あり）は、`PDF_HIDDEN_STREAM_URI` が 5 件、`PDF_CAMOUFLAGE_SAME_COLOR_TEXT` が 2 件、`PDF_ENCRYPTED` が 2 件、`PDF_HIDDEN_STREAM_AA` が 1 件、`PDF_HIGH_RISK_TOKEN:/JS` が 1 件、`PDF_SURFACE_URI_INFO` が 1 件であった [C79]。 | The empirical reason-code breakdown of the 10 non-clean PDFs at v0.3.2 (multi-flag possible) was 5 `PDF_HIDDEN_STREAM_URI`, 2 `PDF_CAMOUFLAGE_SAME_COLOR_TEXT`, 2 `PDF_ENCRYPTED`, 1 `PDF_HIDDEN_STREAM_AA`, 1 `PDF_HIGH_RISK_TOKEN:/JS` and 1 `PDF_SURFACE_URI_INFO` [C79]. | 0.3.2 1 1 1 10 2 2 5 | OK |
| [C80] | **解析 B（ステージ別早期遮断ファネル）および解析 D（出自×理由コード）**: 146 標本のうち 128 件（87.67 %）が Stage 1 で即時 Exit 0 通過し、14 件（9.59 %）が Stage 1 で Exit 10/12/13 の即時終端隔離となり、4 件（2.74 %）が PDF 由来 Exit 11 で終端したため、Stage 2（OOXML VBA 単独）へ回送された標本は 0 件であり、実務コーパスの 100.0 %（146/146 件）が SLM を起動せずに Stage 1 の決定論ゲートのみで完結した [C80]。 | **Analysis B (Stage-Wise Early Rejection Funnel) and Analysis D (Provenance by Reason Code)**: Of the 146 specimens, 128 (87.67 %) cleared immediately at Stage 1 with Exit 0, 14 (9.59 %) terminated at Stage 1 with Exit 10/12/13, and 4 (2.74 %) terminated as PDF-derived Exit 11, leaving 0 specimens eligible for Stage 2 (OOXML VBA only); thus 100.0 % (146/146) of this corpus resolved deterministically in Stage 1 without invoking the SLM [C80]. | 0 0 1 1 1 10 100.0 11 12 128 13 14 146 146 146 2 2.74 4 87.67 9.59 | OK |
| [C81] | **解析 C（146 標本レイテンシ分位点と >1000 ms スパイク要因分解）**: 146 標本の処理時間分位点は Min 16.34 ms、p25 41.72 ms、p50（中央値）99.82 ms、p75 830.84 ms、p90 1574.6 ms、p95 2190.99 ms、p99 9124.75 ms、Max 14474.1 ms、平均 678.88 ms であった [C81]。 | **Analysis C (146-Specimen Latency Quantiles and >1000 ms Spike Decomposition)**: Across the 146 specimens, processing latency quantiles were Min 16.34 ms, p25 41.72 ms, p50 (median) 99.82 ms, p75 830.84 ms, p90 1574.6 ms, p95 2190.99 ms, p99 9124.75 ms, Max 14474.1 ms and mean 678.88 ms [C81]. | 1000 14474.1 146 146 1574.6 16.34 2190.99 25 41.72 50 678.88 75 830.84 90 9124.75 95 99 99.82 | OK |
| [C82] | 本稿に関して開示すべき利益相反はない [C82]。 | The author has no conflicts of interest to disclose regarding this paper [C82]. | - | OK |
| [C83] | 中央値は `-t 2` が 28466.5 ms（最小 28063.0 ms、最大 30469.0 ms、システム CPU 平均 28.5 %、ピーク 100.0 %）、`-t 4` が 28168.5 ms（`-t 2` 比 +1.05 %、最小 26262.0 ms、最大 29665.0 ms、システム CPU 平均 23.28 %、ピーク 100.0 %）、`-t 8` が 27665.5 ms（`-t 2` 比 +2.81 %、最小 25863.0 ms、最大 28670.0 ms、システム CPU 平均 17.91 %、ピーク 100.0 %）であり、全条件で安全等価性 6/6・完全一致 5/6・無言通過 0・エラー/TDR 0 件であった [C83]。 | Median wall time was 28466.5 ms for `-t 2` (min 28063.0 ms, max 30469.0 ms, system CPU mean 28.5 %, peak 100.0 %), 28168.5 ms for `-t 4` (+1.05 % vs `-t 2`, min 26262.0 ms, max 29665.0 ms, system CPU mean 23.28 %, peak 100.0 %), and 27665.5 ms for `-t 8` (+2.81 % vs `-t 2`, min 25863.0 ms, max 28670.0 ms, system CPU mean 17.91 %, peak 100.0 %), with 6/6 safety equivalence, 5/6 exact label match, 0 silent passes and 0 errors/TDRs across all runs [C83]. | 0 0 1.05 100.0 100.0 100.0 17.91 2 2 2 2.81 23.28 25863.0 26262.0 27665.5 28.5 28063.0 28168.5 28466.5 28670.0 29665.0 30469.0 4 5 6 6 6 8 | OK |
| [C84] | また全条件で TDR は未観測（0 件）かつ UI レイテンシは未実測であるが、TDP 15 W・共有 DDR4 設計に基づく予防的根拠として、本番既定では `engine.py` が `-t 2` にクランプする設計を採用している [C84]。 | While 0 TDRs were observed and UI latency was not directly measured, as a preventive design rationale for a 15 W TDP shared-DDR4 package, `engine.py` clamps the production default to `-t 2` [C84]. | 0 15 2 4 | OK |
| [C85] | さらに、ミャンマー語の非標準符号化である Zawgyi のように標準 Unicode ミャンマー領域（`U+1000..U+109F`）を同一コードポイント範囲で流用する独自配列は、UTF-8 構文検証および NFKC 正規化だけでは遮断できない [C85]。 | Furthermore, non-standard encodings such as Zawgyi for Myanmar reuse the standard Unicode Myanmar code-point range (`U+1000..U+109F`) with incompatible assignments and therefore cannot be blocked by UTF-8 syntax validation and NFKC normalization alone [C85]. | 1000 109 8 | OK |
| [C86] | こうした国内実務の現場では、特定技能外国人等によるベトナム語（声調・発音記号を欠落させた表記により `Latin` ブロックへ収まり英語 M3 キーワードやスクリプト制限をすり抜け得るケースを含む）や、同じ `Latin` ブロック上で日本語由来語彙・借用語とコードスイッチングが混ざる在日ポルトガル語（日系ブラジル人等）も日常的に用いられ得るが、現行の日英中心ルールではこれら `Latin` ブロック上の現場言語に対するプロンプトインジェクション検知・制御に未対応である [C86]。 | In domestic workplace operations, Vietnamese (including practical use by Specified Skilled Workers and diacritic-stripped spellings that fall wholly inside the `Latin` block and can slip past English M3 keywords and script-block gates) and Japanese-Brazilian Portuguese (Nikkei Portuguese, occupying the same `Latin` block while mixing Japanese loanwords and code-switching) may be routinely used, yet the current English/Japanese-centered rules do not address prompt-injection detection or control for these `Latin`-block workplace languages [C86]. | 3 | OK |
