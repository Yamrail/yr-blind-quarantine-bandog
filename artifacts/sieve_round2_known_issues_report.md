# SIEVE Round 2 (Independent) - Results and Known Issues

Test file: `tests/test_sieve_round2_independent.py` (14 tests, all pass).

## Axes exercised

| # | Axis | Result |
| :-- | :-- | :-- |
| 1 | `--status` hammered while a Stage 2 job is `.inflight` | No state change; job completes normally. A second `once`/`watch` instance is refused (exit 4). |
| 2 | TOCTOU during Stage 2 (file modified while pending, deleted or modified during inference) | Always `90_escalated`, `20_clean` empty, no `.inflight` left. |
| 3 | Fault injection (`PermissionError`, `OSError`, `UnicodeError`, `MemoryError` in classifier; receipt-write failure; corrupt sidecar; stale receipt tmp) | Daemon continues, other files processed, nothing exposed to `20_clean`. **Found 1 new defect** (post-claim `PermissionError` stranded the file in `10_quarantine`) - fixed. |
| 4 | CLI x configuration boundary matrix | 11 invalid/contradictory values rejected with exit 2 and no side effects; edge values (0, 100, 60 s, overnight quiet hours) accepted; `--status --enable-stage2` never loads the engine. |
| 5 | Structural limits | Contained fail-closed and filed as Issues (below). BIFF8 macro-sheet scan added (Exit 11). |

## Known issues (all in the private repository; execution paths fail closed)

| Issue | Topic | Containment (Step A) | Test |
| :-- | :-- | :-- | :-- |
| #1 | BIFF8 XLM macro sheets not parsed | Raw BoundSheet8 scan -> Exit 11 | `test_r2_known_issue_biff8_xlm_macrosheet_is_escalated` |
| #2 | Receipts unsigned, no key management | Operator ACL requirement; `.gitignore` for state files | (documentation) |
| #3 | Stage 2 VBA extractor is a heuristic scan | Unextractable -> stays Exit 11; release only if SHA-256 unchanged | `test_r2_known_issue_unextractable_exit11_stays_escalated` |
| #4 | Stage 2 queue aging | Backlog cap 256, bounded preempt retries | `test_f09_stage2_queue_is_bounded` |
| #5 | OS file-share boundary for in-flight writers | Daemon-owned snapshot + re-hash before release | `test_f01_*`, `test_r2_file_*` |
| #6 | Reproducibility documentation | README pins llama.cpp builds; scope softened | (documentation) |
| #7 | License decisions (SPDX, only/or-later, paper/specs) | None changed; maintainer decision | (n/a) |
| #8 | Schema-id version mix | None (cosmetic) | (n/a) |
