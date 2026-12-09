# Pre-Public Final Gate Summary — R001 Final Polish (NO PUSH - Human Gate)

- **Date**: 2026-12-09 JST
- **Repository**: `Yamrail/yr-blind-quarantine-bandog` (**private**, `isPrivate == true`)
- **Finalized Code Base Commit (`CODE_BASE_SHA`)**: `c19d4e6e7d99b8a2769099717bc507c6e3e46c72`
- **License**: `GNU AGPL-3.0-only` (SPDX: `AGPL-3.0-only`, Issue #7 closed)
- **Push / Visibility Guard**: `git push` and `gh repo edit --visibility public` were **NOT executed** (waiting for human approval).

## QA Gate Results

| Gate | Result |
| :-- | :-- |
| Unit/regression tests (`CODE_BASE_SHA`) | **91 / 91 PASS** (12 files, zero `src/` changes since 91/91 PASS) |
| 146-specimen replay (`YR_CORPUS_ROOT` = `G:\マイドライブ\BanDog_Corpus_Archive`) | **0 crashes**, **0 early clean-exposure violations**, **0/36 blind-log leaks**; exit dist `{0: 128, 10: 8, 11: 4, 12: 4, 13: 2}`; Total `99116.58 ms`, Mean `678.88 ms`, Median p50 `99.82 ms`, `>1000 ms` spikes `29` (15 PDF, 14 ARCHIVE_ZIP); Stage 1 deterministic resolution `146/146` (`100.0%`) |
| True unclamped quiet standalone iGPU benchmark (`scripts/bench_igpu_threads.py`, `argv -t` asserted `2/4/8`, `-ngl 99`, Vulkan b13077, 6 v4d cases) | `-t 2`: med `28466.5 ms` (`28063.0`–`30469.0`, CPU mean `28.5%`); `-t 4`: med `28168.5 ms` (`+1.05%`, CPU mean `23.28%`); `-t 8`: med `27665.5 ms` (`+2.81%`, CPU mean `17.91%`); all `6/6` safety equiv, `5/6` exact label match, `0` silent passes, `0` TDRs |
| Known-issue GitHub Issues (private repo) | **Issue #7 closed** (`GNU AGPL-3.0-only` finalized); **7 open issues** (#1–#6, #8) |
| `scripts/check_bilingual_invariants.py` | **PASS 27 / FAIL 0** (84 claims `[C01]`–`[C84]`, 159 tag occurrences, 122 blocks, 87 primary values over 21 claims = 100%, 36 frozen-file SHA-256 = 100%, Appendix A 84/84, Appendix B 23/23, metadata & zero personal paths) |
| `scripts/audit_pdf_layout.py` (PyMuPDF geometric + Tectonic logs) | **3/3 PASS**: `overlaps=0`, `clips=0`, `overfull_hbox=0`, `overfull_vbox=0`, `ufffd=0`, `typos={}`, `leaks=0` across all 53 pages; visual PNG check confirmed Fig 1 `preempt requeue` clearance & zero orphaned header on EN p8 |
| BanDog self-quarantine (`pdf_gate` & `router`) | **3/3 Exit 0** (`flags=[]`, 0 false positives) |
| Stray & personal-path hygiene | `STRAY: []`; zero `__pycache__`, zero TeX intermediates, zero personal user paths (`git grep -i -w "<os_user>"` == 0) |

## Jxiv Trio PDF Details

| PDF | Pages | Bytes | Overlaps / Clips / Overfull | BanDog Self-Quarantine (`pdf_gate` / `router`) | SHA-256 |
| :-- | --: | --: | :-- | :-- | :-- |
| `paper/BANDOG_JA_R001.pdf` | 21 | 440,310 | `0 / 0 / 0` | **Exit 0 / Exit 0** | `9f9ebbfe3d83bd4f1ac0811f8ea95a22274fb7210cc89e5f7d5cd27ed54e3671` |
| `paper/BANDOG_EN_R001.pdf` | 23 | 210,640 | `0 / 0 / 0` | **Exit 0 / Exit 0** | `179211c99cf9a7837be3dbbcbd74892a3dc1cf44121d4ee424990e0cfdd35ab4` |
| `paper/BANDOG_JA_EN_Alignment_R001.pdf` | 9 | 255,386 | `0 / 0 / 0` | **Exit 0 / Exit 0** | `4857fc7baa2226a4f0365c78358d8156703d9516870056482af4de5daaaa2c72` |

## Human Approval Commands (Execute Only After Final Human Review & Sonnet Round 3 GO Confirmation)

```powershell
git log -n 4 --oneline
git status
git push origin main
gh repo edit Yamrail/yr-blind-quarantine-bandog --visibility public --accept-visibility-change-consequences
```
