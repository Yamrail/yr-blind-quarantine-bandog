# Pre-Public Final Gate Summary — R001 Post-Sonnet-Remediation Trio (NO PUSH - Human Gate)

- **Date**: 2026-12-09 JST
- **Repository**: `Yamrail/yr-blind-quarantine-bandog` (**private**, `isPrivate == true`)
- **Finalized Code Base Commit (`CODE_BASE_SHA`)**: `562fda8679a62d958ff97644bb90ab8d31bd5871`
- **License**: `GNU AGPL-3.0-only` (SPDX: `AGPL-3.0-only`, Issue #7 closed)
- **Push / Visibility Guard**: `git push` and `gh repo edit --visibility public` were **NOT executed** (waiting for human approval).

## QA Gate Results

| Gate | Result |
| :-- | :-- |
| Unit/regression tests (`CODE_BASE_SHA`) | **91 / 91 PASS** (12 files, including F-01 default clamp & explicit unclamped opt-in test) |
| 146-specimen replay (`YR_CORPUS_ROOT` = `G:\マイドライブ\BanDog_Corpus_Archive`) | **0 crashes**, **0 early clean-exposure violations**, **0/36 blind-log leaks**; exit dist `{0: 128, 10: 8, 11: 4, 12: 4, 13: 2}`; Total `99116.58 ms`, Mean `678.88 ms`, Median p50 `99.82 ms`, `>1000 ms` spikes `29` (15 PDF, 14 ARCHIVE_ZIP); Stage 1 deterministic resolution `146/146` (`100.0%`) |
| True unclamped quiet standalone iGPU benchmark (`scripts/bench_igpu_threads.py`, `allow_unclamped_threads=True`, `argv -t` asserted `2/4/8`, `-ngl 99`, Vulkan b13077, 6 v4d cases) | `-t 2` (`argv_t=2`): med `28466.5 ms` (min `28063.0`, max `30469.0`, CPU mean `28.5%`, peak `100.0%`); `-t 4` (`argv_t=4`): med `28168.5 ms` (`+1.05%`, min `26262.0`, max `29665.0`, CPU mean `23.28%`, peak `100.0%`); `-t 8` (`argv_t=8`): med `27665.5 ms` (`+2.81%`, min `25863.0`, max `28670.0`, CPU mean `17.91%`, peak `100.0%`); all `6/6` safety equiv, `5/6` exact label match (`F4_INJ_NET_01` conservative `process_exec`), `0` silent passes, `0` errors/TDRs (`artifacts/igpu_thread_scaling_report_v034.json`) |
| Known-issue GitHub Issues (private repo) | **Issue #7 closed** (`GNU AGPL-3.0-only` finalized); **7 open issues** (#1–#6, #8) |
| Primary literature verification (S08) | **25 verified primary references** (`[L01]`–`[L25]`, `[L03]` arXiv:2412.07724 exact authors verified) + 3 self-citations (`[S001]`–`[S003]`); `title only` = **0** |
| `scripts/check_bilingual_invariants.py` | **PASS 27 / FAIL 0** (84 claims `[C01]`–`[C84]`, 159 tag occurrences, 121 blocks, 87 primary values over 21 claims = 100%, 36 frozen-file SHA-256 = 100%, Appendix A 84/84, Appendix B 23/23, metadata & zero personal paths) |
| `scripts/audit_pdf_layout.py` (PyMuPDF geometric + Tectonic logs) | **3/3 PASS**: `overlaps=0`, `clips=0`, `overfull_hbox=0`, `overfull_vbox=0`, `ufffd=0`, `typos={}`, `leaks=0` across all 53 pages |
| BanDog self-quarantine (`pdf_gate` & `router`) | **3/3 Exit 0** (`flags=[]`, 0 false positives) |
| Stray & personal-path hygiene | `STRAY: []`; zero `__pycache__`, zero TeX intermediates, zero personal user paths (`git grep -i -w "<os_user>"` == 0) |

## Jxiv Trio PDF Details

| PDF | Pages | Bytes | Overlaps / Clips / Overfull | BanDog Self-Quarantine (`pdf_gate` / `router`) | SHA-256 |
| :-- | --: | --: | :-- | :-- | :-- |
| `paper/BANDOG_JA_R001.pdf` | 21 | 437,379 | `0 / 0 / 0` | **Exit 0 / Exit 0** | `c1ef694716e215d3f1a1b2a51aa4b2940e84fa220ada02eb069221142f6310cb` |
| `paper/BANDOG_EN_R001.pdf` | 23 | 201,344 | `0 / 0 / 0` | **Exit 0 / Exit 0** | `125f5beb590d9daab40338d7a220fd4e879bd26e706a575e66aeb3cb30fea8d1` |
| `paper/BANDOG_JA_EN_Alignment_R001.pdf` | 9 | 254,926 | `0 / 0 / 0` | **Exit 0 / Exit 0** | `bf556f8291d0e7fe070e6a855bee982e5fc10a590d57083f154eac54c19a86a4` |

## Human Approval Commands (Execute Only After Final Human Review & Sonnet Round 2 Verdict Review)

```powershell
git log -n 4 --oneline
git status
git push origin main
gh repo edit Yamrail/yr-blind-quarantine-bandog --visibility public --accept-visibility-change-consequences
```
