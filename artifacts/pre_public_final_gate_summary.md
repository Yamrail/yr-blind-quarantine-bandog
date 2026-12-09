# Pre-Public Final Gate Summary — R001 Revised Trio (NO PUSH - Human Gate)

- **Date**: 2026-12-09 JST
- **Repository**: `Yamrail/yr-blind-quarantine-bandog` (**private**, `isPrivate == true`)
- **Code Baseline Commit (`BASE_COMMIT_SHA`)**: `220122769d549c835c1a22d141337514f9653103`
- **License**: `GNU AGPL-3.0-only` (SPDX: `AGPL-3.0-only`, Issue #7 closed)
- **Push / Visibility Guard**: `git push` and `gh repo edit --visibility public` were **NOT executed** (waiting for human approval).

## QA Gate Results

| Gate | Result |
| :-- | :-- |
| Unit/regression tests (`BASE_COMMIT_SHA`) | **90 / 90 PASS** (12 files, `unittest discover -s tests`) |
| 146-specimen replay (`YR_CORPUS_ROOT` = `G:\マイドライブ\BanDog_Corpus_Archive`) | **0 crashes**, **0 early clean-exposure violations**, **0/36 blind-log leaks**; exit dist `{0: 128, 10: 8, 11: 4, 12: 4, 13: 2}` (100% per-specimen identical to `6aa37b0`); Total `99116.58 ms`, Mean `678.88 ms`, Median p50 `99.82 ms`, `>1000 ms` spikes `29` (15 PDF, 14 ARCHIVE_ZIP; 0 Office/Excel); Stage 1 deterministic resolution `146/146` (`100.0%`) |
| Known-issue GitHub Issues (private repo) | **Issue #7 closed** (`GNU AGPL-3.0-only` finalized); **7 open issues** (#1–#6, #8), all fail-closed |
| Primary literature verification (S08) | **25 verified primary references** (`[L01]`–`[L25]`, verified 2026-12-09) + 3 self-citations (`[S001]`–`[S003]`); `title only` = **0** |
| `scripts/check_bilingual_invariants.py` | **PASS 27 / FAIL 0** (82 claims `[C01]`–`[C82]`, 157 tag occurrences, 114 blocks, 87 primary values over 21 claims = 100%, 34 frozen-file SHA-256 = 100%, Appendix A 82/82, Appendix B 23/23, metadata & zero personal paths) |
| Tectonic 0.17.0 PDF build (external binary, TikZ 3 figures) | **3/3 built cleanly** (no TeX intermediates in repo; `hyperref` in `draft` mode; S06.3 all 34 SHA-256 hashes unbroken single-line) |
| PDF text extraction & zero-defect typography check | **0 occurrences** of `1stat`, `1lama`, `Iが作成`, `ペンチマーク`, `派生值`, `%%E0F`, `2.24箱`, `??`, `Missing character`, `【著者記入】`, `[Author to complete]`, `title only`, `U+FFFD`, or OS user path; **34/34 frozen SHA-256** extracted continuously in JA & EN PDFs |
| BanDog self-quarantine (`pdf_gate` & `router`) | **3/3 Exit 0** (`flags=[]`, 0 false positives) |
| Stray & personal-path hygiene | `STRAY: []`; zero `__pycache__`, zero TeX intermediates, zero personal user paths |

## Jxiv Trio PDF Details

| PDF | Pages | Bytes | `U+FFFD` | Typography/Defect Hits | Frozen SHA-256 Extracted | BanDog Self-Quarantine (`pdf_gate` / `router`) | SHA-256 |
| :-- | --: | --: | --: | --: | --: | :-- | :-- |
| `paper/BANDOG_JA_R001.pdf` | 18 | 413,301 | 0 | 0 | 34 / 34 | **Exit 0 / Exit 0** | `c43b5f0ffdb908c3579a8a77e864b1d70d1074821466eb8b7b552f20dd661579` |
| `paper/BANDOG_EN_R001.pdf` | 19 | 178,807 | 0 | 0 | 34 / 34 | **Exit 0 / Exit 0** | `16c720ae615d8b7edd6c0baad688361b53fb9610c9e920e43373a17a609f6ad2` |
| `paper/BANDOG_JA_EN_Alignment_R001.pdf` | 7 | 253,759 | 0 | 0 | N/A | **Exit 0 / Exit 0** | `50132b425ae62c512c4aca79a6d535930f0695068822c5d22689e7907fec5795` |

## Additional Deliverable SHA-256

| File | Bytes | SHA-256 |
| :-- | --: | :-- |
| `paper/BANDOG_JA_R001.md` | 82,880 | `ca8d7d619de20f50423cdac8b89eb14e979fb8a852e7a85adde83849e1be2977` |
| `paper/BANDOG_EN_R001.md` | 75,281 | `504c895b56cb5407e9ffddeafda6cfbe61681d1ce2bbf1d668c227cf76c5cb81` |
| `paper/BANDOG_JA_EN_Alignment_R001.md` | 39,568 | `db3dff0870c0b91cdb65c0563955c9fa422757ab6a1d02e5d28d7398aba5399c` |
| `artifacts/preprint_r001_analytics_bundle.json` | 17,000 | `b5791b0ede55bdd5b8c4ebd34136d68e0893e38673421fdf81a55f534b77c1dd` |
| `artifacts/full_146_replay_report_prepublic.json` | 63,891 | `310dfced62f096110647da8b0cda475778439242e7dd6bb67722e88447b3078d` |

## Human Approval Commands (Execute Only After Final Human Review)

```powershell
# 1. Verify local commit log and clean working tree
git log -n 3 --oneline
git status

# 2. Push to GitHub (human gate)
git push origin main

# 3. Switch repository visibility to public (human gate)
gh repo edit Yamrail/yr-blind-quarantine-bandog --visibility public --accept-visibility-change-consequences
```
