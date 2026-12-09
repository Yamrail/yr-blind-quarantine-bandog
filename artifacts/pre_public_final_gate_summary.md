# BanDog R001 Pre-Public Final Gate Summary (Latin-Block Limits, MHLW Stats, Typography & Font Uniformity)

- **Date**: 2026-12-09 JST
- **Repository**: `Yamrail/yr-blind-quarantine-bandog` (Private — Human Gate for `git push` and `--visibility public`)
- **Code Base Commit (`CODE_BASE_SHA`)**: `8fa82466bc9152519a9b6078a0a390527e222e9e`
- **License**: `GNU AGPL-3.0-only` (Issue #7 closed; 7 open Issues `#1`–`#6`, `#8`)
- **External Corpus Location**: `G:\マイドライブ\BanDog_Corpus_Archive` (Outside Git / Git 管理外)

## 1. Jxiv 3-Document Trio Deliverables (Verified in `paper/`)

| Document | Pages | Size (bytes) | SHA-256 | BanDog Self-Quarantine (`pdf_gate` / `router`) | Layout & Integrity Audit |
| :-- | --: | --: | :-- | :-- | :-- |
| `paper/BANDOG_JA_R001.pdf` | 25 | 483,785 | `e5fb1933575cdaa17f13dff592acd49f115b4d4be9f3c17fe3e9368ca25de1ba` | `Exit 0` / `Exit 0` (`PDF_SURFACE_OPENACTION_INFO`, `PDF_SURFACE_URI_INFO`) | `PASS` (`body_pt=10.0`, `font_anom=0`, `uri_links=42`, `broken_uri=0`, `domain_brk=0`, `bidi_raw=0`, `empty_tbl_pg=[]`, `overlaps=0`, `clips=0`, `typos={}`) |
| `paper/BANDOG_EN_R001.pdf` | 27 | 241,013 | `dbcfee62829f739f82e090eac9845114c0e928e32c3bf71ee1329427a5638f52` | `Exit 0` / `Exit 0` (`PDF_SURFACE_OPENACTION_INFO`, `PDF_SURFACE_URI_INFO`) | `PASS` (`body_pt=10.0`, `font_anom=0`, `uri_links=40`, `broken_uri=0`, `domain_brk=0`, `bidi_raw=0`, `empty_tbl_pg=[]`, `overlaps=0`, `clips=0`, `typos={}`) |
| `paper/BANDOG_JA_EN_Alignment_R001.pdf` | 9 | 269,755 | `393f46223dfa0f8d6abdc77d22a099cf54cb7818c43464b27f54ffee339c092f` | `Exit 0` / `Exit 0` (`PDF_SURFACE_OPENACTION_INFO`) | `PASS` (`body_pt=10.0`, `font_anom=0`, `uri_links=0`, `broken_uri=0`, `domain_brk=0`, `bidi_raw=0`, `empty_tbl_pg=[]`, `overlaps=0`, `clips=0`, `typos={}`) |

## 2. Hard Gate Verification

- **Tectonic Compile Logs**: `overfull_hbox=0`, `overfull_vbox=0` across all 3 PDFs (PDF 1.4 uncompressed surface `/URI` annotations via `\special{pdf:minorversion 4}`).
- **Bilingual Invariants (`scripts/check_bilingual_invariants.py`)**: `PASS 27 / FAIL 0` (86 claims `[C01]`–`[C86]`, 26 external references `[L01]`–`[L26]`, 3 self-citations `[S001]`–`[S003]`, 33 URLs, 44 SHA-256s, 10 DOIs, 124 blocks, 36 frozen file SHA-256s 100% matched).
- **Regression Tests**: 91 / 91 PASS across 12 test modules (`src/` runtime behavior and primary JSON artifacts unchanged).
- **Path & Hygiene Audit**: `git grep -i -w "<os_user>"` == 0 hits; `STRAY: []`; `__pycache__` purged.
- **Content Additions**:
  - S05 `[C85]`: Low-resource non-Latin languages (Burmese, Lao, Khmer), UTF-8 byte-fallback token inflation, and non-standard Myanmar **Zawgyi** (`U+1000..U+109F`).
  - S05 `[C86]` & S08 `[L26]`: MHLW Foreign Employment Status Summary (as of 2025-10, published 2026-01-30; `https://www.mhlw.go.jp/stf/newpage_68794.html`): 2,571,037 total foreign workers, #1 Vietnam 605,906 (23.6 %), Myanmar 163,311 (+42.5 % YoY), Brazil 134,645 (5.2 %); explicit Latin-block limitations for Vietnamese (including diacritic-stripped spellings) and Japanese-Brazilian Portuguese (Nikkei Portuguese with Japanese loanwords/code-switching).

## 3. Human-Approval Commands (NOT Executed by AI)

```powershell
# 1. Push finalized local main branch after human review
git push origin main

# 2. Switch repository visibility to public only after human approval
gh repo edit Yamrail/yr-blind-quarantine-bandog --visibility public --accept-visibility-change-consequences
```
