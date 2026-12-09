# Pre-Public Final Gate Summary — R001 Layout-Overhauled & Quiet iGPU Benchmarked Trio (NO PUSH - Human Gate)

- **Date**: 2026-12-09 JST
- **Repository**: `Yamrail/yr-blind-quarantine-bandog` (**private**, `isPrivate == true`)
- **Code Baseline Commit (`BASE_COMMIT_SHA`)**: `220122769d549c835c1a22d141337514f9653103`
- **License**: `GNU AGPL-3.0-only` (SPDX: `AGPL-3.0-only`, Issue #7 closed)
- **Push / Visibility Guard**: `git push` and `gh repo edit --visibility public` were **NOT executed** (waiting for human approval).

## QA Gate Results

| Gate | Result |
| :-- | :-- |
| Unit/regression tests (`BASE_COMMIT_SHA`) | **90 / 90 PASS** (12 files, `unittest discover -s tests`) |
| 146-specimen replay (`YR_CORPUS_ROOT` = `G:\マイドライブ\BanDog_Corpus_Archive`) | **0 crashes**, **0 early clean-exposure violations**, **0/36 blind-log leaks**; exit dist `{0: 128, 10: 8, 11: 4, 12: 4, 13: 2}`; Total `99116.58 ms`, Mean `678.88 ms`, Median p50 `99.82 ms`, `>1000 ms` spikes `29` (15 PDF, 14 ARCHIVE_ZIP); Stage 1 deterministic resolution `146/146` (`100.0%`) |
| Quiet standalone iGPU helper-thread benchmark (`-ngl 99`, Vulkan b13077, 6 v4d cases) | `-t 2`: med `26679.5 ms` (min `25665.0`, max `27873.0`, CPU mean `36.92%`, peak `100.0%`); `-t 4`: med `27767.5 ms` (`-4.08%`, CPU mean `39.32%`, peak `100.0%`); `-t 8`: med `26180.0 ms` (`+1.87%`, CPU mean `19.99%`, peak `100.0%`); all `6/6` v4d, `0` silent passes, `0` errors/TDRs (`artifacts/igpu_thread_scaling_report_v034.json`) |
| Known-issue GitHub Issues (private repo) | **Issue #7 closed** (`GNU AGPL-3.0-only` finalized); **7 open issues** (#1–#6, #8), all fail-closed |
| Primary literature verification (S08) | **25 verified primary references** (`[L01]`–`[L25]`, verified 2026-12-09) + 3 self-citations (`[S001]`–`[S003]`); `title only` = **0** |
| `scripts/check_bilingual_invariants.py` | **PASS 27 / FAIL 0** (84 claims `[C01]`–`[C84]`, 159 tag occurrences, 116 blocks, 87 primary values over 21 claims = 100%, 35 frozen-file SHA-256 = 100%, Appendix A 84/84, Appendix B 23/23, metadata & zero personal paths) |
| `scripts/audit_pdf_layout.py` (PyMuPDF geometric + Tectonic logs) | **3/3 PASS**: `overlaps=0`, `clips=0`, `overfull_hbox=0`, `overfull_vbox=0`, `ufffd=0`, `typos={}`, `leaks=0` across all 52 pages |
| BanDog self-quarantine (`pdf_gate` & `router`) | **3/3 Exit 0** (`flags=[]`, 0 false positives) |
| Stray & personal-path hygiene | `STRAY: []`; zero `__pycache__`, zero TeX intermediates, zero personal user paths (`git grep -i -w "<os_user>"` == 0) |

## Jxiv Trio PDF Details

| PDF | Pages | Bytes | Overlaps / Clips / Overfull | BanDog Self-Quarantine (`pdf_gate` / `router`) | SHA-256 |
| :-- | --: | --: | :-- | :-- | :-- |
| `paper/BANDOG_JA_R001.pdf` | 20 | 416,435 | `0 / 0 / 0` | **Exit 0 / Exit 0** | `651351249ef8572954d898deca56a6bb14035f64df5053ed6b2f1859b9854be8` |
| `paper/BANDOG_EN_R001.pdf` | 21 | 181,241 | `0 / 0 / 0` | **Exit 0 / Exit 0** | `98c17ece3524b7d83fe59ad6137cb093a9af3aaacc0458377b42ac1c55fe9aac` |
| `paper/BANDOG_JA_EN_Alignment_R001.pdf` | 11 | 257,797 | `0 / 0 / 0` | **Exit 0 / Exit 0** | `f11ab80511013ae2f674d3734090d48376353e5bf0242d4971dbc4a9d0c6ed05` |

## Human Approval Commands (Execute Only After Final Human Review & Sonnet Verdict Review)

```powershell
git log -n 4 --oneline
git status
git push origin main
gh repo edit Yamrail/yr-blind-quarantine-bandog --visibility public --accept-visibility-change-consequences
```
