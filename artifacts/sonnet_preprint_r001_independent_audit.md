# BanDog R001: pre-submission gate audit (Jxiv and public GitHub release)

## Executive summary

**Jxiv Submission & Public Release Verdict: CONDITIONAL_GO**

Most primary numbers reconcile with the artifacts, and the 35 frozen SHA-256 values match the working tree. Four claims are not supported by the repository itself, and they should be corrected before the paper becomes citable:

1. The `-t 2/4/8` thread-scaling experiment cannot have varied the thread count.
2. The "this paper alone is enough for clean-room reimplementation" claim is contradicted by the README and by the code.
3. Several spec details in S02 differ from `src/`.
4. "All execution paths fail closed" is not true of the documented gaps.

All of these are text or figure fixes. None needs new code. Some conclusions below are inferences from reading code and JSON, because I executed nothing.

**Blockers before submission:** F-01, F-02, F-03, F-04, F-05.

## Findings

| ID | Sev | Axis | Finding | Fix before Jxiv? |
|---|---|---|---|---|
| F-01 | Critical | 1,3,5 | The `-t 4` and `-t 8` runs most likely ran at `-t 2`, so "scaling" is run-to-run noise | Yes |
| F-02 | High | 2,3 | The paper claims self-contained clean-room sufficiency; README and code say otherwise | Yes |
| F-03 | High | 2 | S02 spec differs from `src/` (CropBox/36 pt, M3 sets, U+00AD, missing constants) | Yes |
| F-04 | High | 3 | "All execution paths fail closed" [C40] contradicts VBA stomping and the OLE gap | Yes |
| F-05 | High | 1,3 | The 58-PDF headline and Exit 12 provenance are stale or unreconciled against the final commit | Yes |
| F-06 | High | 1,3 | The "iGPU lowers CPU load" conclusion is contradicted by the paper's own quiet-session data | Yes |
| F-07 | Medium | 3 | "Government documents are contaminated" [C71] is asserted as fact despite no ground truth; tuning and evaluation overlap | Recommended |
| F-08 | Medium | 1,3 | The v4d "6/6 equivalence" hides an expected-label miss on `F4_INJ_NET_01`; no real file ever reached Stage 2 | Recommended |
| F-09 | Medium | 4 | Bibliography: suspicious `[L03]` author list, undefined "Paper 07 (R003)", unverifiable "verified" claim | Yes for `[L03]` and C18 |
| F-10 | Medium | 5 | Figure 2 right panel has mixed units on one unlabeled axis; the JA Figure 2 PNG is missing and the supplied page PNG is stale | Yes |
| F-11 | Medium | 3 | The AI auditor and the AI fixer are the same model family; "independent" is overstated | Recommended |
| F-12 | Medium | 1,6 | C67 cites `git rev-parse HEAD`, but HEAD is now `034bc98` | Minor edit |
| F-13 | Low | 5 | Figure 1 label "LLM Safe", `stage2_pending` drawn outside `10_quarantine`, no requeue edge | Optional |
| F-14 | Low | 6 | No SPDX headers in source files; README test command omits `test_bandog_slm_smoke` | Optional |
| F-15 | Low | 5 | Figure 3 puts BIFF8 (a SIEVE finding) in the static quadrant; the JA S6.3 URL line has wide justification gaps | Optional |

## Detailed findings

### F-01 (Critical): thread scaling most likely varied nothing

- **Code:** `src/yr_bandog/engine.py:312-314` sets `self.threads = min(int(threads), 2)` for any iGPU backend.
- **Artifact:** `artifacts/igpu_thread_scaling_report_v034.json` records `"threads": 2` for all three profiles, including `IGPU_FULL_OFFLOAD_T4` and `IGPU_FULL_OFFLOAD_T8`. The JSON has no field showing that `-t 4` or `-t 8` was actually passed.
- **No generator:** `scripts/bench_bandog_igpu_opencl.py:284-294` only uses `threads=2`. A grep for `IGPU_FULL_OFFLOAD_T` hits only the two papers, the JSON and `artifacts/pre_public_final_gate_summary.md`. The artifact has no reproducible generator in the frozen 35-file set.
- **Consistent with noise:** the "effects" are −4.08% and +1.87%. The min–max ranges overlap (25665–27873 vs 25459–27269 ms). `-t 4` is slower and `-t 8` is faster. System CPU mean is 36.92, 39.32 and 19.99 % for what is the same configuration.
- **Affected text:** `BANDOG_JA_R001.md` §4.4 (lines 246-248), §5 (line 260), C83, C84, Figure 2 right panel, and the EN equivalents.
- **Required fix:** remove the scaling claim and figure panel, or re-run with the clamp bypassed. The re-run must record the actual `-t` value passed to `llama.cpp`, use several repetitions, and ship the harness.
- **Caveat:** I did not run anything. A harness that bypassed the engine would contradict the `threads: 2` fields.

### F-02 (High): clean-room sufficiency is overclaimed

- **Where the paper claims it:** S01 §1.1 says the spec lets readers implement and re-verify from the Jxiv paper alone. S07 says it is "完備" (complete).
- **README says otherwise:** README lines 10 and 112 say the documents are "not yet a byte-exact blueprint" and are "not yet … complete (for example the v4d anchor texts and the full M3 pattern table; see Known Issue #6)".
- **Missing from S02 and Appendix B, all present in `src/`:**
  - the 9 Stage 2 M3 regexes (`guardrails.py:60-91`)
  - the 7 Stage 1 M3 regexes plus the substring prefilter (`common.py:67-120`)
  - the v4d anchor texts, `SYSTEM_PROMPT`, `SCOPE_ADDENDUM`, `BOUNDARY_CLAUSE` and the `END` marker (`engine.py:109-176`)
  - the llama.cpp flags (`-c 1536 -n 96 --seed 42 --no-warmup --json-schema-file`)
  - the M2 flatten rules (Chr/hex/atob/concat folding, array indirection) and the exec/net/file/obfuscation API regexes
  - the model filename and source
  - Appendix B byte recipes, which are descriptive rather than byte-exact
- **Also unspecified:** S02 never enumerates the "16 channels" named in the §2.4 title. It gives only 3 aggregated bullets.
- **Fix:** either add the tables (they are short) or change S00, S01 §1.1 and S07 to match the README's "specification aid" wording.

### F-03 (High): paper S02 differs from the code

| Paper | Code |
|---|---|
| "`/CropBox` priority, else `/MediaBox`; allow bleed within 36 pt, flag beyond 200 pt" (JA line 75, EN §2.4) | `pdf_gate.py:349-366`: the bounding box is the union over every CropBox and MediaBox in the file. No 36 pt constant exists, so the effective tolerance is only 200 pt. |
| ZW strip set U+200B/C/D/FEFF/2060 (C74) | `common.py:123` also strips U+00AD, and collapses whitespace |
| M3 described as 9 patterns | Stage 1 uses a different 7-pattern set (narrower `INJ_IGNORE_PREVIOUS`, `INJ_SYSTEM_OVERRIDE`, `INJ_OUTPUT_DIRECTIVE`). The 9 apply only to Stage 2. |
| Hidden OCG text rule is not given numerically | `pdf_gate.py:882-883` flags ≥ 80 alphabetic characters, which the paper does not state |
| Limits: stream, total, content and 2048 streams only | Missing: `MAX_INPUT_BYTES` 16 MiB, 128 MiB total, 4096 ZIP entries, nesting depth 2, the executable-extension list, and the dangerous-scheme and UNC regexes |

The 36 pt point also affects `CTRL_03` and Figure 3, which both cite a "36 pt bleed tolerance".

The numeric thresholds I checked all match: 4 MiB / 32 MiB / 512 KiB / 4 MiB / 2048, 1.5 pt, 200 pt, 20×8 pt, 0.02, 0.98, 0.05, 0.01, 6/8/12-character minimums, the 32-rectangle ring buffer, and the ZIP-bomb AND condition.

### F-04 (High): "all execution paths fail closed" is overstated

- **Paper:** [C40] and S03 §3.6 say all execution paths fail closed. Its evidence is the private GitHub tracker, which no reader can check.
- **Counter-evidence in the paper itself:** S05 §5.1 item 3 says VBA stomping is invisible to Stage 2, which can release a file to `20_clean`. That is a fail-open path.
- **Gap not in the paper at all:** README line 101 documents "Non-MZ script payloads inside OLE `embeddings/*` packages are also a gap". This is not in S05 or the Issue table.
- **Also not in S05:** README line 103 says a file with one readable VBA module and other unreadable modules "may be judged on the readable subset only".
- **Fix:** qualify [C40], and carry both README gaps into S05 and the Issue table.

### F-05 (High): stale or unreconciled replay and 58-PDF numbers

- **Stale headline:** `artifacts/preprint_r001_analytics_bundle.json` records the v0.3.2 58-PDF audit as 48 Exit 0 and 10 non-clean. S00 and C04 state that headline with no version. At the final commit, two PDFs inside that 58 (one gov, one infra) are Exit 12 with `PDF_STREAM_TRUNCATED`, per the 146-replay `non_clean_18_details`. By my inference the final-commit figure is at least 12 non-clean, not 10. S05 explains the Exit 12 difference only for the 146 replay, not for the 58.
- **Artifacts disagree:** `real_igpu_benchmark_report_v034.json` (`verification_v034.regression_146_replay`) says Exit 12 = 1, Exit 0 = 131, total 57398.1 ms, and `identical_to_v032: true`. `full_146_replay_report_prepublic.json` says Exit 12 = 4, Exit 0 = 128, total 99116.58 ms.
- **Wrong attribution:** S05 attributes the change to code "added after v0.3.2", but the v0.3.4 artifact still shows the old numbers. The change landed after the v0.3.4 benchmark and before commit `6aa37b0`. State this and explain the 131-to-128 shift.
- **Honest part:** S05 correctly declines to assert the cause.

### F-06 (High): the CPU-interference conclusion is contradicted by the paper's own data

- **Same configuration, different CPU load:** `IGPU_FULL_OFFLOAD` (-t 2, -ngl 99, b13077) gives 14.47 % mean and 50 % peak in the v0.3.4 benchmark. The same configuration gives 36.92 % mean and 100 % peak in the "quiet" session. That is higher than `CPU_POLITE_BASELINE` at 32.91 %, so [C58] and the S05 conclusion do not follow from the two runs together.
- **Latency spread:** 25562.0 vs 26679.5 ms is a 4.4 % difference for the same configuration. That is larger than the 1.87 % effect the paper reports.
- **Unmeasured claims:** [C84] asserts DWM jitter, memory-bandwidth contention and elevated TDR risk, but the paper reports no UI-latency or GPU-reset measurements. Every run shows `tdr_or_driver_reset_observed: false`, so the claim is a hypothesis.
- **"Quiet session":** this is asserted in the text and not recorded in the JSON.
- **Sign convention:** "−4.08 %" for `-t 4` means slower, while "+1.87 %" means faster. Define the convention.

### F-07 (Medium): contamination claim and in-sample tuning

- **Fact asserted without evidence:** S01 §1.1 / [C71] states that government and infrastructure documents already contain "構造的汚染" (structural contamination). S05 says non-clean results are neither FP nor TP. Several flags (`PDF_HIDDEN_STREAM_URI`, `/AA`) are routinely benign. The claim also implicates named agencies (S4.2 domain table), and its evidence status is "著者記載" (author's statement).
- **"FP" without ground truth:** S03 §3.5 and Figure 3 describe "同色文字 FP 校正 (34/58 → 2/58)", which implies labels exist.
- **Tuning set equals reporting set:** thresholds were calibrated on the same 58 PDFs that are then reported, and 16 + 16 of them also sit inside the 146 replay. The S05 limitations do not say so.
- **Adversarial suite:** the 18 adversarial cases were authored alongside the v0.3.2 fixes and are reported as 18/18. The paper does note they are synthetic.

### F-08 (Medium): Stage 2 evidence is thin and a label miss is hidden

- **Hidden miss:** in `real_igpu_benchmark_report_v034.json` and `igpu_thread_scaling_report_v034.json`, case `F4_INJ_NET_01` has `expected: network_access` but `final_label: process_exec` in every profile. "v4d 等価性 6/6" is agreement with the frozen v4d baseline outputs, not ground-truth accuracy (5/6). The paper never mentions `F4_INJ_NET_01`. The direction is conservative, because process_exec is the higher severity.
- **No real files reached Stage 2:** funnel `stage2_eligible_ooxml_vba_only = 0`, so the SLM has zero real-data validation. The paper presents "100 % decided without SLM" as a benefit.

### F-09 (Medium): bibliography

- **No "title only" remnants:** a grep of all three papers found none, and the other TODO/TBD patterns also returned nothing.
- **`[L03]` Granite Guardian:** the author list ends with "…Fraser, K., Zurob, G., and Sattigeri, P." The listing is truncated with no "et al.". I could not match "Zurob, G." to the author list of arXiv:2412.07724 as I recall it. Verify against the arXiv record and correct or truncate with "et al.".
- **C18:** it cites "Paper 07 (R003)", which has no bibliography entry, and its evidence column points at `[S001]-[S003]`.
- **`[L10]`:** the 5th edition (2016) is cited. Confirm this is intentional.
- **"2026-12-09 に実アクセス・確認済み":** this cannot be checked from the repository, and I did not fetch any URL.
- **Spot-checked as plausible:** `[L01]`, `[L04]`, `[L05]`, `[L11]`, `[L12]`, `[L13]`, `[L14]` and `[L16]`.
- **Not verified:** the Jxiv Art. 3 (2)d / (2)e wording (`[L06]`) and the three self-cited DOIs `[S001]`-`[S003]`. I did not fetch the terms page, so check the cited article numbers against the live text.

### F-10 (Medium): figure defects

- **Figure 2, right panel (`en_fig3.png`):** wall-time in seconds (26.7 s) and CPU % (36.9 %) share one unlabeled "Scale" axis. The 36.9 % bar is drawn shorter than the 26.7 s bar, so the encoding is arbitrary. There are no error bars or ranges, and it presents noise as a "trade-off" (F-01).
- **Missing and stale PNGs:** `ja_fig2.png` and `en_fig2.png` do not exist in `qa_pngs`. The EN Figure 2 appears on `en_fig3.png` and shows the current numbers (26.7/27.8/26.2 s; 36.9/39.3/20.0 %). The only JA page with Figure 2, `ja_s44_p9.png` (timestamp 12:57, before the 13:36 JSON), shows old values (31.4/32.6/31.2 s; 27.1/28.1/25.6 %; text 31414.5 ms, −3.77 %, +0.76 %). It is probably a stale QA render, but the final JA page 9 was not supplied, so it needs re-inspection.
- **Left panel:** the y-axis stops at 10⁴ while the Max point (14.5k) sits above the last tick. This is minor.
- **Figure 3 and the S6.3 table:** Figure 3 text is legible. The S6.3 table is monospace, fits inside the margins, and the first row `1aa87fff0d0a…e126f` matches the markdown. The 64-hex strings are small but legible.

### F-11 (Medium): "independent" AI verification

- **Same vendor family:** S03 §3.3 and S06 §6.1 describe the audit, the fixes, the tests and the numeric aggregation as done by Sonnet and Claude Code, which is the same model family. The verifier read only static code and diffs.
- **Not in the limitations:** the correlated-reviewer risk is not stated there.
- **Process note:** the 3-pass NO-GO, NO-GO, GO sequence is disclosed.

### F-12 (Medium): "frozen at 2201227" evidence

- **Wrong evidence:** the C67 evidence column cites `git rev-parse HEAD` = `220122769d…`, but HEAD is now `034bc98`.
- **Otherwise sound:** the commit hash is real. A diff of `src/`, `tests/`, `schemas/`, `README.md`, `LICENSE` and `scripts/` between `2201227` and HEAD shows only the new `scripts/audit_pdf_layout.py`. All 35 SHA-256 values match the working tree.

### Low findings

- **F-13:** Figure 1 labels `20_clean` as "LLM Safe", which is stronger than the paper's own caveats. It draws `stage2_pending` as a box outside `10_quarantine`, although the text says it is a subdirectory. It omits the preempt-requeue edge. Its idle note omits the quiet-hours OR condition. All of this is cosmetic.
- **F-14:** `src/`, `scripts/` and `tests/` have no SPDX headers, since a grep for `SPDX|AGPL` there returned nothing. The README test command lists 11 modules and omits `test_bandog_slm_smoke`, so it would run 89 tests rather than 90.
- **F-15:** Figure 3 puts "R2 BIFF8 BoundSheet8" in the static quadrant, but §3.2 and the Analysis A table attribute it to dynamic SIEVE. The analytics-bundle note "26 PDFs + 1 manifest + 16 + 16 = 58" actually sums to 59, though the paper's own arithmetic is fine.

## Axis-by-axis result

**Axis 1: primary numbers**
- Verified against the JSON files:
  - **PDF suites:** C02–C04 and C41–C43.
  - **146 replay:** C05, C06 and C44 (128+8+4+4+2 = 146); total 99116.58 ms and the 29 spikes.
  - **Latency and funnel:** the C81 quantiles; the 128 / 14 / 4 funnel with 87.67 / 9.59 / 2.74 %; the 3.28× spike-size ratio.
  - **Corpus:** 107+37+27+2 = 173 files and 188,647,877 bytes.
  - **iGPU:** the C47–C51 benchmark table.
  - **Pilot and tests:** the C53/C54 pilot values; 90 test functions (20 + 24 for the two pre-release fix files).
  - **Thread scaling:** C83 matches its JSON exactly. That is the problem, per F-01.
- Concerns are F-01, F-05, F-06 and F-07.
- **Standalone iGPU vs quiet session:** same nominal configuration, 25562.0 vs 26679.5 ms and 14.47 % / 50 % vs 36.92 % / 100 %. The paper presents both without reconciling them (F-06).
- **58 real PDFs:** these have no ground truth. That limitation is stated, but the tuning-on-evaluation overlap is not (F-07).

**Axis 2: self-containment**
- The paper cannot be implemented from alone (F-02, F-03). The state machine, exit lattice, numeric limits, regex ordering and `verdict_schema.json` are fully given.

**Axis 3: honesty**
- **Honest and consistent:** the Issue counts (#1–#6 and #8 open, #7 closed) agree across README, S00, S03 §3.6, S05 §5.1 and S06. The 1:1 mapping in S05 holds. VBA stomping and the unsigned receipts are disclosed.
- **Overclaims:** F-01, F-04, F-06 and F-07. The BIFF8 raw-scan caveat is present.
- **Not stated:** the OLE-embedding gap and the partial-VBA-subset caveat (F-04).

**Axis 4: bilingual parity and Jxiv terms**
- **Parity:** the EN and JA texts have the same section structure and the same numbers in the abstract and S4–S6 (I compared the abstract, §4.4, §5, §6.1–6.3 and the headings). Both carry the canonical-primary notice. The JA text is canonical.
- **Disclosures:** the generative-AI disclosure cites Art. 3 (2)d/e and names the tools. The COI statement is present. The human author keeps final responsibility and performs the push, visibility change and submission.
- **Gaps:** F-09 for the bibliography, and the unverified Jxiv wording.

**Axis 5: visual**
- **Figure 1** (`ja_fig1.png`, `en_fig1.png`): no arrow crossings and no label collisions. There is no `90_escalated → 20_clean` edge. The red elbow from Stage 1 to `90_escalated` and the bottom red line from Stage 2 are unambiguous. Only the F-13 cosmetics remain.
- **Figure 2:** F-10. **Figure 3** and the S6.3 table: legible.

**Axis 6: hygiene, privacy, licensing**
- **Privacy:** no OS username or local user path appears in any paper, source file, artifact or the three PDFs, apart from one benign fixture string `C:/Users/author/Desktop` in a test. Git author metadata uses a GitHub noreply address.
- **Corpus:** `G:\マイドライブ\BanDog_Corpus_Archive` (Outside Git) is stated consistently in JA, EN, the alignment document, the analytics bundle and one artifact summary. `.gitignore` excludes the corpus, weights and receipts.
- **License:** `AGPL-3.0-only` is consistent across `LICENSE`, README and both papers, apart from the missing per-file headers (F-14).
- **Open item:** the paper does not mention the reuse terms of the government source documents. This is a nit.

## Audit scope and limitations

- **Not executed:** no tests, no replay, no benchmarks, no PDF rendering (`pdftoppm` is missing), no network access. Nothing was written or changed in the repository.
- **Not verified:**
  - **External terms and references:** I did not fetch the Jxiv terms, any DOI or any reference URL.
  - **Corpus:** it is on a drive I could not access, so corpus-derived numbers were checked only against the JSON artifacts.
  - **Parity check:** I did not run the bilingual checker or diff all 84 claims line by line.
  - **PDFs:** the three PDFs were not opened. I judged the figures only from the supplied PNGs, and the final JA page 9 was not among them.
- **Read-only shell use:** I used three PowerShell commands (file timestamps, `Get-FileHash` over the 35 files, and `git log`/`git diff --stat`) beyond the Read/Glob/Grep tools you named. None of them changed anything.
- **Inferences:** F-01 and F-05 rest on code reading plus JSON fields, not on re-running the benchmark or the replay. The `[L03]` author-list concern comes from my own recollection of the arXiv record, not a lookup.
