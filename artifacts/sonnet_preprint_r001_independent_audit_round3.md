# BanDog R001 Jxiv trio: final read-only verification gate

**Target:** local `HEAD` = `8db9981f450d5d747ceb587b0a30e08d4d92f1a9`, code base `8fa8246`.
**Method:** I ran the invariants script and the layout audit directly, hashed the PDFs, and grepped the primary files. I changed no files.

## 1. Verdict table

| # | Check | Result | Evidence |
|---|---|---|---|
| 1a | MHLW `[L26]` numbers in JA and EN body | **PASS** | `BANDOG_{JA,EN}_R001.md:336` give 2,571,037 total, Vietnam 605,906 (23.6 %), Myanmar 163,311 (+42.5 %) and Brazil 134,645 (5.2 %). The as-of 2025-10, published 2026-01-30 wording is also there. |
| 1b | `[L26]` reference entry and URL | **PASS** | `:454` in both files carries `https://www.mhlw.go.jp/stf/newpage_68794.html`. |
| 1c | `[C86]` Latin-block gap | **PASS** | JA and EN `:336` and Appendix A `:547`, plus Alignment Part 3, state that diacritic-stripped Vietnamese (including Specified Skilled Workers) and Nikkei Portuguese sit wholly inside `Latin`. They also state that the current EN/JA rules do not address them. |
| 1d | `[C85]` low-resource, byte-fallback, Zawgyi | **PASS** | `:334` and Appendix A `:546` cover Burmese/Lao/Khmer bypass, UTF-8 byte-fallback token inflation and Zawgyi (`U+1000..U+109F`). The EN paragraph at `:336` lists allowed-script gating (Exit 11), non-standard encoding detection and multilingual benchmarks as future work. |
| 2 | `check_bilingual_invariants.py` | **PASS** | I ran it: `PASS 27 / FAIL 0`. It reports 86 claims (`C01`–`C86`), 26 `L`-tags, 3 `S`-tags and 87 primary values matching `artifacts/*.json`. `frozen-sha-JA` and `frozen-sha-EN` each show 36 files matching the working tree. |
| 3a | PDF SHA-256 vs `artifacts/pre_public_final_gate_summary.md` | **PASS** | All three match the summary's SHA-256 values: JA `e5fb1933…ca25de1ba`, EN `dbcfee62…5638f52`, Alignment `393f4622…c092f`. |
| 3b | Layout audit | **PASS** | I re-ran `audit_pdf_layout.py` on all three. Pages are 25, 27 and 9. Each has `body_pt=10.0`, `font_anom=0`, `broken_uri=0`, `domain_brk=0`, `bidi_raw=0`, `empty_tbl_pg=[]`, `overlaps=0`, `clips=0`, `ufffd=0`, `typos={}`. |
| 3c | Clickable URIs, including `[L26]` | **PASS** | JA has 42 links and EN has 40. Both contain `/URI(https://www.mhlw.go.jp/stf/newpage_68794.html)`. The Alignment PDF has none, which is expected. |
| 3d | `overfull_hbox` / `overfull_vbox` | **Not re-verified** | The `0 / 0` figure comes only from the summary's Tectonic log claim. No build logs were present and I did not rebuild. |
| 3e | Self-quarantine (`pdf_gate` / `router`) | **Not re-verified** | The summary reports Exit 0 / Exit 0 for each PDF. I did not re-run the gate. |
| 4a | Personal OS username leak | **PASS** | PDF raw bytes show 0 hits and PDF text shows 0 real hits. The only text match is "Re**sident** Daemon" (`EN.md:215`), a false positive. The only file hit in the repo is the untracked audit artifact `artifacts/sonnet_preprint_r001_independent_audit_round3.md`, which I did not open. It is not tracked and not part of the submission. |
| 4b | Corpus path notation | **PASS** | `G:\マイドライブ\BanDog_Corpus_Archive` is marked Outside Git / Git 管理外 in JA and EN `:281`, in `[C69]` and in the Alignment file. |
| 4c | License | **PASS** | `README.md:7` states GNU AGPL-3.0-only, and `LICENSE` is the AGPL text. |
| 4d | `src/` untouched since `8fa8246` | **PASS** | `git diff --name-only 8fa8246 HEAD` lists no `src/` path. The diff covers only 3 `.md`, 3 `.pdf` and the gate summary. |
| 4e | No-push human gate | **PASS** | The working tree is clean apart from the one untracked audit file. The paper describes the repository as private before release. I made no commits or pushes. |

## 2. Findings by severity

- **Critical:** none.
- **High:** none.
- **Medium:** none.
- **Low:**
  - **L-1: untracked file.** `artifacts/sonnet_preprint_r001_independent_audit_round3.md` is untracked and contains the OS username string. Keep it out of the commit and the public release, or sanitize it. It is not in the paper or the PDFs.
  - **L-2: items taken from the summary.** The Tectonic overfull counts and the `pdf_gate` / `router` exits are the summary's own claims. I did not independently regenerate them.
  - **L-3: one unverified field.** The `[L26]` figures are consistent across the JA body, the EN body, the appendices and the alignment file. The invariants script confirms that the numbers and URLs agree between the two languages. I did not fetch the MHLW page, so agreement with the official source is unconfirmed.

## 3. Verdict

Jxiv Submission & Public Release Verdict: GO

This is conditional on L-1 being handled at commit time, meaning the untracked artifact is not added to the release.

## 4. Scope limits

- I did not rebuild the PDFs or run Tectonic.
- I did not re-run the BanDog gate on the PDFs.
- I did not fetch the MHLW URL.
- I did not review the prose or the science beyond the items in this brief.
- I did not read the untracked Round 3 audit file.
- I ran the commands with the local Python 3.12, which was not on `PATH`.
- Plan mode was active and I wrote no plan file. This was a read-only audit with no implementation step, so I did not call ExitPlanMode.
