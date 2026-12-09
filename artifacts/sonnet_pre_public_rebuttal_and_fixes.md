# Pre-Public Sonnet Audit (F-01..F-24): Verification, Fixes and Rebuttals

- **Source**: `artifacts/sonnet_pre_public_audit_round1.md` (local `claude` CLI, model `sonnet`, 2026-12-09)
- **Method**: every finding was checked against the code at `HEAD` (`6aa37b0`) before any change.
- **Regression tests**: `tests/test_sonnet_pre_public_fixes.py` (20 tests), `tests/test_sieve_round2_independent.py` (14 tests)
- **Outcome**: 21 `ACCEPT_AND_FIX`, 3 `KNOWN_ISSUE_MITIGATED`, 0 `REBUT_WITH_EVIDENCE`. All 24 findings were confirmed to be real at least in part.

## Chronology note on the earlier audit (H5)

`artifacts/sonnet_audit_round2_verdict.md` (earlier audit) is kept unmodified as historical evidence. It records H5 as
`REMAINING_OPEN (High, partial)`, together with the verdict that was reached at that time. The gap it names (filter look-ahead
bypass) was closed by a **later fix** in `pdf_gate.py` (lines ~799-824): the stream header is anchored on the real
`\d+ \d+ obj` header up to 256 KiB back, and a stream that looks zlib/A85-encoded with no parsed filter fails closed with
`PDF_UNPARSED_ENCODED_STREAM` (Exit 12). The regression for it is the H5 block of
`tests/test_sonnet_audit_fixes.py::test_h5_pdf_embeddedfile_and_unsupported_lzw_filter_fail_closed`
(`(obj)` substring after `/Filter`, 5 200-byte pad, 70 000-byte pad). The earlier verdict therefore predates that fix and does not
describe the current code.

## Triage matrix

| ID | Sev (Sonnet) | Verified? | Decision | Change / evidence |
| :-- | :-- | :-- | :-- | :-- |
| F-01 | High | Yes (`daemon.py` Stage 2 release had no re-hash) | `ACCEPT_AND_FIX` | Ingress now replaces the claimed inode with a daemon-owned snapshot of the classified bytes (`process_one`). Stage 2 re-hashes before inference (`TOCTOU_HASH_CHANGED_BEFORE_INFERENCE`) and again immediately before release to `20_clean` (`TOCTOU_HASH_CHANGED_BEFORE_RELEASE`); unreadable/missing/changed -> `90_escalated`. Tests: `test_f01_*`, `test_r2_file_deleted_during_inference_*`, `test_r2_file_modified_while_pending_*`. Residual OS boundary: Issue #5. |
| F-02 | High | Yes (`stability_wait_sec` default 0.0, no CLI flag) | `ACCEPT_AND_FIX` | `--stability-wait-sec` (default 1.0, validated 0..60) wired into `FourBoxBlindDaemon`. Test: `test_f02_cli_default_enables_stability_check` (file grows inside the window, stays in inbox). |
| F-03 | High | Yes (`FileNotFoundError` from `lstat`; extractor outside try) | `ACCEPT_AND_FIX` | Per-entry exception boundary in `drain_inbox`, extractor call guarded (`STAGE2_EXTRACTOR_EXCEPTION`), loop-level boundary in `run_watch_loop` (`loop_errors`), in-process containment via `recover_stale_quarantine`. SIEVE Round 2 additionally found that a `PermissionError` raised *after* the claim (e.g. receipt write) was treated as "retry next tick" and stranded the file in `10_quarantine`; fixed. Tests: `test_f03_*`, `test_r2_receipt_write_failure_*`. |
| F-04 | High | Yes (`recover_stale_quarantine()` ran before `--status`) | `ACCEPT_AND_FIX` | `--status` performs no recovery, takes no lock, moves nothing. `once`/`watch` take a single-instance OS lock (`.daemon.lock`, exit 4 if held). Tests: `test_f04_status_is_strictly_read_only`, `test_r2_status_hammering_*`, `test_r2_second_instance_is_refused`. |
| F-05 | High | Yes (`main()` passed no `code_extractor`) | `ACCEPT_AND_FIX` | `_build_stage2_components()` returns classifier + `default_vba_code_extractor`; engine unavailable -> refuse to start (exit 3). Extractor is a best-effort MS-OVBA scan; unextractable stays Exit 11 (Issue #3). Tests: `test_f05_*` (E2E watch run with the CLI flag; disabled path; engine unavailable). |
| F-06 | Med | Yes | `ACCEPT_AND_FIX` | Transient-name skip expires after 24 h (`TRANSIENT_SKIP_TTL_SEC`); then inspected normally. Test: `test_f06_transient_skip_expires`. |
| F-07 | Med | Yes (sleep per file) | `ACCEPT_AND_FIX` | One shared stability window per tick. Test: `test_f07_one_shared_stability_window_per_tick`. |
| F-08 | Med | Yes (quiet hours ignored idle; immediate preempt/escalate loop) | `ACCEPT_AND_FIX` | `can_run_stage2` in quiet hours now also requires `idle >= preempt_idle_threshold_sec` when preemption is on. Test: `test_f08_*`. (A preemption cooldown stamp was tried and reverted: it broke the documented immediate re-run on next idle.) |
| F-09 | Med | Yes | `KNOWN_ISSUE_MITIGATED` | Backlog capped at 256 (`STAGE2_QUEUE_FULL_ESCALATED`). Aging term deferred: Issue #4. Test: `test_f09_stage2_queue_is_bounded`. |
| F-10 | Med | Yes (job_id from sidecar used in paths) | `ACCEPT_AND_FIX` | `JOB_ID_RE` + filename-stem equality; mismatch = corrupt sidecar. Test: `test_f10_*`. |
| F-11 | Med | Yes (no allow-list in `emit_blind_json`) | `ACCEPT_AND_FIX` | `_blind_code(s)` allow-list on `escalation_reason`, `injection_signals`, `pipeline_order_trace`. Test: `test_f11_*`. |
| F-12 | Med | Yes | `ACCEPT_AND_FIX` (docs) | Paper section 5.2/abstract now state 10/58 non-clean overall without ground-truth triage. |
| F-13 | Med | Yes (17+7+2 != 24) | `ACCEPT_AND_FIX` (docs) | Audit arithmetic rewritten; earlier audit's matrix counted separately. |
| F-14 | Med | Yes | `ACCEPT_AND_FIX` (docs) | README/paper clean-room claims softened; residual work in Issue #6. |
| F-15 | Med | Yes | `ACCEPT_AND_FIX` (docs) | llama.cpp builds pinned (`b13077`/`b13045`), test command sets `PYTHONPATH`. Manifest work in Issue #6. (`.gitignore` already ignores `*.bin`; no tracked test fixture is a `.bin`.) |
| F-16 | Med | Yes | `ACCEPT_AND_FIX` | `.gitignore` covers `receipts/`, `*.receipt.json`, `*.pending.json`, `*.inflight`, `*.quarantine`, `*.snap`, `.daemon.lock`. README: keep pilot root outside the checkout. |
| F-17 | Low | Yes | `ACCEPT_AND_FIX` (docs) | README test block sets `PYTHONPATH`. |
| F-18 | Low | Yes | `ACCEPT_AND_FIX` | Sidecars written via temp + `os.replace`; "zero corruption" docstring replaced with accurate wording. Test: `test_f18_*`. |
| F-19 | Low | Yes | `ACCEPT_AND_FIX` | Recovery supersedes a stale receipt with a `RECOVERED_STALE_AFTER_INTERRUPTION` receipt in `90_escalated` (keeps SHA-256). Test: `test_f19_*`. |
| F-20 | Low | Yes | `KNOWN_ISSUE_MITIGATED` | Cosmetic, no safety effect. Issue #8. |
| F-21 | Low | Yes | `ACCEPT_AND_FIX` | Unknown/zero-delta CPU load now reports 100 % (defers Stage 2); comment corrected (guard is ~24.8 days). Test: `test_f21_*`. |
| F-22 | Low | Yes | `KNOWN_ISSUE_MITIGATED` | License choice (`only` vs `or-later`) is a maintainer decision, not changed here. Issue #7. README now quotes section 13 accurately. |
| F-23 | Low | Yes | `ACCEPT_AND_FIX` (docs) | README third-party/NOTICE section and "dual-track is not dual licensing" note. License of `paper/` and `specs/`: Issue #7. |
| F-24 | Low | Yes: the raw audit output captured CLI stderr containing a local user path | `ACCEPT_AND_FIX` | Audit file cleaned (stderr noise removed, one example path pattern redacted); `git grep` for personal path/user markers over the tree: 0 hits. |

## Additional defects found by SIEVE Round 2 (not in the Sonnet list)

1. Post-claim `PermissionError` stranding (see F-03 row). Fixed.
2. BIFF8 `.xls` macro-sheet gap (previously "accepted"): added a fail-closed raw BoundSheet8 scan (`OLE2_BIFF8_XLM_MACROSHEET_SUSPECTED`, Exit 11); full parser tracked in Issue #1. The 146-specimen replay is unchanged per specimen versus `HEAD`.

## Findings from the Sonnet Round 2 verifier (first pass) and their disposition

The first Round 2 pass returned `Critical: 0 / High: 2 / NO-GO`. Both Highs were confirmed in the code and fixed; the raw verdict is kept in `artifacts/sonnet_pre_public_audit_round2_verdict.md` (first pass preserved there, followed by the final pass).

| ID | Sev | Decision | Change / evidence |
| :-- | :-- | :-- | :-- |
| H-1 | High | `ACCEPT_AND_FIX` | A decoy VBA project (for example appended to a PDF that has JavaScript, or next to XLM/DDE) could reach Stage 2 and the whole file be released on the strength of the decoy text. Stage 2 is now restricted to `STAGE2_ELIGIBLE_FAMILIES` (OOXML Excel/Word/PowerPoint) with `STAGE2_ELIGIBLE_FLAGS == {OOXML_VBA_PROJECT_PRESENT}` as the *only* Stage 1 escalation reason, checked at enqueue and again at release (`STAGE2_NOT_ELIGIBLE_AT_RELEASE`). Tests: `test_r2v_h1_*`. |
| H-2 | High | `ACCEPT_AND_FIX` + `KNOWN_ISSUE_MITIGATED` | The extractor returns `None` (stay escalated) on truncation (> 64 K chars), exhausted scan budget, any `vbaProject.bin` member it cannot read, or a malformed first chunk; the 70 000-byte window was removed. Tests: `test_r2v_h2_*`. **Not solvable here:** VBA stomping (benign source, malicious p-code) is invisible to a source-only classifier; recorded in Issue #3 and the README. Stage 2 is opt-in and is not a macro-safety guarantee. |
| M | Med | `ACCEPT_AND_FIX` | F-11: allow-list uses `fullmatch` and now also covers `raw_slm_label`, `final_label`, `config_id`, `requested_profile`, `effective_backend`. F-19: recovery reconciles receipts for `.inflight`, orphan and corrupt-sidecar moves too. Symlink swapped in after `lstat` and before the claim: re-checked after the claim, never followed. Stale `.snap` / `*.pending.json.tmp` removed by recovery. Tests: `test_r2v_f11_*`, `test_r2v_f19_*`, `test_r2v_claimed_entry_swapped_for_link_is_never_followed`. |
