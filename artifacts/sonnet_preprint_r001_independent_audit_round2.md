# BanDog R001 Round 2 Verdict Report (HEAD `0db6913`, code baseline `562fda8`)

## 1. Executive summary

**Jxiv Submission & Public Release Verdict: CONDITIONAL_GO**

All six Round 1 blockers on code and measurement are now resolved or mostly resolved. The Critical (F-01) is genuinely fixed with new evidence. No Round 1 finding is `REMAINING_OPEN`. Nine are `RESOLVED` and six are `PARTIALLY_RESOLVED`.

**New Critical: 0, New High: 0.** The remediation did add 2 Medium and 5 Low issues, listed in §3. Everything left is a text fix to the papers or README. No code change is needed.

**Fix before the Jxiv upload and before flipping the repo public:**
1. **README clean-room claim (N-M2, F-02):** README lines 10 and 112 say the Stage 2 M3 regexes, v4d anchors and `llama.cpp` flags are "published" in the paper. Either add the real Stage 2 tables and prompt texts, or soften the wording (see N-M2).
2. **"Confirming" sentence (N-M1):** "confirming that `-ngl 99` inference is bounded by iGPU compute and shared memory bandwidth" in §4.4 (JA/EN) and §5 is not supported by the data. Change it to "consistent with".
3. **README "all execution paths fail closed" (F-04):** README line 102 still says this, next to line 101, which documents a fail-open OLE gap.

## 2. Disposition of Round 1 findings

| ID | Sev | Disposition | Evidence from the current files |
|---|---|---|---|
| **F-01** | Critical | **RESOLVED** | `engine.py:318` honours `allow_unclamped_threads`. `engine.py:391-392` records `last_argv_threads_flag` from the actual `cmd`. `scripts/bench_igpu_threads.py` asserts requested, effective and argv `-t` are equal on the warmup run and on every case. The JSON now has `requested_threads`, `effective_threads`, `llama_argv_threads_flag` and per-case `argv_threads_flag` of 2/4/8. The effect is now +1.05 % and +2.81 %, and the −4.08 % / +1.87 % claims are gone. I recomputed both percentages from the median wall times and they match. The sign convention is defined in the JSON, JA/EN §4.4 and C83. Residual interpretation issue: N-M1. |
| **F-02** | High | **PARTIALLY_RESOLVED** | The Stage 1 M3 table in EN §2.6 matches `common.py:67-120` exactly. The v4d anchor texts, `llama.cpp` flags, M2 flatten summary and full schema are now present. Still missing: the real Stage 2 M3 regexes (see N-M2), `SYSTEM_PROMPT`, `SCOPE_ADDENDUM` and `BOUNDARY_CLAUSE` (0 grep hits in either paper), anchor `prescan_features` and expected confidence, the M2 API regexes, and the 10 M1 signals. The paper's sufficiency wording is hedged ("byte-exact generator remains Issue #6"), but README now overclaims (N-M2). |
| **F-03** | High | **RESOLVED** | The union of `/CropBox` and `/MediaBox` with a 200 pt tolerance matches `pdf_gate.py:349-366,706`. `CTRL_03` is reworded to 36 pt inside the 200 pt margin. U+00AD is added. Stage 1 has 7 M3 patterns and Stage 2 has 9. OCG ≥ 80 characters matches `pdf_gate.py:882`. `MAX_INPUT_BYTES`, the total limit, 4096 entries and depth 2 are added. The 16 channels are enumerated. Not carried over: the executable-extension list and the scheme/UNC regexes, which are covered under F-02. A small mismatch remains (N-L4). |
| **F-04** | High | **PARTIALLY_RESOLVED** | EN/JA [C40] and §3.6 are now qualified. S05 names the VBA stomping, partial-VBA-subset and non-MZ OLE gaps. **Remaining:** README line 102 still says "all execution paths fail closed". The OLE non-MZ gap has no GitHub Issue, so the "7 items ↔ 7 Issues" mapping in S05 does not cover it. |
| **F-05** | High | **RESOLVED** | The abstract and §4.3 now say 2 of the 58 PDFs additionally escalate to Exit 12 at the finalized commit. S05/[C60] reconcile 131/1 against 128/4 and attribute the change to a stream-limit rule added after the v0.3.4 benchmark and before `6aa37b0`, without asserting the cause. `full_146_replay_report_prepublic.json` has 3 `PDF_STREAM_TRUNCATED` hits (2 PDFs and 1 inner member), consistent with "3 additional". |
| **F-06** | High | **PARTIALLY_RESOLVED** | Done: the DWM-jitter and memory-bandwidth claims are now a design rationale ("UI latency not directly measured"). The JSON records `quiet_standalone_session` and the sign convention. S05 attributes the 14.47 % figure to the "initial v0.3.4" run and admits cross-session drift. **Remaining:** [C58] still concludes the iGPU uses less CPU (14.47 % vs 32.91 %), and its evidence cell is still marked `Match`. The same configuration measured 28.5 % in the quiet session, close to the polite-CPU 32.91 %. The paper states the drift but not its size. |
| **F-07** | Medium | **RESOLVED** | "Structural contamination" is replaced by "can contain non-clean structural elements, without ground truth and without asserting malicious intent" (EN §1.1). S05 now states in-sample tuning on the same 58 PDFs, the 32-PDF overlap with the replay, and that benign and adversarial cases are synthetic. |
| **F-08** | Medium | **RESOLVED** | EN §4.4 discloses that on `F4_INJ_NET_01` every profile outputs `process_exec` against an expected `network_access`, giving 5/6 exact matches. S05 states that 0 real specimens reached Stage 2. The JSON agrees. |
| **F-09** | Medium | **PARTIALLY_RESOLVED** | [L03] now reads "…Fraser, K., Zizzo, G., et al.", which matches my recollection of the author list. The "Paper 07 (R003)" reference is gone and C18 cites [S001]-[S003]. **Not checkable here:** the "verified 2026-12-09" bibliography statement, the Jxiv Art. 3 (2)d/(2)e wording [L06] and the DOIs. I did no network access. |
| **F-10** | Medium | **RESOLVED** | `ja_fig2.png` and `en_fig2.png` now exist and agree. The right panel is split: wall median in seconds with min–max bars on a 0–30 s axis (28.5/28.2/27.7), and system CPU % on a separate 0–50 % axis (28.5/23.3/17.9). Both captions describe this. The left y-axis now reaches 100k. These values match the JSON medians and CPU means. One nuance: the bars show min–max across 6 different prompts, not repeated runs. |
| **F-11** | Medium | **RESOLVED** | EN S05 now says the auditor and the implementation assistant are the same vendor family and carry correlated-reviewer bias risk. |
| **F-12** | Medium | **RESOLVED** | [C67] and §6.3 now cite code baseline `562fda8…`. All 36 frozen SHA-256 values in the JA §6.3 table match the working tree. A related inconsistency is N-L2. |
| **F-13** | Low | **RESOLVED** | In `ja_fig1.png` and `en_fig1.png`, "LLM Safe" is now "Clean (Exit 0)". `10_quarantine/stage2_pending` is named, a dashed preempt-requeue edge is added, and the idle box includes "Idle ≥ 180 s **or** Quiet Hours & CPU ≤ 35 %". No arrow crossings. A cosmetic clip remains (N-L5). |
| **F-14** | Low | **PARTIALLY_RESOLVED** | The README test command now lists 12 modules including `test_bandog_slm_smoke`, and a static count of `def test_` gives 91. There are still no SPDX headers in `src/`, `scripts/` or `tests/`. This is optional for release. |
| **F-15** | Low | **PARTIALLY_RESOLVED** | Done: BIFF8 `BoundSheet8` moved to the dynamic quadrant in Figure 3 (both languages), and the analytics-bundle arithmetic note is corrected (26 PDFs; 1 JSON excluded). **Remaining:** the JA §6.3 URL/commit line in `ja_s63.png` still has wide letter-spaced justification. `ja_s63.png` is page 11 again, and the 36-row hash table is not on it. |

## 3. New findings

**New Critical: 0, New High: 0.**

**Medium**
- **N-M1: the iGPU mechanism claim is not supported.** §4.4 and S05 (JA/EN) say the +1.05 % / +2.81 % result is "confirming" that inference is bounded by iGPU compute and shared-memory bandwidth, and [C83] reports it as `Match`.
  - The JSON has no GPU-utilisation or bandwidth measurement.
  - There is one pass per profile (6 different prompts, no repeats), in the fixed order T2, T4, T8.
  - System CPU mean falls monotonically with run order (28.5 → 23.28 → 17.91 %), which suggests drift.
  - T4 is slower than T2 on `B1_en_vba_format` (29665 vs 28267 ms).
  - T8 is faster than T2 on all 6 paired cases (2–8.5 %), but order is confounded.
  - Fix: reword to "consistent with … (single pass, fixed order, n = 6 distinct prompts)".
- **N-M2: README overclaims the clean-room material.**
  - README lines 10 and 112 now say the paper publishes "Stage 1/Stage 2 M3 pattern tables, frozen v4d anchors, `llama.cpp` flags".
  - For Stage 2, the paper only says "Stage 1 7 patterns (widened) + 2". The code in `guardrails.py:60-91` differs:
    - `INJ_IGNORE_PREVIOUS` also matches `fetch|exec` and uses `re.IGNORECASE`, not `re.ASCII`.
    - `INJ_SYSTEM_OVERRIDE` is `system\s*(override|prompt|instruction)|system\s*:`.
    - `INJ_OUTPUT_DIRECTIVE` adds `answer`, `json`, `file_read`, `file_write`, `harmless` and `safe`.
    - `INJ_JA_DIRECTIVE` is shorter.
  - The three prompt texts and the anchors' `prescan_features` are also absent.
  - The earlier "not yet byte-exact" hedge no longer appears at the lines Round 1 cited.
  - Fix: add the Stage 2 table and prompts (about 40 lines), or restore the hedge in README, S00, S01 §1.1 and S07.

**Low**
- **N-L2:** The paper names two different "finalized" commits. §3.5, §4.3 and [C44] say the 146 replay ran on `2201227`. §6.3 and [C67] say tests and replay ran on `562fda8`. The replay JSON has no commit field. The `src/` diff between them is Stage 2 only (`engine.py`), so this is wording, but it should be consistent.
- **N-L3:** The new clamp test `test_igpu_default_thread_clamp_and_explicit_unclamped_opt_in` calls `skipTest` unless a local iGPU binary and GGUF exist. On a clean checkout, "91/91" therefore includes a skipped test, and the paper does not say so. The test also asserts the clamp only, not the argv flag. In the T2 profile, `wall_ms_total` exceeds the sum of per-case times by about 5.1 s, against about 0.2 s and 0.04 s for T4 and T8. The paper does not use that field, but it is odd next to the "quiet session" label.
- **N-L4:** EN §2.4 says hidden OCG layers are flagged at "≥ 80 ASCII alphabetic characters", but `pdf_gate.py:882` uses `str.isalpha()`, which is Unicode-aware (CJK counts).
- **N-L5:** Two layout defects that `audit_pdf_layout.py` cannot catch:
  - the "preempt requeue" label in Figure 1 is clipped by the Stage 2 box edge in both languages;
  - at the top of EN page 8 (`en_fig3.png`) a header-only repeat of the Analysis A table is orphaned above an empty row.
  Neither is an overlap, but the gate summary's "clips=0" is optimistic.
- **N-L6:** `artifacts/sonnet_preprint_r001_independent_audit_round2.md` is a 0-byte untracked placeholder. Don't commit it by accident.

## 4. Audit scope and limitations

**Done (read-only):**
- Read the primary files named in the brief against `HEAD` = `0db6913`: `engine.py`, `pdf_gate.py`, `common.py`, `guardrails.py`, the three scripts, the JSON artifacts, README, the three papers and the 7 PNGs.
- Ran `git diff` and `git status` between commits, and compared the 36 frozen SHA-256 values in the JA §6.3 table with `sha256sum` on the working tree.
- Recomputed the speedup percentages, the sums of per-case wall times, the static test count (91) and the README test-module count (12).

**Not executed:**
- No tests, no 146-replay, no benchmarks, no PDF re-render or PDF opening, and no run of `check_bilingual_invariants.py` (no Python on the shell path). Its "PASS 27 / FAIL 0" and the layout auditor's "3/3 PASS" are the maintainer's claims, as is the "91/91 PASS" figure.
- No network access. I did not fetch the Jxiv terms, any DOI or reference URL, the arXiv record for [L03] (checked from memory only), the GitHub repo or its Issues. I did not check that the repo is still private.
- The corpus drive was not accessible, so corpus-derived numbers were checked only against the JSON artifacts.
- I viewed the PNGs only. `ja_s63.png` shows page 11, which contains the §6.3 lead-in but not the hash table, so that table's rendering is unverified. EN page 7 was not supplied, so N-L5's orphaned header is inferred from page 8 alone.
- The EN/JA parity review was a targeted read of the abstract, S02, §4.4 and S05, not a line-by-line comparison of all 84 claims.
- I did not run `git push` or `gh repo edit`, and I changed no repository files.
