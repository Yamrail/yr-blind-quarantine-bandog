# Pre-Public Final Gate Summary (NO PUSH - human gate)

Date: 2026-12-09. Repository state: **private** (`isPrivate == true`), nothing pushed, no commit created. `git push` and `gh repo edit --visibility public` were not executed.

| Gate | Result |
| :-- | :-- |
| Unit/regression tests | **90 / 90 PASS** (12 files; 46 prior + 20 `test_sonnet_pre_public_fixes` + 24 `test_sieve_round2_independent`), `python -m unittest discover -s tests` with `PYTHONPATH=src` |
| 146-specimen replay (archived corpus, root via `YR_CORPUS_ROOT`) | 0 crashes, 0 clean-exposure violations, 0 blind-log leaks (0/36); per-specimen exit codes identical between pre-change `HEAD` and the working tree; distribution `{0:128, 10:8, 11:4, 12:4, 13:2}`. Note: the v0.3.2 report recorded 1 Exit 12; the 3 additional cases carry `PDF_STREAM_TRUNCATED` (cause not confirmed by re-running v0.3.2, see paper S05) |
| Sonnet pre-public audit (round 1) | 24 findings (5 High / 11 Medium / 8 Low): 21 fixed, 3 contained known issues (F-09, F-20, F-22), 0 rebutted |
| SIEVE round 2 (independent) | 2 additional defects found and fixed (post-claim `PermissionError` stranding; BIFF8 macro-sheet raw scan); 24 tests |
| Sonnet round 2 (3 passes) | Pass 1: 0 Critical / 2 High, NO-GO; pass 2: 1 High, NO-GO; pass 3: **Critical 0 / High 0 / GO**. The verifier read static code only |
| Known-issue GitHub Issues (private repo) | #1-#8 (BIFF8 XLM, unsigned receipts, heuristic VBA extractor, queue aging, OS file-share boundary, reproducibility docs, license decisions, schema-id) |
| Jxiv trio (JA canonical / EN secondary / alignment) | `paper/BANDOG_JA_R001.md`, `BANDOG_EN_R001.md`, `BANDOG_JA_EN_Alignment_R001.md` + PDFs; old single-draft `PREPRINT_BANDOG_BLIND_QUARANTINE.*`, `main.tex`, `references.bib` removed from the tree |
| `scripts/check_bilingual_invariants.py` | **PASS 27 / FAIL 0**: tag sequence, numbers/dates/SHA-256/URLs/DOIs, block structure, 70 claims = Appendix A 1:1 (missing 0, duplicate 0, extra 0), 87 primary values over 21 claims = `artifacts/*.json` (100 %), 34 frozen-file SHA-256 match, metadata, no personal paths |
| PDF build | Tectonic 0.17.0 (binary and cache outside the repo), XeTeX with CJK fonts (Yu Mincho / Yu Gothic), `hyperref` in `draft` mode (no link annotations), no TeX intermediates in the repo; 0 `Missing character` warnings; only sub-7 pt Overfull warnings |
| BanDog self-quarantine of the 3 PDFs | **3/3 Exit 0**, no flags |
| STRAY scan | `STRAY: []` (only the ignored `tools/` directory with local llama.cpp binaries is untracked-ignored; no TeX intermediates, receipts or corpus files in the tree) |
| Personal-path scan | 0 hits for local user path / OS user name in tracked and untracked files and in `git log -p`; the corpus location appears only in the paper text, never in `src/`, `scripts/` or `tests/` |

## PDF details

| PDF | Pages | Bytes | `??` | U+FFFD | Self-quarantine exit |
| :-- | --: | --: | --: | --: | --: |
| `paper/BANDOG_JA_R001.pdf` | 13 | 411129 | 0 | 0 | 0 |
| `paper/BANDOG_EN_R001.pdf` | 15 | 132579 | 0 | 0 | 0 |
| `paper/BANDOG_JA_EN_Alignment_R001.pdf` | 6 | 236959 | 0 | 0 | 0 |

## SHA-256 of key deliverables

| File | SHA-256 |
| :-- | :-- |
| `paper/BANDOG_JA_R001.pdf` | `8e2d7d677124c3cc615e4438bc8fea5107a25caf573d738868bfe282023e7adb` |
| `paper/BANDOG_EN_R001.pdf` | `bb030bc3c9bfa1bf4fce06d80c2e6ee34c2560da4ba22d3bfed45184a8ee4eb0` |
| `paper/BANDOG_JA_EN_Alignment_R001.pdf` | `611c8c3da9a11e21c8c2daa74d9d0592f737f2c4a1d21ab6357e125abfa53a90` |
| `paper/BANDOG_JA_R001.md` | `232500fb8f7095e170ac7177318b890a20c3c41756af825e890ede583f583934` |
| `paper/BANDOG_EN_R001.md` | `69b7de39dc0021eae3e887aacbdda32d13fc580af53a213a462eb732424141a7` |
| `paper/BANDOG_JA_EN_Alignment_R001.md` | `e181da04f417888da62542b1859d5d3dda62362f6440a0700e3c40c3fb287961` |
| `scripts/check_bilingual_invariants.py` | `ee78fc28ab41ea6d0b74e2965a4434ea3024ceef76e8793cd1a8d0140390c2e8` |
| `src/yr_quarantine/daemon.py` | `87d3302d6875d5faac44e101666ab7ad822751e7fcac540d61f63c214e6efcd6` |
| `src/yr_quarantine/scheduler.py` | `11fd602035be032fdba59201c927258bb5d37fe7445933336adeb5d9f283f1bb` |
| `src/yr_quarantine/excel_gate.py` | `79c6fa12a19bca0b7eb0fa3eb89984098f1ea1ee47992c7564b0b50e5c913108` |
| `README.md` | `f44f367722f6a20848cf257ebf1dea419b6f51dc75f7125fff41bc2c8254d0b7` |
| `artifacts/full_146_replay_report_prepublic.json` | `310dfced62f096110647da8b0cda475778439242e7dd6bb67722e88447b3078d` |
| `artifacts/full_146_replay_report_head_baseline.json` | `a174ceae1368446e6176cead352bd4df82fb1f2f4a2a28e1abe3b76bf022a115` |
| `artifacts/sonnet_pre_public_audit_round1.md` | `67b7d50d6ba2ad24d8080cb305b208c0d96093cb70f663f94c88d8e092e44545` |
| `artifacts/sonnet_pre_public_rebuttal_and_fixes.md` | `2798b639833b5db0abd1bfc4a1cf930e12813600d1c21cf576d03db02014cb13` |
| `artifacts/sieve_round2_known_issues_report.md` | `ceff57a14f82c580023c62330444a97268c98194231c568002610be9bdea9150` |
| `artifacts/sonnet_pre_public_audit_round2_verdict.md` | `21e0c4fdbe89efa3ff50524f92375192d65112b7e0b775e53f5d1389b77ead92` |
| `tests/test_sonnet_pre_public_fixes.py` | `47d2f0afcce18ed275a6166a0012e958d84f56bcacbdc8b7ff6efeeab8dbfe5d` |
| `tests/test_sieve_round2_independent.py` | `a4ca36c20921197967ed72e560648b5f50b58e67d9841c4b5d06b933cac76a5a` |

## Human steps (not executed by the assistant)

1. Review `paper/BANDOG_JA_R001.md` (canonical) and fill every `【著者記入】` field in S06: confirm the AI-tool list and scope, declare conflicts of interest personally, and confirm the final commit hash. The draft does not state that the author has reviewed it.
2. Re-fetch and verify the reference URLs (S08) and the Jxiv terms; the draft did not re-fetch them.
3. If anything in the frozen files changes, regenerate the trio and PDFs and re-run `python scripts/check_bilingual_invariants.py` (the frozen-file SHA-256 table is checked against the working tree).
4. Commit, push and switch visibility only after your own review:

```powershell
git add -A
git status
git commit -m "Pre-public hardening: audit F-01..F-24, SIEVE round 2, Jxiv trio (JA/EN/alignment)"
git push origin main
gh repo edit Yamrail/yr-blind-quarantine-bandog --visibility public --accept-visibility-change-consequences
```

5. Submit to Jxiv yourself; the assistant does not submit.
