# BanDog R001 Pre-Public Final Gate Summary (Typography, URL Links, Font Uniformity & Low-Resource/Zawgyi Revision)

- **Date**: 2026-12-09 JST
- **Repository**: `Yamrail/yr-blind-quarantine-bandog` (Private — Human Gate for `git push` and `--visibility public`)
- **Code Base Commit (`CODE_BASE_SHA`)**: `8fa82466bc9152519a9b6078a0a390527e222e9e`
- **License**: `GNU AGPL-3.0-only` (Issue #7 closed; 7 open Issues `#1`–`#6`, `#8`)
- **External Corpus Location**: `G:\マイドライブ\BanDog_Corpus_Archive` (Outside Git / Git 管理外)

## 1. Jxiv 3-Document Trio Deliverables (Verified in `paper/`)

| Document | Pages | Size (bytes) | SHA-256 | BanDog Self-Quarantine (`pdf_gate` / `router`) | Layout & Integrity Audit |
| :-- | --: | --: | :-- | :-- | :-- |
| `paper/BANDOG_JA_R001.pdf` | 25 | 478,285 | `d52e60979f1bd0c95372067e642187393dcfcb4460758dfb879950ac00396bc5` | `Exit 0` / `Exit 0` (`PDF_SURFACE_OPENACTION_INFO`, `PDF_SURFACE_URI_INFO`) | `PASS` (`body_pt=10.0`, `font_anom=0`, `uri_links=40`, `broken_uri=0`, `domain_brk=0`, `bidi_raw=0`, `empty_tbl_pg=[]`, `overlaps=0`, `clips=0`, `typos={}`) |
| `paper/BANDOG_EN_R001.pdf` | 26 | 237,831 | `a0055455077ec9da29c32f66a06f0c4076f1e71640df9fdc7db0b98158eb5920` | `Exit 0` / `Exit 0` (`PDF_SURFACE_OPENACTION_INFO`, `PDF_SURFACE_URI_INFO`) | `PASS` (`body_pt=10.0`, `font_anom=0`, `uri_links=39`, `broken_uri=0`, `domain_brk=0`, `bidi_raw=0`, `empty_tbl_pg=[]`, `overlaps=0`, `clips=0`, `typos={}`) |
| `paper/BANDOG_JA_EN_Alignment_R001.pdf` | 9 | 266,076 | `f81027d636144ffb8a62fe5308f3b9681eaae0f6667e40d8a9f5928bae4fe4b0` | `Exit 0` / `Exit 0` (`PDF_SURFACE_OPENACTION_INFO`) | `PASS` (`body_pt=10.0`, `font_anom=0`, `uri_links=0`, `broken_uri=0`, `domain_brk=0`, `bidi_raw=0`, `empty_tbl_pg=[]`, `overlaps=0`, `clips=0`, `typos={}`) |

## 2. Hard Gate Verification

- **Tectonic Compile Logs**: `overfull_hbox=0`, `overfull_vbox=0` across all 3 PDFs (PDF 1.4 uncompressed surface `/URI` annotations via `\special{pdf:minorversion 4}`).
- **Bilingual Invariants (`scripts/check_bilingual_invariants.py`)**: `PASS 27 / FAIL 0` (85 claims `[C01]`–`[C85]`, 25 external references `[L01]`–`[L25]`, 3 self-citations `[S001]`–`[S003]`, 32 URLs, 44 SHA-256s, 10 DOIs, 123 blocks, 36 frozen file SHA-256s 100% matched).
- **Regression Tests**: 91 / 91 PASS across 12 test modules (`src/` runtime behavior and primary JSON artifacts unchanged).
- **Path & Hygiene Audit**: `git grep -i -w "<os_user>"` == 0 hits; `STRAY: []`; `__pycache__` purged.
- **Content Additions & Root-Cause Fixes**:
  - Added S05 low-resource language (Burmese/Lao/Khmer) and non-standard Myanmar **Zawgyi** (`U+1000..U+109F`) limitations + future allowed-Unicode-script-block gate (`[C85]`, synced across JA, EN, Appendix A, and Alignment Table).
  - Eliminated `\scriptsize` font-size leak after `Algorithm 1` using `fvextra` `Verbatim[fontsize=\scriptsize,breaklines=true,breakanywhere=true]` + fence-aware Markdown block splitting (also eliminating all `¥b` yen-sign backslashes in Stage 1/2 M3 regex blocks).
  - Enabled clickable `hyperref` + `xurl` (`\url{...}`) links (40 JA / 39 EN), protected domain names via `\mbox{...}` (0 mid-domain breaks), rendered exit-code priority as `$13 > 11 > 10 > 12 > 0$`, fixed double headers and empty trailing table-header pages via `tabular` (<= 12 rows) + `longtable` `\bottomrule\endlastfoot`.

## 3. Human-Approval Commands (NOT Executed by AI)

```powershell
# 1. Push finalized local main branch after human review
git push origin main

# 2. Switch repository visibility to public only after human approval
gh repo edit Yamrail/yr-blind-quarantine-bandog --visibility public --accept-visibility-change-consequences
```
