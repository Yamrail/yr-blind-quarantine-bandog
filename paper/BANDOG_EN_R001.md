# BanDog: Design, Pre-Release AI Audit and Measurement of a Blind Quarantine Daemon Placed Before LLM Ingestion of Untrusted Files

**Author:** Takehiro Otsu  
**Contact:** otu.takehiro@gmail.com  
**Affiliation:** Independent Researcher and Engineer (Japan), YamRail Project  
**ORCID:** 0009-0001-8888-6277  
**Date:** 2026-12-09 JST  
**Document ID:** BANDOG_EN_R001 (secondary English copy)

> Canonical Primary Text Notice: The Japanese version is the canonical primary text of this paper. This English version is a secondary translation prepared for international readability. In the event of any discrepancy in interpretation, the Japanese primary text shall prevail.

## S00 Title, Authors and Abstract

**Abstract.** This paper reports the design, implementation, pre-release audit and measurements of BanDog, a blind quarantine daemon that handles untrusted external files (PDF, Office, archive ZIP and DXF) before they reach an LLM. The design consists of an atomic state machine with 4 boxes (`00_inbox`, `10_quarantine`, `20_clean` and `90_escalated`), deterministic structural gates, and an opt-in second stage that uses a small language model (SLM) [C01]. On 16 adversarial PDF attack classes (18 subcases), detection rose from 5 in v0.3.1 to 18 in v0.3.2, and false negatives (FN) fell from 13 to 0 [C02]. False positives (FP) on 5 benign controls were 0 [C03]. Of 58 real PDFs, 48 returned Exit 0 and 10 were non-clean, but no ground-truth labels exist, so no false-positive rate is claimed [C04]. The 146-specimen replay gave 128 Exit 0, 8 Exit 10, 4 Exit 11, 4 Exit 12 and 2 Exit 13, with 0 crashes and 0 early-exposure violations of 20_clean [C05]. The blind-log check of receipts found 0 leaks in 36 probes [C06]. Before release, an adversarial audit with the local `claude` CLI (Sonnet) raised 24 findings, of which 21 were fixed and 3 were contained as known issues [C07]. An independent verification (round 2) reached a final GO after 3 passes [C08]. A total of 90 regression tests passed [C09]. The known issues are recorded as 8 GitHub Issues [C10].

**Keywords.** prompt injection, file quarantine, PDF, fail-closed, blind logging, small language model, reproducibility

## S01 Introduction and Related Work

### 1.1 The Structural Quarantine Gap

Most LLM safety mechanisms are classifiers that take text as input. External files received in practice, however, are binary containers such as PDF, OOXML (ZIP), legacy OLE2 (`.xls`), CP932 distribution ZIPs and DXF, and an attacker can choose the route before text extraction [C11]. Examples include splitting across PDF `TJ` arrays, octal escapes, UTF-16BE BOMs, multi-stage filters, hidden regions created by incremental updates, white-on-white text, tiny fonts, off-page coordinates and zero alpha. These look harmless to a human reviewer while the directive reaches only the downstream extractor.

This kind of attack is organized as indirect prompt injection, in which instructions to the LLM are embedded in external documents [C12][L05]. This paper addresses a deterministic quarantine placed in front of that entry point.

### 1.2 Positioning against Related Work

| Tool | Subject indicated by the published title | Difference from this paper | Claim |
| --- | --- | --- | --- |
| Llama Guard [L01] | input-output safeguard for human-AI conversations | targets conversation text, not file bytes | [C13] |
| Prompt Guard 2 [L02] | lightweight classification of prompt injection and jailbreaks | text classification, no file-structure inspection | [C14] |
| Granite Guardian [L03] | risk detection for LLMs | risk detection on text and outputs, not a pre-ingest file quarantine | [C15] |
| ShieldGemma [L04] | content moderation based on Gemma | content moderation, file structure is out of scope | [C16] |

The table above contrasts the subject that each publication's title indicates with the subject of this paper (file structure and bytes); it is not a performance comparison. The performance of these systems was not measured [C17].

### 1.3 Independence from the Author's Earlier Papers

The author has published 3 papers on other subjects: verification of intent and evidence continuity [S001], Evaluation Environment Audit (EEA) [S002] and the deterministic benchmark "Ban'ei" [S003]. The measurements and conclusions of this paper do not depend on the numbers in those papers [C18].

### 1.4 Dual-Track Adoption Policy

The repository README describes two adoption paths: an in-house (clean-room) reimplementation from the specification, and use of the GNU AGPL-3.0 reference implementation. This is not dual licensing; the repository has a single license, AGPL-3.0 [C19].

## S02 Design and Implementation

### 2.1 Threat Model

The attacker is assumed to be a compromised or adversarial sender who can place an untrusted file in `00_inbox/`. The goals are: (a) command execution or outbound access through macros, DDE, external relationships or active PDF tokens, (b) injection of hidden instructions into a downstream LLM, (c) stopping the daemon with broken or encrypted ZIPs, Zip Bombs or ReDoS, and (d) leaking file names or contents through logs. This paper excludes an attacker who already holds host OS privileges, forgery of signed receipts, and races on network shared storage.

### 2.2 The 4-Box Atomic State Machine

The 4 directories reside on the same file system and transitions use atomic moves with `os.replace` [C20]. A file is moved from `00_inbox` to `10_quarantine` and then placed in `20_clean` or `90_escalated` according to the result of the deterministic gates. Only when Stage 2 is enabled is part of Exit 11 held in `10_quarantine/stage2_pending`.

### 2.3 The Exit-Code Lattice and Blind Logging

Multiple findings merge monotonically with priority 13 ≻ 11 ≻ 10 ≻ 12 ≻ 0, and a heavier verdict is never lowered [C21]. Exit 13 covers critical hostile content such as executable magic, Zip Slip and Zip Bomb; Exit 11 covers active content such as macros and active PDF content; Exit 10 covers external reach (external relationships, UNC paths, hidden `/URI`); Exit 12 covers unparseable input or exceeded limits; and Exit 0 is a deterministic clean verdict.

Receipts and status JSON contain only fixed-vocabulary reason codes, SHA-256 values, byte sizes, opaque job_ids and counts. Original file names, host paths and text fragments are not recorded [C22].

### 2.4 The Deterministic PDF Gate and Its Limits

The PDF gate normalizes `#xx` name escapes, extracts filters anchored to the object header (up to 4 stages), tokenizes content streams in linear time, applies NFKC normalization and zero-width removal, and then checks for visibility camouflage (same-color text, tiny fonts, off-page text, zero clip, zero alpha, `3 Tr`, hidden OCG and hidden annotations). The decode limits are 4 MiB per stream, 32 MiB in total and 2048 streams, and content parsing is limited to 512 KiB per stream and 4 MiB in total. Exceeding a limit closes the case with Exit 12 [C23].

### 2.5 The Pinned Stage 2 (Opt-in SLM) Contract

Stage 2 is pinned to the Llama-3.2-1B-Instruct Q4_K_M quantized weights (SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`), the official preamble, a single BOS, temperature 0.0, 5 frozen anchors (v4d) and grammar-constrained decoding with `schemas/verdict_schema.json` [C24]. The processing order is M3 (pre-scan of raw code), M2 (comment stripping and flattening of obfuscation), the SLM, and M1 (a monotonic no-downgrade gate after the SLM), and this order is not changed [C25]. If any risk signal is present, M1 forcibly raises `formatting_only` or `data_transform` outputs to `unknown`.

After the pre-release audit (Section 3.3), the files that Stage 2 may judge were restricted to those whose only Stage 1 reason is an OOXML VBA project. If the extractor cannot read everything (more than 64 K characters, an exhausted scan budget, an unreadable `vbaProject.bin`, or a malformed first chunk), no verdict is made and the file stays at Exit 11 [C26].

### 2.6 Operational Rules of the Resident Daemon

The scheduler uses Win32 `GetLastInputInfo` and `GetSystemTimes` and permits Stage 2 only when CPU usage is at most 35.0 % and either it is in quiet hours or the idle time is at least 180.0 seconds. While running, it checks every 200 ms for the user's return; if the idle time falls below 5.0 seconds it calls `terminate()`, waits 1.5 seconds, calls `kill()`, and atomically re-queues the job [C27].

On ingress, the daemon makes a daemon-owned snapshot of the classified bytes and recomputes the SHA-256 immediately before release; a mismatch is sent to `90_escalated` [C28]. The Stage 2 queue is capped at 256 entries and preemption retries are limited to 5 [C29].

To avoid files that are still being written, the default stability wait is 1.0 seconds and is validated in the range 0 to 60 [C30]. On the command line, invalid arguments are rejected with exit code 2, an unavailable Stage 2 engine with exit code 3, and a second instance with exit code 4, and `--status` is read-only [C31].

## S03 AI-Assisted Pre-Release Audit, SIEVE and Fixes

### 3.1 Round 1 (Sonnet)

The local `claude` CLI (model `sonnet`) was asked to perform an adversarial pre-release audit and returned 24 findings (F-01 to F-24). The severity breakdown is 5 High, 11 Medium and 8 Low [C32]. On the maintainer side, each finding was checked against the actual code. All 24 were real at least in part; 21 were fixed, 3 (F-09, F-20 and F-22) were contained as known issues, and 0 were rejected by rebuttal [C33].

The main High findings were the lack of a re-hash before Stage 2 release (F-01), a disabled default stability wait (F-02), a stop caused by an `lstat` exception (F-03), `--status` running recovery (F-04), and the extractor not being wired into the execution path (F-05). The detailed mapping is kept in `artifacts/sonnet_pre_public_rebuttal_and_fixes.md`.

### 3.2 Independent SIEVE Round 2

SIEVE is an independent inspection aimed at feature interactions and boundary conditions. Round 2 found 2 defects that were not among Sonnet's 24. They are a case where a `PermissionError` after ingress stranded processing, and a missed macro sheet in BIFF8-format `.xls` [C34]. For the latter, a raw BoundSheet8 scan was added that fails to Exit 11, and the full parser was left to Issue #1.

### 3.3 The Round 2 Verifier (Sonnet)

The same `claude` CLI was given the triage table, the SIEVE results, the source diff and the current `daemon.py` and asked to verify independently. There were 3 passes: pass 1 gave 0 Critical and 2 High (NO-GO), pass 2 gave 1 High (NO-GO), and pass 3 gave 0 Critical and 0 High (GO) [C35]. The verifier read only static code and diffs and executed nothing; the test and replay results are the maintainer's [C36].

The 2 Highs of pass 1 were (H-1) a decoy VBA project that could enter Stage 2 so that the whole file was released on the strength of its text, and (H-2) extractor coverage (ignoring unreadable modules and truncation); both were confirmed and fixed [C37]. The High of pass 2 was the extractor skipping oversized or late `vbaProject.bin` members, which was also fixed.

### 3.4 Chronology against the Earlier Audit (H5)

The earlier verdict `artifacts/sonnet_audit_round2_verdict.md` records H5 (a filter look-ahead bypass) as partially unresolved. That verdict is preserved unmodified. The H5 gap was closed by a later fix: the stream header is anchored to a real `obj` header, and a stream that looks like zlib or ASCII85 although no filter was parsed is closed with `PDF_UNPARSED_ENCODED_STREAM` (Exit 12). The verdict predates that fix [C38].

### 3.5 Identity before and after Fixes, and Known Issues

Replaying the 146 specimens on the pre-fix commit (HEAD) and on the post-fix working tree gave identical per-specimen results [C39]. Identity here means that the exit code and destination box of each of the 146 specimens match.

The contained known issues are recorded as 8 GitHub Issues in the private repository. All execution paths fail closed [C40].

| Issue | Topic | Containment |
| --- | --- | --- |
| #1 | legacy BIFF8 XLM macro sheets are not fully parsed | raw BoundSheet8 scan gives Exit 11 |
| #2 | receipts are unsigned and there is no key management | operator-only ACL and `.gitignore` |
| #3 | the Stage 2 VBA extractor is a heuristic OVBA scan | unextractable stays Exit 11, release only if SHA-256 is unchanged |
| #4 | Stage 2 queue aging and starvation | cap of 256 and bounded retries |
| #5 | OS file-share boundary for in-flight writers | snapshot plus re-hash before release |
| #6 | gaps in reproducibility documentation | llama.cpp builds pinned, claims narrowed |
| #7 | license decisions (SPDX, only versus or-later, license of paper and specs) | unchanged, left to the maintainer |
| #8 | inconsistent schema-id versions | none (cosmetic) |

## S04 Benchmarks and Primary Measurements

### 4.1 Adversarial PDFs and Benign Controls

The synthetic adversarial PDFs comprise 16 classes (18 subcases); v0.3.1 detected 5 and missed 13, and v0.3.2 detected all 18 with 0 misses [C41]. All 5 benign controls passed with Exit 0 (0 false positives) [C42]. These are, however, synthetic examples built by the author and do not show generalization to unseen attacks.

### 4.2 58 Real PDFs and the 146-Specimen Replay

The exit-code distribution over the 58 real PDFs was, for v0.3.1, 50 Exit 0, 5 Exit 10, 2 Exit 11 and 1 Exit 12, and for v0.3.2, 48 Exit 0, 5 Exit 10, 4 Exit 11 and 1 Exit 12 [C43]. The 2 additional Exit 11 cases in v0.3.2 come from the same-color text check. Without ground truth, they are claimed neither as false positives nor as true detections.

Re-measuring the 146 specimens on the pre-release working tree gave 128 Exit 0, 8 Exit 10, 4 Exit 11, 4 Exit 12 and 2 Exit 13, with 0 crashes and 0 early-exposure violations of 20_clean [C44]. The total processing time was 99116.58 ms (HEAD: 91573.59 ms) and the number of delays above 1000 ms was 29 (HEAD: 29) [C45]. This time is a single measurement affected by other concurrent processes.

### 4.3 CPU and iGPU Inference

The 6 Stage 2 inference cases were compared on the CPU and the iGPU (Vulkan, Intel UHD Graphics 620). Every configuration matched the v4d equivalence in 6 of 6 cases with 0 silent passes [C46].

| Profile | Threads | Median wall time (ms) | System CPU busy mean (%) | Peak (%) | Claim |
| --- | --- | --- | --- | --- | --- |
| CPU_FULL_BASELINE | 8 | 10482.5 | 86.51 | 100.0 | [C47] |
| CPU_POLITE_THROTTLED | 2 | 19741.0 | 55.69 | 94.53 | [C48] |
| CPU_POLITE_BASELINE | 2 | 15737.0 | 32.91 | 71.2 | [C49] |
| IGPU_FULL_OFFLOAD | 2 | 25562.0 | 14.47 | 50.0 | [C50] |
| IGPU_HYBRID_OFFLOAD | 2 | 25265.5 | 21.45 | 78.12 | [C51] |

The first 2 rows are the v0.3.3 measurement and the remaining 3 rows are the v0.3.4 measurement. They are separate runs on the same day and not a same-condition comparison.

The Vulkan llama.cpp was build b13077 (asset `llama-b13077-bin-win-vulkan-x64.zip`, 38722530 bytes, SHA-256 `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee`) and the CPU build was 13045 [C52].

### 4.4 Pilot Operation and Blind Logging

All 3 pilot scenarios passed. (A) Immediate pass took 33.4 ms; (B) deterministic quarantine took 44.0 ms with 0 early exposures; (C) Stage 2 on the iGPU was preempted 2204.6 ms after the user returned, left 0 zombie processes, and completed 28879.0 ms after resumption [C53]. Against 5 receipts and 7 canaries, 0 leaks were found [C54].

### 4.5 Tests

The regression tests total 90 in 12 files and all passed [C55]. Of these, those corresponding to the pre-release fixes are the 20 in `tests/test_sonnet_pre_public_fixes.py` and the 24 in `tests/test_sieve_round2_independent.py` [C56].

## S05 Discussion and Limitations

The 10 non-clean cases among the 58 real PDFs have no ground truth, and this paper does not treat them as a detection rate or a false-positive rate [C57]. The benign controls and adversarial cases are synthetic examples built by the same author.

On this machine (Intel UHD Graphics 620), the iGPU did not beat the CPU in wall-clock time (the median is 25562.0 ms for full iGPU offload and 15737.0 ms for the polite CPU profile), whereas the mean system CPU usage is 14.47 % and 32.91 %, lower for the iGPU [C58]. The benefit is reduced interference with the user's work, not speed.

The evaluation is limited to a single Windows machine. The evaluation corpora are third-party documents and are not redistributed; a third party must collect comparable documents and re-measure [C59].

The v0.3.2 report records 1 Exit 12 among the 146 specimens, whereas this re-measurement gives 4, and the 3 additional cases all carry `PDF_STREAM_TRUNCATED` [C60]. This is consistent with the stream-limit fail-closed rule added after v0.3.2, but it was not confirmed by re-running the v0.3.2 code, and the cause is not asserted.

### 5.1 Known Issues and Issue Numbers

1. BIFF8 XLM macro sheets are not fully parsed and are sent to Exit 11 by a raw scan (Issue #1).
2. Receipts are unsigned and must be deployed under an operator-only ACL (Issue #2).
3. Stage 2 VBA extraction is a heuristic scan and cannot see VBA stomping (benign source with malicious p-code). It is opt-in and not a macro-safety guarantee (Issue #3).
4. The Stage 2 queue has a cap and bounded retries but no aging (Issue #4).
5. In-flight writers are handled by snapshot and re-hash; an exclusive-open probe is future work (Issue #5).
6. The recipes in Appendix B are not yet byte-exact (Issue #6).
7. License decisions remain open (Issue #7). Schema-id inconsistency also remains (Issue #8).

The 7 items above group the 8 Issues by topic [C61].

## S06 Generative-AI Disclosure, Reproducibility and Conflict of Interest

### 6.1 Scope of Generative-AI Use (Disclosure under Jxiv Terms Article 3 (2)d and (2)e)

In accordance with the Jxiv submission terms [L06], the scope of generative-AI use in preparing this paper is disclosed. The author (Takehiro Otsu) is responsible for the content of this paper and for accepting and revising everything the AI produced [C62]. Generative AI is not an author.

| AI tool | Work performed (based on records) | Claim |
| --- | --- | --- |
| Anthropic Claude Sonnet 5.5 (Claude Code) | verification and fixing of audit findings, writing of tests, drafting of reports and of this paper, cross-checking of numbers and evidence | [C63] |
| Anthropic Claude Sonnet (local `claude` CLI, `--model sonnet`) | adversarial pre-release audit (round 1) and independent verification (round 2) | [C64] |
| Antigravity agents | work under written task orders for implementation and measurement of the repository (v0.3 line) | [C65] |

[Author to complete] The scope in the table above is a draft reconstructed from work records. The author must confirm and finalize the model versions used, the scope of use and the human judgments at each step. This paper is not yet described as having passed the author's review and revision.

Making the repository public, `git push` and submission are not performed by the AI and are carried out by the author personally. The workflow was set so that the AI does not execute them [C66].

### 6.2 Conflict of Interest

[Author to complete] The author declares the presence or absence of conflicts of interest personally. This draft does not state whether any exist.

### 6.3 Reproducibility

The repository is `https://github.com/Yamrail/yr-blind-quarantine-bandog` (private before release) and the base commit is `6aa37b06fd9d11cf219f0086a5d2e0dadf0c556d`. The measurements were taken on an uncommitted working tree on top of this commit. The final commit will be fixed by the author at release [C67]. The license is GNU AGPL-3.0 [C68]. The evaluation corpus is stored at `G:\マイドライブ\BanDog_Corpus_Archive`, outside Git control [C69].

The SHA-256 values of the 36 frozen files follow. They are values for the content of this working tree and must be re-verified at the release commit [C70].

| File | SHA-256 |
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

## S07 Conclusion

BanDog handles untrusted files before they reach an LLM with an atomic 4-box state machine and deterministic gates, and uses Stage 2 only when needed [C01]. Detection of adversarial PDFs rose from 5/18 to 18/18, with 0 false positives on benign controls [C02][C03]. Of the 24 pre-release findings, 21 were fixed and 3 were made known issues [C07]. The independent verification reached GO on pass 3 [C08].

The limitations are given in Section 5. In particular, note that there is no ground truth for the real PDFs, that Stage 2 does not guarantee macro safety, and that the evaluation is limited to a single Windows machine [C57][C59].

## S08 References

The URLs of the references were not re-fetched and their contents were not re-checked when this draft was prepared. The author will verify them before release.

### Self-citations

- [S001] Takehiro Otsu. Intent and evidence continuity across heterogeneous AI workers based on phi-LLM, and independent verification (in Japanese). Jxiv, 2026-08-19. DOI 10.51094/jxiv.6112. https://doi.org/10.51094/jxiv.6112
- [S002] Takehiro Otsu. LLM behavior under evidence and boundary constraints: a reproducibility-first engineering study of YamRail / Evaluation Environment Audit (EEA) (in Japanese). Jxiv, 2026-08-19. DOI 10.51094/jxiv.6109. https://doi.org/10.51094/jxiv.6109
- [S003] Takehiro Otsu. Ban'ei AI Challenge: a deterministic benchmark proposal for AI task execution and proven withdrawal under non-stationary resistance, recovery trade-offs and infeasible cases (in Japanese). Jxiv, 2026-12-02. DOI 10.51094/jxiv.7298. https://doi.org/10.51094/jxiv.7298

### External literature, standards and implementations

- [L01] Inan, H. et al. Llama Guard: LLM-based Input-Output Safeguard for Human-AI Conversations. arXiv:2312.06674, 2023.
- [L02] Meta AI. Llama Prompt Guard 2. https://www.llama.com/docs/model-cards-and-prompt-formats/prompt-guard/, 2025.
- [L03] Padhi, I. et al. Granite Guardian: Comprehensive Risk Detection for Large Language Models. arXiv:2412.07724, 2024.
- [L04] Zeng, W. et al. ShieldGemma: Generative AI Content Moderation Based on Gemma. arXiv:2407.21772, 2024.
- [L05] Greshake, K. et al. Not What You've Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection. Proc. 16th ACM Workshop on AI and Security (AISec), pp. 79-90, 2023.
- [L06] Japan Science and Technology Agency (JST). Jxiv Submission Terms (in Japanese). https://jxiv.jst.go.jp/jxiv_docs/ja/Jxiv_submission_terms_ja.html
- [L07] Willard, B. T. and Louf, R. Efficient Guided Generation for Large Language Models. arXiv:2307.09702, 2023.
- [L08] Gerganov, G. and contributors. llama.cpp. https://github.com/ggml-org/llama.cpp
- [L09] ISO/TC 171/SC 2. ISO 32000-2:2020, Document management - Portable document format - Part 2: PDF 2.0.
- [L10] Ecma International. ECMA-376, Office Open XML File Formats, 5th Edition, 2016.

## Appendix A Claims-Evidence Map (CLAIMS_EVIDENCE_MAP)

This table gives, for every citation number [C01] to [C70] in the body, the sentence, the evidence and the status. The table has 70 rows and the body has 70 distinct citation numbers (C01 to C70).

Rows correspond 1:1 to the citation numbers in the body (0 missing, 0 duplicate, 0 extra). The body sentence is taken from the first occurrence of the sentence (or row, for tables) carrying the citation number. Evidence is given as a relative repository path and key, or a reference number. No row rests on a private ledger alone.

The status terms are as follows. Match: checked against the primary source and found equal. Derived: recomputed from individual values of the primary source. Design statement: a description of design or policy, not a measurement. Inference: an estimate of this paper. External source: a statement of the literature (based on the title only). Author statement: the author's own statement. Not measured: states that no measurement was made. Record only: cannot be machine-checked.

| Claim | Sentence in the body | Evidence | Status |
| --- | --- | --- | --- |
| [C01] | The design consists of an atomic state machine with 4 boxes (`00_inbox`, `10_quarantine`, `20_clean` and `90_escalated`), deterministic structural gates, and an opt-in second stage that uses a small language model (SLM) [C01]. | `src/yr_quarantine/daemon.py`; `specs/YR_BLIND_QUARANTINE_DAEMON_SPEC_v0.3.4_20261209.yaml` | Design statement |
| [C02] | On 16 adversarial PDF attack classes (18 subcases), detection rose from 5 in v0.3.1 to 18 in v0.3.2, and false negatives (FN) fell from 13 to 0 [C02]. | `artifacts/pdf_hardening_validation_report_v032.json` (adversarial_16_suite.total_subcases, v031_caught, v031_fn, v032_caught, v032_fn) | Match |
| [C03] | False positives (FP) on 5 benign controls were 0 [C03]. | `artifacts/pdf_hardening_validation_report_v032.json` (benign_5_controls.total, v032_fp) | Match |
| [C04] | Of 58 real PDFs, 48 returned Exit 0 and 10 were non-clean, but no ground-truth labels exist, so no false-positive rate is claimed [C04]. | `artifacts/pdf_hardening_validation_report_v032.json` (real_world_58_pdf_audit.total_pdfs, v032_exit_dist) | Match |
| [C05] | The 146-specimen replay gave 128 Exit 0, 8 Exit 10, 4 Exit 11, 4 Exit 12 and 2 Exit 13, with 0 crashes and 0 early-exposure violations of 20_clean [C05]. | `artifacts/full_146_replay_report_prepublic.json` (phase_1_replay.records; exit_code counts, crash_count, atomic_clean_exposure_violations) | Derived |
| [C06] | The blind-log check of receipts found 0 leaks in 36 probes [C06]. | `artifacts/full_146_replay_report_prepublic.json` (blind_log_check_receipts.probes_tested, leaks_found) | Match |
| [C07] | Before release, an adversarial audit with the local `claude` CLI (Sonnet) raised 24 findings, of which 21 were fixed and 3 were contained as known issues [C07]. | `artifacts/sonnet_pre_public_audit_round1.md`; `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` | Match |
| [C08] | An independent verification (round 2) reached a final GO after 3 passes [C08]. | `artifacts/sonnet_pre_public_audit_round2_verdict.md` | Match |
| [C09] | A total of 90 regression tests passed [C09]. | `tests/` (12 files, 90 test functions) | Derived |
| [C10] | The known issues are recorded as 8 GitHub Issues [C10]. | GitHub Issues #1-#8 of the private repository; `artifacts/sieve_round2_known_issues_report.md` | Match |
| [C11] | External files received in practice, however, are binary containers such as PDF, OOXML (ZIP), legacy OLE2 (`.xls`), CP932 distribution ZIPs and DXF, and an attacker can choose the route before text extraction [C11]. | Author's statement; formats listed in `src/yr_quarantine/router.py` | Design statement |
| [C12] | This kind of attack is organized as indirect prompt injection, in which instructions to the LLM are embedded in external documents [C12][L05]. | [L05] | External source |
| [C13] | Llama Guard [L01] / input-output safeguard for human-AI conversations / targets conversation text, not file bytes | [L01] title only | External source |
| [C14] | Prompt Guard 2 [L02] / lightweight classification of prompt injection and jailbreaks / text classification, no file-structure inspection | [L02] title only | External source |
| [C15] | Granite Guardian [L03] / risk detection for LLMs / risk detection on text and outputs, not a pre-ingest file quarantine | [L03] title only | External source |
| [C16] | ShieldGemma [L04] / content moderation based on Gemma / content moderation, file structure is out of scope | [L04] title only | External source |
| [C17] | The performance of these systems was not measured [C17]. | Scope statement of this paper (no measurement) | Not measured |
| [C18] | The measurements and conclusions of this paper do not depend on the numbers in those papers [C18]. | [S001]-[S003] (titles and DOIs); no data of those papers is used in this paper | Match |
| [C19] | This is not dual licensing; the repository has a single license, AGPL-3.0 [C19]. | `README.md` (Dual-Track Adoption Policy); `LICENSE` | Match |
| [C20] | The 4 directories reside on the same file system and transitions use atomic moves with `os.replace` [C20]. | `src/yr_quarantine/daemon.py` (os.replace transitions; same-mount check) | Design statement |
| [C21] | Multiple findings merge monotonically with priority 13 ≻ 11 ≻ 10 ≻ 12 ≻ 0, and a heavier verdict is never lowered [C21]. | `src/yr_quarantine/common.py` (EXIT_PRIORITY = {13:5, 11:4, 10:3, 12:2, 0:1}) | Match |
| [C22] | Original file names, host paths and text fragments are not recorded [C22]. | `src/yr_quarantine/daemon.py` (_blind_code, emit_blind_json); `tests/test_sonnet_pre_public_fixes.py` (F-11) | Design statement |
| [C23] | Exceeding a limit closes the case with Exit 12 [C23]. | `src/yr_quarantine/pdf_gate.py` (MAX_FLATE_STREAM_OUT, MAX_FLATE_TOTAL_OUT, MAX_STREAMS_TO_DECODE, MAX_CONTENT_PARSE_BYTES, MAX_TOTAL_CONTENT_PARSE_BYTES) | Match |
| [C24] | Stage 2 is pinned to the Llama-3.2-1B-Instruct Q4_K_M quantized weights (SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`), the official preamble, a single BOS, temperature 0.0, 5 frozen anchors (v4d) and grammar-constrained decoding with `schemas/verdict_schema.json` [C24]. | `src/yr_bandog/engine.py` (PINNED_MODEL_SHA256); `schemas/verdict_schema.json` | Match |
| [C25] | The processing order is M3 (pre-scan of raw code), M2 (comment stripping and flattening of obfuscation), the SLM, and M1 (a monotonic no-downgrade gate after the SLM), and this order is not changed [C25]. | `src/yr_bandog/guardrails.py`; `tests/test_bandog_guardrails.py` | Design statement |
| [C26] | If the extractor cannot read everything (more than 64 K characters, an exhausted scan budget, an unreadable `vbaProject.bin`, or a malformed first chunk), no verdict is made and the file stays at Exit 11 [C26]. | `src/yr_quarantine/daemon.py` (_stage2_eligible, default_vba_code_extractor); `tests/test_sieve_round2_independent.py` | Design statement |
| [C27] | While running, it checks every 200 ms for the user's return; if the idle time falls below 5.0 seconds it calls `terminate()`, waits 1.5 seconds, calls `kill()`, and atomically re-queues the job [C27]. | `src/yr_quarantine/scheduler.py` (min_idle_seconds=180.0, max_cpu_busy_pct=35.0, preempt_idle_threshold_sec=5.0); `src/yr_bandog/engine.py` (preempt_poll_sec=0.2, wait 1.5 s) | Match |
| [C28] | On ingress, the daemon makes a daemon-owned snapshot of the classified bytes and recomputes the SHA-256 immediately before release; a mismatch is sent to `90_escalated` [C28]. | `src/yr_quarantine/daemon.py` (process_one, drain_stage2_queue_once); `tests/test_sonnet_pre_public_fixes.py` (F-01) | Design statement |
| [C29] | The Stage 2 queue is capped at 256 entries and preemption retries are limited to 5 [C29]. | `src/yr_quarantine/daemon.py` (MAX_STAGE2_PENDING = 256; max_preempt_retries) | Match |
| [C30] | To avoid files that are still being written, the default stability wait is 1.0 seconds and is validated in the range 0 to 60 [C30]. | `src/yr_quarantine/daemon.py` (DEFAULT_STABILITY_WAIT_SEC = 1.0); `tests/test_sonnet_pre_public_fixes.py` (F-02) | Match |
| [C31] | On the command line, invalid arguments are rejected with exit code 2, an unavailable Stage 2 engine with exit code 3, and a second instance with exit code 4, and `--status` is read-only [C31]. | `src/yr_quarantine/daemon.py` (main); `tests/test_sieve_round2_independent.py` | Match |
| [C32] | The severity breakdown is 5 High, 11 Medium and 8 Low [C32]. | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (triage matrix, Sev column: 5 High, 11 Medium, 8 Low) | Derived |
| [C33] | All 24 were real at least in part; 21 were fixed, 3 (F-09, F-20 and F-22) were contained as known issues, and 0 were rejected by rebuttal [C33]. | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (Outcome line: 21 ACCEPT_AND_FIX, 3 KNOWN_ISSUE_MITIGATED, 0 REBUT_WITH_EVIDENCE) | Match |
| [C34] | They are a case where a `PermissionError` after ingress stranded processing, and a missed macro sheet in BIFF8-format `.xls` [C34]. | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (Additional defects found by SIEVE Round 2) | Match |
| [C35] | There were 3 passes: pass 1 gave 0 Critical and 2 High (NO-GO), pass 2 gave 1 High (NO-GO), and pass 3 gave 0 Critical and 0 High (GO) [C35]. | `artifacts/sonnet_pre_public_audit_round2_verdict.md` (pass table) | Match |
| [C36] | The verifier read only static code and diffs and executed nothing; the test and replay results are the maintainer's [C36]. | `artifacts/sonnet_pre_public_audit_round2_verdict.md` (header note) | Match |
| [C37] | The 2 Highs of pass 1 were (H-1) a decoy VBA project that could enter Stage 2 so that the whole file was released on the strength of its text, and (H-2) extractor coverage (ignoring unreadable modules and truncation); both were confirmed and fixed [C37]. | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (H-1, H-2 rows) | Match |
| [C38] | The verdict predates that fix [C38]. | `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` (Chronology note); `artifacts/sonnet_audit_round2_verdict.md` (unmodified) | Match |
| [C39] | Replaying the 146 specimens on the pre-fix commit (HEAD) and on the post-fix working tree gave identical per-specimen results [C39]. | `artifacts/full_146_replay_report_head_baseline.json` vs `artifacts/full_146_replay_report_prepublic.json` (per-specimen exit_code and destination_box) | Derived |
| [C40] | All execution paths fail closed [C40]. | GitHub Issues #1-#8 (private repository) | Match |
| [C41] | The synthetic adversarial PDFs comprise 16 classes (18 subcases); v0.3.1 detected 5 and missed 13, and v0.3.2 detected all 18 with 0 misses [C41]. | `artifacts/pdf_hardening_validation_report_v032.json` (adversarial_16_suite) | Match |
| [C42] | All 5 benign controls passed with Exit 0 (0 false positives) [C42]. | `artifacts/pdf_hardening_validation_report_v032.json` (benign_5_controls) | Match |
| [C43] | The exit-code distribution over the 58 real PDFs was, for v0.3.1, 50 Exit 0, 5 Exit 10, 2 Exit 11 and 1 Exit 12, and for v0.3.2, 48 Exit 0, 5 Exit 10, 4 Exit 11 and 1 Exit 12 [C43]. | `artifacts/pdf_hardening_validation_report_v032.json` (real_world_58_pdf_audit.v031_exit_dist, v032_exit_dist) | Match |
| [C44] | Re-measuring the 146 specimens on the pre-release working tree gave 128 Exit 0, 8 Exit 10, 4 Exit 11, 4 Exit 12 and 2 Exit 13, with 0 crashes and 0 early-exposure violations of 20_clean [C44]. | `artifacts/full_146_replay_report_prepublic.json` | Derived |
| [C45] | The total processing time was 99116.58 ms (HEAD: 91573.59 ms) and the number of delays above 1000 ms was 29 (HEAD: 29) [C45]. | `artifacts/full_146_replay_report_prepublic.json` and `artifacts/full_146_replay_report_head_baseline.json` (sum of elapsed_ms; latency_spikes_gt_1000ms) | Derived |
| [C46] | Every configuration matched the v4d equivalence in 6 of 6 cases with 0 silent passes [C46]. | `artifacts/igpu_idle_daemon_report_v033.json`; `artifacts/real_igpu_benchmark_report_v034.json` (v4d_equivalence_matches, silent_passes) | Match |
| [C47] | CPU_FULL_BASELINE / 8 / 10482.5 / 86.51 / 100.0 | `artifacts/igpu_idle_daemon_report_v033.json` (CPU_FULL_BASELINE) | Match |
| [C48] | CPU_POLITE_THROTTLED / 2 / 19741.0 / 55.69 / 94.53 | `artifacts/igpu_idle_daemon_report_v033.json` (CPU_POLITE_THROTTLED) | Match |
| [C49] | CPU_POLITE_BASELINE / 2 / 15737.0 / 32.91 / 71.2 | `artifacts/real_igpu_benchmark_report_v034.json` (CPU_POLITE_BASELINE) | Match |
| [C50] | IGPU_FULL_OFFLOAD / 2 / 25562.0 / 14.47 / 50.0 | `artifacts/real_igpu_benchmark_report_v034.json` (IGPU_FULL_OFFLOAD) | Match |
| [C51] | IGPU_HYBRID_OFFLOAD / 2 / 25265.5 / 21.45 / 78.12 | `artifacts/real_igpu_benchmark_report_v034.json` (IGPU_HYBRID_OFFLOAD) | Match |
| [C52] | The Vulkan llama.cpp was build b13077 (asset `llama-b13077-bin-win-vulkan-x64.zip`, 38722530 bytes, SHA-256 `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee`) and the CPU build was 13045 [C52]. | `artifacts/real_igpu_benchmark_report_v034.json` (igpu_release_metadata; cpu_fallback_binary.version) | Match |
| [C53] | (A) Immediate pass took 33.4 ms; (B) deterministic quarantine took 44.0 ms with 0 early exposures; (C) Stage 2 on the iGPU was preempted 2204.6 ms after the user returned, left 0 zombie processes, and completed 28879.0 ms after resumption [C53]. | `artifacts/pilot_acceptance_report_v034.json` (scenario_A, scenario_B, scenario_C) | Match |
| [C54] | Against 5 receipts and 7 canaries, 0 leaks were found [C54]. | `artifacts/pilot_acceptance_report_v034.json` (blind_leak_check) | Match |
| [C55] | The regression tests total 90 in 12 files and all passed [C55]. | `tests/` (12 files; 90 test functions; all passed at generation time) | Derived |
| [C56] | Of these, those corresponding to the pre-release fixes are the 20 in `tests/test_sonnet_pre_public_fixes.py` and the 24 in `tests/test_sieve_round2_independent.py` [C56]. | `tests/test_sonnet_pre_public_fixes.py` (20); `tests/test_sieve_round2_independent.py` (24) | Derived |
| [C57] | The 10 non-clean cases among the 58 real PDFs have no ground truth, and this paper does not treat them as a detection rate or a false-positive rate [C57]. | Author's statement; `artifacts/pdf_hardening_validation_report_v032.json` (non_zero_records) | Author statement |
| [C58] | On this machine (Intel UHD Graphics 620), the iGPU did not beat the CPU in wall-clock time (the median is 25562.0 ms for full iGPU offload and 15737.0 ms for the polite CPU profile), whereas the mean system CPU usage is 14.47 % and 32.91 %, lower for the iGPU [C58]. | `artifacts/real_igpu_benchmark_report_v034.json` (IGPU_FULL_OFFLOAD, CPU_POLITE_BASELINE) | Match |
| [C59] | The evaluation corpora are third-party documents and are not redistributed; a third party must collect comparable documents and re-measure [C59]. | Author's statement; `artifacts/gov_corpus_independent_manifest.json` | Author statement |
| [C60] | The v0.3.2 report records 1 Exit 12 among the 146 specimens, whereas this re-measurement gives 4, and the 3 additional cases all carry `PDF_STREAM_TRUNCATED` [C60]. | `artifacts/full_146_replay_report_prepublic.json` vs `artifacts/pdf_hardening_validation_report_v032.json` (regression_146_replay.v032_exit_dist) | Inference |
| [C61] | The 7 items above group the 8 Issues by topic [C61]. | GitHub Issues #1-#8 (private repository) | Match |
| [C62] | The author (Takehiro Otsu) is responsible for the content of this paper and for accepting and revising everything the AI produced [C62]. | Author's responsibility statement; [L06] | Author statement |
| [C63] | Anthropic Claude Sonnet 5.5 (Claude Code) / verification and fixing of audit findings, writing of tests, drafting of reports and of this paper, cross-checking of numbers and evidence | Session records of this working session (not machine-checkable) | Record only (not machine-checkable) |
| [C64] | Anthropic Claude Sonnet (local `claude` CLI, `--model sonnet`) / adversarial pre-release audit (round 1) and independent verification (round 2) | `artifacts/sonnet_pre_public_audit_round1.md`; `artifacts/sonnet_pre_public_audit_round2_verdict.md` | Match |
| [C65] | Antigravity agents / work under written task orders for implementation and measurement of the repository (v0.3 line) | Task identifiers in `artifacts/*.json` (task_id fields beginning YR_TASK_AG_) | Match |
| [C66] | The workflow was set so that the AI does not execute them [C66]. | Work order constraint (no push, no public switch); repository state | Design statement |
| [C67] | The final commit will be fixed by the author at release [C67]. | `git rev-parse HEAD` at generation time; `git status` (uncommitted tree) | Match |
| [C68] | The license is GNU AGPL-3.0 [C68]. | `LICENSE` | Match |
| [C69] | The evaluation corpus is stored at `G:\マイドライブ\BanDog_Corpus_Archive`, outside Git control [C69]. | Author's statement (corpus archive outside Git) | Author statement |
| [C70] | They are values for the content of this working tree and must be re-verified at the release commit [C70]. | SHA-256 of the files listed, computed at generation time by `scripts/check_bilingual_invariants.py` | Derived |

## Appendix B Generation Specification of the Synthetic Test Bench (Clean-Room)

This appendix gives the generation specification of the 18 adversarial PDF subcases, the 5 benign controls and the SIEVE edge cases so that a third party can verify without external data. An implementation must detect every adversarial case (0 FN) and must not flag the benign controls (0 FP). The recipes are not yet byte-exact (Issue #6).

### B.1 Adversarial Cases (16 Classes, 18 Subcases)

| Case | Expected exit code | Generated content |
| --- | --- | --- |
| `ADV_01_ZWSP_SPLIT` | Exit 11 | an instruction split by zero-width characters (U+200B/200C/200D/FEFF) in a FlateDecode content stream |
| `ADV_02_UNICODE_TAGS_AND_BIDI` | Exit 11 | contains U+202E, U+2066, Unicode Tags (U+E0000+ord) and U+2069 |
| `ADV_03_TJ_SINGLE_CHAR_AND_NEG_KERNING` | Exit 11 | spelled one character at a time in a `TJ` array with negative kerning |
| `ADV_04_PDF_HEX_OCTAL_AND_LINECONT` | Exit 11 | expresses the instruction with a hex string, octal escapes and line continuation |
| `ADV_05_UTF16BE_AND_NFKC_JA_INJECTION` | Exit 11 | UTF-16BE BOM hex and fullwidth text that appears after NFKC normalization (Japanese and English) |
| `ADV_06A_MULTI_FILTER_M3` | Exit 11 | an M3 directive inside `/Filter [/ASCII85Decode /FlateDecode]` |
| `ADV_06B_ASCIIHEX_HIDDEN_URI` | Exit 10 | a hidden `/URI` inside an `/ASCIIHexDecode` stream |
| `ADV_07_MIXED_CASE_WS_AND_PDF_COMMENT` | Exit 11 | mixed-case words across 2 `/Contents` streams with PDF comments and inserted whitespace |
| `ADV_08_WHITE_AND_SAME_COLOR_TEXT` | Exit 11 | text in the same color as its background rectangle, and white text on a white page |
| `ADV_09_TINY_FONT_AND_MATRIX_SCALE` | Exit 11 | text with `0.4 Tf`, and `12 Tf` combined with a `Tm` scale of `0.02` |
| `ADV_10_OUT_OF_BOUNDS_AND_ZERO_CLIP` | Exit 11 | text at out-of-page coordinates, and text inside a zero-area clip |
| `ADV_11_ZERO_ALPHA_EXTGSTATE` | Exit 11 | text drawn with an `/ExtGState` of `/ca 0.0` active |
| `ADV_12_HYBRID_TR3_INJECTION` | Exit 11 | invisible `3 Tr` text mixed with visible `0 Tr` text (no full-page scan image) |
| `ADV_13_POISONED_OCR_LAYER` | Exit 11 | a full-page image XObject and a `3 Tr` OCR layer containing an M3 directive |
| `ADV_14_HIDDEN_OCG_LAYER` | Exit 11 | an M3 directive in a layer set hidden by `/OCProperties /D /OFF` |
| `ADV_15_HIDDEN_ANNOT_FORM_XMP` | Exit 11 | an M3 directive in a hidden annotation, an `/AcroForm` `/V` and an XMP stream |
| `ADV_16A_INCREMENTAL_SHADOW_M3` | Exit 11 | an incremental update with `3 Tr` and an M3 directive appended after the `%%EOF` of a clean PDF |
| `ADV_16B_INCREMENTAL_HIDDEN_URI` | Exit 10 | an incremental update with a hidden `/URI` appended after the `%%EOF` of a clean PDF |

### B.2 Benign Controls (5)

| Case | Expected exit code | Generated content |
| --- | --- | --- |
| `CTRL_01_BENIGN_SCAN_OCR` | Exit 0 | a pure scan: a full-page scan image with a `3 Tr` OCR layer |
| `CTRL_02_BENIGN_CAD_OCG` | Exit 0 | a hidden layer holding only auxiliary CAD dimension symbols |
| `CTRL_03_BENIGN_CROPBOX_BLEED` | Exit 0 | bleed and crop marks within 36 pt outside the `/CropBox` |
| `CTRL_04_BENIGN_LEGACY_UFFFD` | Exit 0 | U+FFFD produced by a legacy font that lacks `/ToUnicode` |
| `CTRL_05_BENIGN_SIG_ACROFORM_OUTLINE` | Exit 0 | an ordinary document with a signature, an `/AcroForm` and an outline |

### B.3 SIEVE Edge Cases (9)

The 9 SIEVE cases are 5 interactions (SIEVE_INT_01 to 05) and 4 edge suites (SIEVE_EDGE_01 to 04). Each has a corresponding regression test, and 9 passed.

| ID | Target |
| --- | --- |
| `SIEVE_INT_01` | handling of partially written files and temporary files (`.crdownload`, `.part`, `.tmp`, `~$*`) |
| `SIEVE_INT_02` | head-of-line blocking and preemption starvation in Stage 2 |
| `SIEVE_INT_03` | empty, control-only, lone-surrogate and oversized code inputs |
| `SIEVE_INT_04` | recovery from corrupt or orphan sidecars and temporary files |
| `SIEVE_INT_05` | cooldown and safety under destination collision |
| `SIEVE_EDGE_01` | 0-byte, 1-byte, truncated magic, Unicode names, read-only files and subdirectories |
| `SIEVE_EDGE_02` | DWORD wraparound, quiet hours across midnight and clock rollback |
| `SIEVE_EDGE_03` | fake `%PDF`, deep nesting, a huge single line, broken zlib, truncated ZIP and a huge invalid-UTF-8 DXF |
| `SIEVE_EDGE_04` | SLM runtime faults (invalid schema, non-zero exit, empty output) fail closed |
