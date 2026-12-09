# BanDog R001 和英対照表 / JA-EN Alignment Table

**著者 / Author:** 大津岳広 (Takehiro Otsu)  
**連絡先 / Contact:** otu.takehiro@gmail.com  
**所属 / Affiliation:** 独立研究者・技術者（日本）、YamRail Project / Independent Researcher and Engineer (Japan), YamRail Project  
**ORCID:** 0009-0001-8888-6277  
**日付 / Date:** 2026-12-09 JST  
**文書番号 / Document ID:** BANDOG_JA_EN_Alignment_R001

> 本論文の正本（Canonical Primary Text）は日本語版である。解釈上の差異が生じた場合は日本語正本を優先する。

> Canonical Primary Text Notice: The Japanese version is the canonical primary text of this paper. This English version is a secondary translation prepared for international readability. In the event of any discrepancy in interpretation, the Japanese primary text shall prevail.

本書は、日本語正本（BANDOG_JA_R001）と英語副本（BANDOG_EN_R001）の対応を示す。 / This document shows the correspondence between the Japanese canonical text (BANDOG_JA_R001) and the English secondary copy (BANDOG_EN_R001).

## Part 0 不変条件の検査結果 / Invariant Check Results

`scripts/check_bilingual_invariants.py` の実行結果（日本語正本と英語副本の対）。 / Result of running `scripts/check_bilingual_invariants.py` on the JA and EN pair.

```text
PASS tag-sequence - 99 tag occurrences identical in order
PASS tag-set-C - 70 vs 70
PASS tag-set-L - 10 vs 10
PASS tag-set-S - 3 vs 3
PASS all-dates - 4 vs 4
PASS all-sha256 - 40 vs 40
PASS all-urls - 7 vs 7
PASS all-dois - 6 vs 6
PASS block-count - 107 blocks
PASS block-numbers - all numbers match in every block
PASS structure - heading/paragraph/list/table/code sequence
PASS claim-sentence-numbers - 70 claims, every sentence pair matches
PASS appendixA-JA - 70 rows = 70 body tags, missing 0 dup 0 extra 0
PASS appendixA-EN - 70 rows = 70 body tags, missing 0 dup 0 extra 0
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
PASS 25
FAIL 0
```

## Part 1 用語対応表 / Terminology Table

| 日本語 | English | 備考 / Note |
| --- | --- | --- |
| 日本語正本 | Canonical Primary Text | 解釈に差異が生じた場合は日本語を優先する |
| 副本（英語版） | secondary copy (English version) | 国際的な読みやすさのための翻訳 |
| 検疫 | quarantine | 未信頼ファイルをLLMに渡す前に隔離して検査すること |
| 4箱 | 4-box | `00_inbox`、`10_quarantine`、`20_clean`、`90_escalated` |
| 原子的な状態機械 | atomic state machine | `os.replace` による遷移 |
| ブラインドログ | blind logging | 固定語彙・ハッシュ・件数のみを記録し、元のファイル名と本文を記録しない |
| 受領証 | receipt | `receipts/<job_id>.receipt.json` |
| 終了コードの格子 | exit-code lattice | 13 ≻ 11 ≻ 10 ≻ 12 ≻ 0 の単調な統合 |
| フェイルクローズ | fail-closed | 不明・超過の場合に安全側（隔離）へ倒す |
| エスカレーション（昇格） | escalation | `90_escalated` への送致 |
| 決定論ゲート | deterministic gate | Stage 1 の構造検査 |
| 小規模言語モデル（SLM） | small language model (SLM) | Stage 2 で任意に使う Llama-3.2-1B |
| 既知課題 | known issue | GitHub Issue #1〜#8 に記録 |
| 敵対的監査 | adversarial audit | 局所の `claude` CLI（Sonnet）による公開前監査 |
| 独立検証（第2ラウンド） | independent verification (round 2) | 検証者は静的なコードと差分のみを読む |
| SIEVE | SIEVE | 相互作用と境界条件を狙う独立検査（略語は原語のまま） |
| 凍結ファイル | frozen file | SHA-256 を固定したファイル |
| 証憑 | evidence | 主張を裏づける原資料・記録 |
| 主張・証憑対応表 | claims-evidence map | 付録A（CLAIMS_EVIDENCE_MAP） |
| 真値（正解ラベル） | ground truth | 実PDF 58件には存在しない |
| 見逃し（FN）／誤検出（FP） | false negative (FN) / false positive (FP) | 合成ケースでのみ主張する |
| 先取り（プリエンプション） | preemption | 利用者の復帰で Stage 2 を中断し、原子的に再投入する |
| 生成AIの利用範囲の開示 | generative-AI usage disclosure | S06 6.1節（Jxiv投稿規約 第3条(2)d・(2)e） |

## Part 2 節構成の対応 / Section Structure

| ID | 日本語の見出し | English heading | JA ブロック数 | EN blocks |
| --- | --- | --- | --- | --- |
| S00 | S00 表題・著者・要旨 | S00 Title, Authors and Abstract | 2 | 2 |
| S01 | S01 序論と関連研究 | S01 Introduction and Related Work | 6 | 6 |
| S02 | S02 設計と実装 | S02 Design and Implementation | 10 | 10 |
| S03 | S03 AI支援による公開前監査、SIEVE、修正 | S03 AI-Assisted Pre-Release Audit, SIEVE and Fixes | 9 | 9 |
| S04 | S04 ベンチマークと一次測定 | S04 Benchmarks and Primary Measurements | 9 | 9 |
| S05 | S05 考察と限界 | S05 Discussion and Limitations | 6 | 6 |
| S06 | S06 生成AI利用の開示、再現可能性、利益相反 | S06 Generative-AI Disclosure, Reproducibility and Conflict of Interest | 8 | 8 |
| S07 | S07 結論 | S07 Conclusion | 2 | 2 |
| S08 | S08 参考文献 | S08 References | 3 | 3 |
| A | 付録A 主張・証憑対応表 | Appendix A Claims-Evidence Map | 2 | 2 |
| B | 付録B 合成テストベンチの生成仕様（クリーンルーム） | Appendix B Generation Specification of the Synthetic Test Bench (Clean-Room) | 5 | 5 |

## Part 3 主張ごとの対照 / Per-Claim Comparison

主張 70 件のうち、数値の不一致は 0 件である。数値列は、日本語の文に現れる数値（タグを除く）である。 / Of the 70 claims, 0 have a numerical mismatch. The numbers column lists the numbers (excluding tags) in the Japanese sentence.

| 主張 / Claim | 日本語正本 / Japanese | 英語副本 / English | 数値 / Numbers | 一致 / Check |
| --- | --- | --- | --- | --- |
| [C01] | 設計は4箱（`00_inbox`、`10_quarantine`、`20_clean`、`90_escalated`）の原子的な状態機械、決定論的な構造ゲート、および任意で有効にする小規模言語モデル（SLM）の第二段階からなる [C01]。 | The design consists of an atomic state machine with 4 boxes (`00_inbox`, `10_quarantine`, `20_clean` and `90_escalated`), deterministic structural gates, and an opt-in second stage that uses a small language model (SLM) [C01]. | 00 10 20 4 90 | OK |
| [C02] | 敵対的PDF 16種（18サブケース）に対する検出は、v0.3.1の5件からv0.3.2の18件になり、見逃し（FN）は13件から0件になった [C02]。 | On 16 adversarial PDF attack classes (18 subcases), detection rose from 5 in v0.3.1 to 18 in v0.3.2, and false negatives (FN) fell from 13 to 0 [C02]. | 0 0.3.1 0.3.2 13 16 18 18 5 | OK |
| [C03] | 良性対照5件の誤検出（FP）は0件であった [C03]。 | False positives (FP) on 5 benign controls were 0 [C03]. | 0 5 | OK |
| [C04] | 実PDF58件のうち48件が Exit 0、10件が非クリーンとなったが、真値（正解ラベル）を持たないため誤検出率は主張しない [C04]。 | Of 58 real PDFs, 48 returned Exit 0 and 10 were non-clean, but no ground-truth labels exist, so no false-positive rate is claimed [C04]. | 0 10 48 58 | OK |
| [C05] | 146標本のリプレイでは Exit 0 が128件、Exit 10 が8件、Exit 11 が4件、Exit 12 が4件、Exit 13 が2件で、クラッシュは0件、20_clean への早期露出違反は0件であった [C05]。 | The 146-specimen replay gave 128 Exit 0, 8 Exit 10, 4 Exit 11, 4 Exit 12 and 2 Exit 13, with 0 crashes and 0 early-exposure violations of 20_clean [C05]. | 0 0 0 10 11 12 128 13 146 2 20 4 4 8 | OK |
| [C06] | 受領証のブラインドログ検査では36件のプローブで漏洩は0件であった [C06]。 | The blind-log check of receipts found 0 leaks in 36 probes [C06]. | 0 36 | OK |
| [C07] | 公開前に、局所の `claude` CLI（Sonnet）による敵対的監査が24件の指摘を出し、21件を修正、3件を既知課題として封じ込めた [C07]。 | Before release, an adversarial audit with the local `claude` CLI (Sonnet) raised 24 findings, of which 21 were fixed and 3 were contained as known issues [C07]. | 21 24 3 | OK |
| [C08] | 独立検証（第2ラウンド）は3回の実施で最終判定が GO となった [C08]。 | An independent verification (round 2) reached a final GO after 3 passes [C08]. | 2 3 | OK |
| [C09] | 回帰テストは計90件が通過した [C09]。 | A total of 90 regression tests passed [C09]. | 90 | OK |
| [C10] | 既知課題は8件の GitHub Issue として記録した [C10]。 | The known issues are recorded as 8 GitHub Issues [C10]. | 8 | OK |
| [C11] | 一方、実務で受け取る外部ファイルは、PDF、OOXML（ZIP）、レガシーのOLE2（`.xls`）、CP932の配布ZIP、DXFなどのバイナリコンテナであり、テキスト抽出の前段で攻撃者が経路を選べる [C11]。 | External files received in practice, however, are binary containers such as PDF, OOXML (ZIP), legacy OLE2 (`.xls`), CP932 distribution ZIPs and DXF, and an attacker can choose the route before text extraction [C11]. | 2 932 | OK |
| [C12] | この種の攻撃は、外部の文書にLLMへの指示を埋め込む間接プロンプトインジェクションとして整理されている [C12][L05]。 | This kind of attack is organized as indirect prompt injection, in which instructions to the LLM are embedded in external documents [C12][L05]. | - | OK |
| [C13] | Llama Guard [L01] / 人とAIの会話の入出力の保護 / 会話テキストが対象。ファイルのバイト列は対象外 | Llama Guard [L01] / input-output safeguard for human-AI conversations / targets conversation text, not file bytes | - | OK |
| [C14] | Prompt Guard 2 [L02] / プロンプトインジェクションと脱獄の軽量分類 / テキスト分類。ファイル構造の検査は含まない | Prompt Guard 2 [L02] / lightweight classification of prompt injection and jailbreaks / text classification, no file-structure inspection | 2 | OK |
| [C15] | Granite Guardian [L03] / LLMのリスク検出 / テキスト／生成物のリスク検出。ファイルの前段検疫ではない | Granite Guardian [L03] / risk detection for LLMs / risk detection on text and outputs, not a pre-ingest file quarantine | - | OK |
| [C16] | ShieldGemma [L04] / Gemmaに基づくコンテンツ・モデレーション / コンテンツのモデレーション。ファイル構造は対象外 | ShieldGemma [L04] / content moderation based on Gemma / content moderation, file structure is out of scope | - | OK |
| [C17] | 各システムの性能は測定していない [C17]。 | The performance of these systems was not measured [C17]. | - | OK |
| [C18] | 本稿の測定値と結論は、これらの論文の数値に依存しない [C18]。 | The measurements and conclusions of this paper do not depend on the numbers in those papers [C18]. | - | OK |
| [C19] | これは二重ライセンスではなく、リポジトリのライセンスは AGPL-3.0 の単一である [C19]。 | This is not dual licensing; the repository has a single license, AGPL-3.0 [C19]. | 3.0 | OK |
| [C20] | 4つのディレクトリは同一のファイルシステム上に置き、遷移は `os.replace` による原子的な移動で行う [C20]。 | The 4 directories reside on the same file system and transitions use atomic moves with `os.replace` [C20]. | 4 | OK |
| [C21] | 複数の所見は、優先度 13 ≻ 11 ≻ 10 ≻ 12 ≻ 0 で単調に統合され、より重い判定を下げることはない [C21]。 | Multiple findings merge monotonically with priority 13 ≻ 11 ≻ 10 ≻ 12 ≻ 0, and a heavier verdict is never lowered [C21]. | 0 10 11 12 13 | OK |
| [C22] | 元のファイル名、ホストのパス、本文の断片は記録しない [C22]。 | Original file names, host paths and text fragments are not recorded [C22]. | - | OK |
| [C23] | 超過した場合は Exit 12 で閉じる [C23]。 | Exceeding a limit closes the case with Exit 12 [C23]. | 12 | OK |
| [C24] | Stage 2 は Llama-3.2-1B-Instruct の Q4_K_M 量子化重み（SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`）、公式プリアンブル、単一BOS、温度 0.0、5つの固定アンカー（v4d）、および `schemas/verdict_schema.json` による文法制約の復号に固定されている [C24]。 | Stage 2 is pinned to the Llama-3.2-1B-Instruct Q4_K_M quantized weights (SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`), the official preamble, a single BOS, temperature 0.0, 5 frozen anchors (v4d) and grammar-constrained decoding with `schemas/verdict_schema.json` [C24]. | 0 0 0.0 1 1 2 2 256 3.2 4 4 5 5 51 6 640 7 7 764087 8 83 83 85 9 9385611 97 | OK |
| [C25] | 処理順は M3（生コードの事前走査）、M2（コメント除去と難読化の平坦化）、SLM、M1（SLM後の単調な非降格ゲート）であり、この順序は変更されない [C25]。 | The processing order is M3 (pre-scan of raw code), M2 (comment stripping and flattening of obfuscation), the SLM, and M1 (a monotonic no-downgrade gate after the SLM), and this order is not changed [C25]. | 1 2 3 | OK |
| [C26] | 抽出器が読み切れない場合（64 K文字超、走査予算の枯渇、読めない `vbaProject.bin`、先頭チャンクの不正）は、判定せず Exit 11 のまま残す [C26]。 | If the extractor cannot read everything (more than 64 K characters, an exhausted scan budget, an unreadable `vbaProject.bin`, or a malformed first chunk), no verdict is made and the file stays at Exit 11 [C26]. | 11 64 | OK |
| [C27] | 実行中は200 msごとに利用者の復帰を確認し、アイドルが5.0秒未満になれば `terminate()` の後1.5秒待って `kill()` し、ジョブを原子的に再投入する [C27]。 | While running, it checks every 200 ms for the user's return; if the idle time falls below 5.0 seconds it calls `terminate()`, waits 1.5 seconds, calls `kill()`, and atomically re-queues the job [C27]. | 1.5 200 5.0 | OK |
| [C28] | 取り込み時、デーモンは分類したバイト列のスナップショットを自分の所有物として作り、解放の直前にSHA-256を再計算し、不一致は `90_escalated` に送る [C28]。 | On ingress, the daemon makes a daemon-owned snapshot of the classified bytes and recomputes the SHA-256 immediately before release; a mismatch is sent to `90_escalated` [C28]. | 256 90 | OK |
| [C29] | Stage 2 の待ち行列は256件で上限を設け、先取りの再試行は5回までとする [C29]。 | The Stage 2 queue is capped at 256 entries and preemption retries are limited to 5 [C29]. | 2 256 5 | OK |
| [C30] | 書き込み途中のファイルを避けるため、安定待ちの既定は1.0秒で、0から60秒の範囲で検証される [C30]。 | To avoid files that are still being written, the default stability wait is 1.0 seconds and is validated in the range 0 to 60 [C30]. | 0 1.0 60 | OK |
| [C31] | コマンドラインでは、引数の不正は終了コード2、Stage 2 エンジンが使えない場合は終了コード3、二重起動は終了コード4で拒否し、`--status` は読み取り専用である [C31]。 | On the command line, invalid arguments are rejected with exit code 2, an unavailable Stage 2 engine with exit code 3, and a second instance with exit code 4, and `--status` is read-only [C31]. | 2 2 3 4 | OK |
| [C32] | 重大度の内訳は High 5件、Medium 11件、Low 8件である [C32]。 | The severity breakdown is 5 High, 11 Medium and 8 Low [C32]. | 11 5 8 | OK |
| [C33] | 24件はすべて少なくとも一部は実在し、21件は修正し、3件（F-09、F-20、F-22）は既知課題として封じ込め、反論により却下したものは0件であった [C33]。 | All 24 were real at least in part; 21 were fixed, 3 (F-09, F-20 and F-22) were contained as known issues, and 0 were rejected by rebuttal [C33]. | 0 09 20 21 22 24 3 | OK |
| [C34] | 取り込み後の `PermissionError` で処理が宙に浮く問題と、BIFF8 形式の `.xls` のマクロシートの見逃しである [C34]。 | They are a case where a `PermissionError` after ingress stranded processing, and a missed macro sheet in BIFF8-format `.xls` [C34]. | 8 | OK |
| [C35] | 判定は3回で、1回目は Critical 0件・High 2件で NO-GO、2回目は High 1件で NO-GO、3回目は Critical 0件・High 0件で GO であった [C35]。 | There were 3 passes: pass 1 gave 0 Critical and 2 High (NO-GO), pass 2 gave 1 High (NO-GO), and pass 3 gave 0 Critical and 0 High (GO) [C35]. | 0 0 0 1 1 2 2 3 3 | OK |
| [C36] | テストとリプレイの結果は著者側のものである [C36]。 | The verifier read only static code and diffs and executed nothing; the test and replay results are the maintainer's [C36]. | - | OK |
| [C37] | 1回目の High 2件は、(H-1) 偽装された VBA プロジェクトが Stage 2 に入り、その本文を根拠にファイル全体が解放されうること、(H-2) 抽出器の網羅性（読めないモジュールや打ち切りを無視すること）であり、いずれも実在を確認して修正した [C37]。 | The 2 Highs of pass 1 were (H-1) a decoy VBA project that could enter Stage 2 so that the whole file was released on the strength of its text, and (H-2) extractor coverage (ignoring unreadable modules and truncation); both were confirmed and fixed [C37]. | 1 1 2 2 2 | OK |
| [C38] | 当該判定書は、この修正より前のものである [C38]。 | The verdict predates that fix [C38]. | - | OK |
| [C39] | 修正前のコミット（HEAD）と修正後の作業ツリーで146標本をリプレイしたところ、標本ごとの結果は同一であった [C39]。 | Replaying the 146 specimens on the pre-fix commit (HEAD) and on the post-fix working tree gave identical per-specimen results [C39]. | 146 | OK |
| [C40] | すべて実行経路はフェイルクローズである [C40]。 | All execution paths fail closed [C40]. | - | OK |
| [C41] | 合成の敵対的PDFは16種（18サブケース）で、v0.3.1では5件を検出して13件を見逃し、v0.3.2では18件すべてを検出して見逃しは0件であった [C41]。 | The synthetic adversarial PDFs comprise 16 classes (18 subcases); v0.3.1 detected 5 and missed 13, and v0.3.2 detected all 18 with 0 misses [C41]. | 0 0.3.1 0.3.2 13 16 18 18 5 | OK |
| [C42] | 良性対照5件は、すべて Exit 0 で通過した（誤検出0件）[C42]。 | All 5 benign controls passed with Exit 0 (0 false positives) [C42]. | 0 0 5 | OK |
| [C43] | 実PDF58件の終了コード分布は、v0.3.1が Exit 0 の50件、Exit 10 の5件、Exit 11 の2件、Exit 12 の1件、v0.3.2が Exit 0 の48件、Exit 10 の5件、Exit 11 の4件、Exit 12 の1件であった [C43]。 | The exit-code distribution over the 58 real PDFs was, for v0.3.1, 50 Exit 0, 5 Exit 10, 2 Exit 11 and 1 Exit 12, and for v0.3.2, 48 Exit 0, 5 Exit 10, 4 Exit 11 and 1 Exit 12 [C43]. | 0 0 0.3.1 0.3.2 1 1 10 10 11 11 12 12 2 4 48 5 5 50 58 | OK |
| [C44] | 公開前の作業ツリーで146標本を再測定した結果は、Exit 0 が128件、Exit 10 が8件、Exit 11 が4件、Exit 12 が4件、Exit 13 が2件で、クラッシュは0件、20_clean への早期露出違反は0件であった [C44]。 | Re-measuring the 146 specimens on the pre-release working tree gave 128 Exit 0, 8 Exit 10, 4 Exit 11, 4 Exit 12 and 2 Exit 13, with 0 crashes and 0 early-exposure violations of 20_clean [C44]. | 0 0 0 10 11 12 128 13 146 2 20 4 4 8 | OK |
| [C45] | 合計の処理時間は99116.58 ms（HEAD は91573.59 ms）で、1000 msを超える遅延は29件（HEAD は29件）であった [C45]。 | The total processing time was 99116.58 ms (HEAD: 91573.59 ms) and the number of delays above 1000 ms was 29 (HEAD: 29) [C45]. | 1000 29 29 91573.59 99116.58 | OK |
| [C46] | いずれの構成も、v4d の等価性は6件中6件で一致し、無言の通過は0件であった [C46]。 | Every configuration matched the v4d equivalence in 6 of 6 cases with 0 silent passes [C46]. | 0 4 6 6 | OK |
| [C47] | CPU_FULL_BASELINE / 8 / 10482.5 / 86.51 / 100.0 | CPU_FULL_BASELINE / 8 / 10482.5 / 86.51 / 100.0 | 100.0 10482.5 8 86.51 | OK |
| [C48] | CPU_POLITE_THROTTLED / 2 / 19741.0 / 55.69 / 94.53 | CPU_POLITE_THROTTLED / 2 / 19741.0 / 55.69 / 94.53 | 19741.0 2 55.69 94.53 | OK |
| [C49] | CPU_POLITE_BASELINE / 2 / 15737.0 / 32.91 / 71.2 | CPU_POLITE_BASELINE / 2 / 15737.0 / 32.91 / 71.2 | 15737.0 2 32.91 71.2 | OK |
| [C50] | IGPU_FULL_OFFLOAD / 2 / 25562.0 / 14.47 / 50.0 | IGPU_FULL_OFFLOAD / 2 / 25562.0 / 14.47 / 50.0 | 14.47 2 25562.0 50.0 | OK |
| [C51] | IGPU_HYBRID_OFFLOAD / 2 / 25265.5 / 21.45 / 78.12 | IGPU_HYBRID_OFFLOAD / 2 / 25265.5 / 21.45 / 78.12 | 2 21.45 25265.5 78.12 | OK |
| [C52] | Vulkan 版の llama.cpp はビルド b13077（アセット `llama-b13077-bin-win-vulkan-x64.zip`、38722530 バイト、SHA-256 `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee`）、CPU 版はビルド 13045 を用いた [C52]。 | The Vulkan llama.cpp was build b13077 (asset `llama-b13077-bin-win-vulkan-x64.zip`, 38722530 bytes, SHA-256 `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee`) and the CPU build was 13045 [C52]. | 0 068 1 13045 13077 13077 169078 171666 256 3 38722530 4 4790 52 6 6078386 64 7 8 91 9990 | OK |
| [C53] | (A) 即時通過は33.4 ms、(B) 決定論的な隔離は44.0 ms で早期露出は0件、(C) iGPUでの Stage 2 は、利用者の復帰から2204.6 ms で中断され、ゾンビプロセスは0件、再開後の完了までは28879.0 ms であった [C53]。 | (A) Immediate pass took 33.4 ms; (B) deterministic quarantine took 44.0 ms with 0 early exposures; (C) Stage 2 on the iGPU was preempted 2204.6 ms after the user returned, left 0 zombie processes, and completed 28879.0 ms after resumption [C53]. | 0 0 2 2204.6 28879.0 33.4 44.0 | OK |
| [C54] | 受領証5件と7種のカナリアに対し、漏洩は0件であった [C54]。 | Against 5 receipts and 7 canaries, 0 leaks were found [C54]. | 0 5 7 | OK |
| [C55] | 回帰テストは12ファイルで計90件であり、すべて通過した [C55]。 | The regression tests total 90 in 12 files and all passed [C55]. | 12 90 | OK |
| [C56] | このうち公開前の修正に対応するのは、`tests/test_sonnet_pre_public_fixes.py` の20件と、`tests/test_sieve_round2_independent.py` の24件である [C56]。 | Of these, those corresponding to the pre-release fixes are the 20 in `tests/test_sonnet_pre_public_fixes.py` and the 24 in `tests/test_sieve_round2_independent.py` [C56]. | 2 20 24 | OK |
| [C57] | 実PDF 58件の非クリーン10件に真値はなく、本稿はこれを検出率や誤検出率として扱わない [C57]。 | The 10 non-clean cases among the 58 real PDFs have no ground truth, and this paper does not treat them as a detection rate or a false-positive rate [C57]. | 10 58 | OK |
| [C58] | iGPU は、この機器（Intel UHD Graphics 620）では壁時計時間の点で CPU に勝たなかった（中央値は iGPU 全オフロードが25562.0 ms、CPU の穏当な設定が15737.0 ms）が、システムCPU使用率の平均は14.47 %と32.91 %で、iGPU のほうが低い [C58]。 | On this machine (Intel UHD Graphics 620), the iGPU did not beat the CPU in wall-clock time (the median is 25562.0 ms for full iGPU offload and 15737.0 ms for the polite CPU profile), whereas the mean system CPU usage is 14.47 % and 32.91 %, lower for the iGPU [C58]. | 14.47 15737.0 25562.0 32.91 620 | OK |
| [C59] | 第三者は、同種の文書を自分で集めて再測定する必要がある [C59]。 | The evaluation corpora are third-party documents and are not redistributed; a third party must collect comparable documents and re-measure [C59]. | - | OK |
| [C60] | v0.3.2 の報告書は146標本で Exit 12 を1件としているが、今回の再測定は4件であり、増えた3件はいずれも `PDF_STREAM_TRUNCATED` を含む [C60]。 | The v0.3.2 report records 1 Exit 12 among the 146 specimens, whereas this re-measurement gives 4, and the 3 additional cases all carry `PDF_STREAM_TRUNCATED` [C60]. | 0.3.2 1 12 146 3 4 | OK |
| [C61] | 上の7項目は、8件のIssueを主題ごとにまとめたものである [C61]。 | The 7 items above group the 8 Issues by topic [C61]. | 7 8 | OK |
| [C62] | 著者（大津岳広）は、本稿の内容、およびAIが作成した部分の採否と改訂のすべてに責任を負う [C62]。 | The author (Takehiro Otsu) is responsible for the content of this paper and for accepting and revising everything the AI produced [C62]. | - | OK |
| [C63] | Anthropic Claude Sonnet 5.5（Claude Code） / 公開前監査の指摘の検証と修正、テストの作成、報告書と本稿の下書き、数値と証憑の照合 | Anthropic Claude Sonnet 5.5 (Claude Code) / verification and fixing of audit findings, writing of tests, drafting of reports and of this paper, cross-checking of numbers and evidence | 5.5 | OK |
| [C64] | Anthropic Claude Sonnet（局所の `claude` CLI、`--model sonnet`） / 公開前の敵対的監査（第1ラウンド）と独立検証（第2ラウンド） | Anthropic Claude Sonnet (local `claude` CLI, `--model sonnet`) / adversarial pre-release audit (round 1) and independent verification (round 2) | 1 2 | OK |
| [C65] | Antigravity のエージェント / リポジトリの実装・測定の作業指示書に基づく作業（v0.3系列） | Antigravity agents / work under written task orders for implementation and measurement of the repository (v0.3 line) | 0.3 | OK |
| [C66] | これらはAIには実行させない運用とした [C66]。 | The workflow was set so that the AI does not execute them [C66]. | - | OK |
| [C67] | 最終のコミットは、著者が公開時に確定する [C67]。 | The final commit will be fixed by the author at release [C67]. | - | OK |
| [C68] | ライセンスは GNU AGPL-3.0 である [C68]。 | The license is GNU AGPL-3.0 [C68]. | 3.0 | OK |
| [C69] | 評価コーパスの保管場所は `G:\マイドライブ\BanDog_Corpus_Archive` で、Git の管理外にある [C69]。 | The evaluation corpus is stored at `G:\マイドライブ\BanDog_Corpus_Archive`, outside Git control [C69]. | - | OK |
| [C70] | これらは、この作業ツリーの内容に対する値であり、公開時のコミットで再確認が必要である [C70]。 | They are values for the content of this working tree and must be re-verified at the release commit [C70]. | - | OK |
