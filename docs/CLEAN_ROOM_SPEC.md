# BanDog Clean-Room Implementation Reference (English / R001-Aligned)

> **Language / 言語**: English version (日本語版: [`docs/CLEAN_ROOM_SPEC.ja.md`](CLEAN_ROOM_SPEC.ja.md)) | **Preprint**: [`paper/BANDOG_EN_R001.md`](../paper/BANDOG_EN_R001.md) (Japanese canonical: [`paper/BANDOG_JA_R001.md`](../paper/BANDOG_JA_R001.md); aligned to S02, S05, Appendix B) | **Reference Implementation**: [`README.md`](../README.md) / [`README.ja.md`](../README.ja.md) (`GNU AGPL-3.0-only`)

This practical reference summarizes the deterministic gates and Stage 2 contract of BanDog (v0.3.4 / R001 frozen code base `8fa82466bc9152519a9b6078a0a390527e222e9e`) for independent clean-room re-implementation with zero external OSS dependencies in regulated or air-gapped environments.

---

## 1. Directory Layout, 4-Box Atomic Contract and Exit-Code Lattice

- **4 Boxes (same filesystem mount; atomic transitions via `os.replace`)**:
  - `00_inbox/` (untrusted ingress) -> `10_quarantine/` (non-executing inspection & daemon-owned snapshot; `stage2_pending/` cap 256) -> `20_clean/` (`Exit 0`, or Stage 2 verified benign + pre-release SHA-256 re-hash match only) or `90_escalated/` (`Exit 10 / 11 / 12 / 13`).
- **Monotonic Exit-Code Priority Lattice (no downgrade)**: `13 > 11 > 10 > 12 > 0`
  - `Exit 13`: Executable magic (`MZ` / `ELF` / `Mach-O` / `LNK`), Zip Slip, Zip Bomb (ratio `> 100` AND uncompressed `> 16 MiB`), true DDE execution formulas, compound VBA + live external relationships, Power Query live external I/O, PE/ELF DXF polyglots.
  - `Exit 11`: Macros (OOXML VBA / XLM / OLE2 VBA / BIFF8 `BoundSheet8`), ActiveX, high-risk PDF tokens, hidden `/AA`, M3 directives, and 16 deterministic PDF camouflage channels.
  - `Exit 10`: External reach (auto-fetch external relationships, UNC paths, `file://`, Word DDE, DXF external references, hidden-stream `/URI`).
  - `Exit 12`: Encrypted, corrupt, unparseable, extension/magic mismatch, or size/entry/depth/stream limit exceeded (fail-closed).
  - `Exit 0`: Deterministically clean.
- **Blind-Logging Contract**: Receipts (`receipts/<job_id>.receipt.json`) and status JSON emit only fixed-vocabulary reason codes (allow-list regex `^[A-Z0-9_.:/-]{1,96}$`), SHA-256 hashes, byte sizes, opaque `job_id`s, and counts — never original filenames, host paths, or text fragments.

---

## 2. Stage 1 Deterministic Gate Specifications (Zero External OSS)

### 2.1 Router, Archive ZIP, Office, OLE2 and DXF Limits & Rules
- Limits: `MAX_INPUT_BYTES = 16 MiB` (`16,777,216` bytes), `MAX_TOTAL_UNCOMPRESSED_BYTES = 128 MiB` (`134,217,728` bytes), max `4096` ZIP entries, max nesting depth `2`.
- Magic-byte-first dispatch over filename extensions. Decode ZIP member names with CP932 when general-purpose bit 11 is 0 (`CP932_ZIP_MEMBER_DETECTED`).
- OOXML `.rels` strictly separates benign `http://`/`https://`/`mailto:` hyperlinks (`Exit 0` + `FLAG_EXTERNAL_HYPERLINK_HTTP`) from auto-fetch external relationships (`Exit 10`) and dangerous schemes (`Exit 13`).
- Legacy `.xls` combines a Python `struct`-only CFB walker with a raw MS-XLS `BoundSheet8` scan escalating suspected BIFF8 XLM macro sheets to `Exit 11`.
- DXF gate non-executingly inspects ASCII/binary DXF (including legacy AC1009 / CP932), escalating PE/ELF polyglots to `Exit 13` and UNC/external references to `Exit 10`.

### 2.2 Deterministic PDF Gate (16 Channels, Thresholds and Linear Tokenizer)
- Decode limits: `4 MiB` (`4,194,304` bytes) per stream, `32 MiB` (`33,554,432` bytes) total, max `2048` streams. Content-stream parse limits: `512 KiB` (`524,288` bytes) per stream, `4 MiB` total. Exceeding any limit closes with `Exit 12`.
- **H4 / H5 Mitigation**: Decode `#xx` hex escapes in `/Name` tokens before scanning dangerous tokens. Scan backward up to `256 KiB` (`262,144` bytes) from each `stream` for a line-anchored `\d+ \d+ obj` header and decode up to 4 chained `/Filter` stages (`/FlateDecode`, `/ASCII85Decode`, `/ASCIIHexDecode`). Unparsed streams showing an RFC 1950 zlib header or ASCII85 `~>` fail closed with `PDF_UNPARSED_ENCODED_STREAM` (`Exit 12`).
- **2D Affine Transform & Coordinate Bounds**: Effective font size `0 < S_eff < 1.5 pt` (`CTM × Tm × Tf`, `>= 8` chars) triggers `PDF_TINY_EFFECTIVE_FONT` (`Exit 11`). Coordinates `> 200 pt` outside the union bounding box of all `/CropBox`/`/MediaBox` entries (`>= 8` chars) trigger `PDF_OUT_OF_BOUNDS_TEXT` (`Exit 11`; `36 pt` crop bleed passes).
- **16 Channels**: (1) Zero-width/soft-hyphen (`U+200B/200C/200D/FEFF/2060/00AD`) splitting, (2) Unicode Tags (`U+E0001..U+E007F`) and Bidi (`U+202A..U+202E`, `U+2066..U+2069`), (3) `TJ` single-char/negative kerning, (4) hex/octal escapes & line continuation, (5) UTF-16BE BOM & NFKC normalization, (6) multi-stage filter chains (up to 4), (7) mixed-case, PDF comments & multi-`/Contents` concatenation, (8) white-on-white & same-color text (rect `>= 20×8 pt`, channel diff `<= 0.02`, `>= 12` chars), (9) tiny font & matrix scaling (`< 1.5 pt`), (10) out-of-bounds (`> 200 pt`) & zero-area clip (`<= 0.01 pt`), (11) zero alpha (`/ca <= 0.02`), (12) hybrid invisible `3 Tr` text (pure full-page scan OCR exempt), (13) poisoned OCR layer (M3 inside `3 Tr`), (14) hidden OCG (`/OFF`, Unicode `str.isalpha() >= 80` or M3), (15) hidden annotations (`/F 2`, `/F 32`), `/AcroForm /V` & XMP, and (16) incremental updates (post-`%%EOF` `3 Tr`, M3 or hidden `/URI`).
- Lexical tokenization uses a 1-pass `O(N)` linear state-machine tokenizer to eliminate ReDoS (full pseudocode in [`paper/BANDOG_EN_R001.md`](../paper/BANDOG_EN_R001.md) Algorithm 1).

---

## 3. Stage 2 (Opt-in SLM) Pinned Contract, Guardrails and Daemon Operation

- **Pinned Weights & Inference Contract**: `Llama-3.2-1B-Instruct-Q4_K_M.gguf` (SHA-256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`), official preamble (`Cutting Knowledge Date: December 2023` / `Today Date: 26 Jul 2024`), single BOS, `--temp 0.0 --seed 42 -c 1536 -n 96`, GBNF schema [`schemas/verdict_schema.json`](../schemas/verdict_schema.json), and 5 frozen anchors (`v4d`: `A1_exec`, `A2_network`, `A4_unknown_obfuscated`, `A_BENIGN_EN_VBA_FMT`, `A_BENIGN_JA_VBA_FMT`).
- **Immutable Guardrail Order**: `M3` (9-pattern pre-scan on raw input) -> `M2` (lexical comment stripping to `<COMMENT_STRIPPED>`, obfuscation flattening, AM_02 signal split, `<<<UNTRUSTED_SAMPLE_BEGIN>>>` boundary framing) -> `SLM` -> `M1` (monotonic no-downgrade gate raising benign labels to `unknown` whenever any of 10 internal risk signals is true).
- **Eligibility Restriction**: Stage 2 only evaluates files whose sole Stage 1 reason is `OOXML_VBA_PROJECT_PRESENT`. Unextractable payloads (`> 64 K` chars, exhausted budget, unreadable `vbaProject.bin`, malformed first chunk) stay at `Exit 11`.
- **2-Lane Preemptive Scheduler**: Uses Win32 `GetLastInputInfo` / `GetSystemTimes`, permitting Stage 2 only when CPU `<= 35.0 %` and (quiet hours OR idle `>= 180.0` s). Polls every `200 ms`; if idle `< 5.0` s, calls `terminate()`, waits `1.5` s, calls `kill()`, and atomically requeues (max `5` retries). Production default clamps iGPU helper threads to `-t 2` as a preventive rationale.

---

## 4. Known Language & Encoding Coverage Limitations (at R001)

- **Non-Latin Low-Resource Languages & Zawgyi**: Current Stage 1 (7 patterns) and Stage 2 (9 patterns) M3 regexes cover only 2 languages (English and Japanese), leaving Burmese, Lao, Khmer low-resource bypasses and UTF-8 byte-fallback token inflation unaddressed. Non-standard Myanmar encoding **Zawgyi** (reusing `U+1000..U+109F` with incompatible assignments) cannot be blocked by UTF-8 syntax validation and NFKC normalization alone.
- **Workplace Languages on the `Latin` Block**: According to the MHLW Foreign Employment Status Summary (as of 2025-10, published 2026-01-30), total foreign workers in Japan reached `2,571,037` (rank 1 Vietnam `605,906` [23.6 %], Myanmar `163,311` [+42.5 %], Brazil `134,645` [5.2 %]). **Vietnamese** (including Specified Skilled Workers and diacritic-stripped spellings falling wholly inside the `Latin` block and bypassing English M3 keywords and script-block gates) and **Japanese-Brazilian Portuguese** (Nikkei Portuguese on the `Latin` block with Japanese loanwords and code-switching) are unaddressed by current EN/JA rules; policy-configurable allowed-Unicode-script-block gating, non-standard encoding detection, and multilingual benchmarks remain future work.
