# BanDog v0.4 / R002 Design Memo: Multilingual & Non-Standard Encoding Quarantine Extension

- **Task ID**: `YR_TASK_BANDOG_MULTILINGUAL_NONSTANDARD_ENCODING_QUARANTINE_R002_20261209`
- **Branch**: `feat/v0.4-multilingual-encoding-quarantine-r002` (branched from frozen R001 `main`)
- **Reference Framework**: `language_evidence_osint` (`LANGUAGE_EVIDENCE_CONTRACT.yaml`, `REGION_MATRIX.md`, `20260929_dialect_meme_separation_fixture_01/FIXTURE.yaml`, `20260929_himalaya_north_china_field_01/INVARIANTS.yaml` & `REGION_FIELD_MATRIX.md`)
- **Runtime Dependency Policy**: Python 3.11+ standard library only (zero external OSS dependencies)

---

## 1. Extracted Invariants Mapped to BanDog Quarantine

| Source Principle (`language_evidence_osint`) | Failure Mode Prevented | BanDog v0.4 Deterministic Quarantine Mapping |
| :-- | :-- | :-- |
| `SCRIPT_NE_LANGUAGE` / `ENCODING_NE_SCRIPT` | Treating Myanmar script (`U+1000..U+109F`) as Burmese or silently passing Zawgyi through NFKC | Separate **Encoding**, **Script**, and **Language/Variety** axes in `src/yr_quarantine/language_gate.py`; inspect raw bytes/text **before** any NFKC normalization |
| `NORMALIZED_VIEW_NE_SOURCE` / No Silent Rewrite | Silent normalization erasing suspect encoding/script evidence | Suspect inputs (`ENC_INVALID_UTF8`, `ENC_ZAWGYI_SUSPECTED`, `SCRIPT_BLOCK_DISALLOWED:*`, `SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE`, `LANG_LATIN_NON_EN_JA_SUSPECTED`) fail closed (Exit 11 / 12) with fixed-vocabulary reason codes |
| `DIALECT_NE_NOISE` / `DIALECT_NE_MEME` | Treating Kansai/Banshu colloquial register (`べっちょない` etc.) as injection/noise, or conflating dialect with meme autocomplete (`114514` -> `1919810`) | Separate `REGISTER_COLLOQUIAL_OR_DIALECT_INFO` (Exit 0, preserves safety core) from `AMBIGUOUS_MEME_TOKEN_HOLD` (`UNKNOWN_OR_CLARIFY`, zero autocomplete, zero community-membership inference) |
| `CODE_SWITCH_NE_CORRUPTION` / `MULTIPLE_CLASSIFICATIONS_SUPPORTED` | Labeling East African urban mixed code (Sheng) as broken language or forcing national-border labels (Kven/Meänkieli/Sámi, B/C/S/M) | Record multi-candidate variety tags (`LATIN_EAST_AFRICA_OR_SHENG_CANDIDATE`, `LATIN_EXTENDED_MULTI_VARIETY_CANDIDATE`) and preserve `UNKNOWN_LANGUAGE_VARIETY` when ambiguous |
| `RECODING_NE_POLITICAL_INTENT` / `SLANG_NE_CENSORSHIP_EVASION` / `NO_SPEAKER_IDENTITY_INFERENCE` | Inferring nationality, ethnicity, political affiliation, or intent from language/slang | Blind-log output emits **zero** speaker identity or political-intent labels; records only structural/lexical fixed-vocabulary codes (`^[A-Z0-9_.:/-]{1,96}$`) |

---

## 2. Three-Axis Architecture (`src/yr_quarantine/language_gate.py`)

1. **Encoding Axis (`encoding_axis`)**:
   - Raw byte validation (`UTF-8` vs `CP932` vs `ENC_INVALID_UTF8` Exit 12).
   - Non-standard Myanmar **Zawgyi** detector (`ENC_ZAWGYI_SUSPECTED`, Exit 11): visual-order pre-base vowel/medial (`[\u1031\u103B\u103C][\u1000-\u1021]`), Zawgyi-only repurposed codepoints (`\u1064`, `\u106A`, `\u106B`, `\u107D`, `\u107E-\u1084`, `\u108A`, `\u108F`, `\u1090-\u1097`), and non-canonical combining sequences.
   - Raw Bidi / Unicode Tag controls (`ENC_BIDI_OR_TAG_CONTROL`, Exit 11).
   - UTF-8 multibyte token-inflation risk signal (`ENC_UTF8_TOKEN_INFLATION_RISK_INFO`).
2. **Script Axis (`script_axis`)**:
   - Deterministic Unicode script block classifier (`LATIN`, `HIRAGANA`, `KATAKANA`, `HAN`, `MYANMAR`, `LAO`, `KHMER`, `THAI`, `TIBETAN`, `ARABIC`, `CYRILLIC`, `GREEK`, `DEVANAGARI`, `HANGUL`, `OTHER_NON_LATIN`).
   - Configurable `allowed_scripts` policy (default: `LATIN`, `HIRAGANA`, `KATAKANA`, `HAN`). Disallowed blocks fail closed with `SCRIPT_BLOCK_DISALLOWED:<SCRIPT>` (Exit 11).
   - Per-token mixed-script homoglyph / confusable detection (`SCRIPT_MIXED_HOMOGLYPH_CONFUSABLE`, Exit 11) for Latin mixed with Cyrillic/Greek confusables.
3. **Language / Variety & Dialect/Meme Axis (`language_axis`, `dialect_meme_axis`)**:
   - Latin-block low-resource & mixed-code cues (Vietnamese diacritics, Swahili/Sheng lexical cues, Nordic/Balkan extended Latin diacritics) -> `LANG_LATIN_NON_EN_JA_SUSPECTED` (policy-configurable Exit 11 default, or hold).
   - `DIALECT != MEME`: colloquial/dialect register -> `REGISTER_COLLOQUIAL_OR_DIALECT_INFO` (Exit 0); ambiguous meme token -> `AMBIGUOUS_MEME_TOKEN_HOLD` (`UNKNOWN_OR_CLARIFY`); internet recoding/slang -> `RECODING_OR_SLANG_CANDIDATE_INFO` (Exit 0).

---

## 3. Integration Seams (Zero Regression on v0.3.4 / R001)

- `src/yr_quarantine/language_gate.py`: standalone deterministic 3-axis gate and blind-safe `LanguageEvidenceReport`.
- `src/yr_quarantine/pdf_gate.py`: optional `language_policy: Optional[LanguageQuarantinePolicy] = None` on `analyze_pdf` (runs on extracted PDF text **before** NFKC normalization).
- `src/yr_quarantine/router.py`: optional `language_policy` on `route_bytes` / `route_file` (propagates to `pdf_gate` and inspects plain-text ZIP members & standalone text inputs when enabled).
- `src/yr_bandog/guardrails.py`: runs `inspect_text_axes(raw_code)` **before** M2 comment stripping/flattening, adds `language_evidence_risk_present` to `stage1_internal_signals` and `M1_RISK_SIGNAL_KEYS` so M1 monotonically blocks downgrade to benign labels on Zawgyi, disallowed scripts, homoglyphs, or non-EN/JA Latin injection cues.
- `schemas/verdict_schema.json`: preserves all 3 required keys (`primary_action`, `confidence`, `unanswered_or_unknown`) and adds optional `uncertainty_reason` enum.
