# Pre-Public Sonnet Audit - Round 2 Independent Verification (verdict)

- Verifier: local `claude` CLI, model `sonnet`, 2026-12-09. Three passes were needed; all three raw outputs are kept below, unedited except for one redacted path pattern.
- Inputs per pass: triage matrix, SIEVE Round 2 report, source diff and the then-current `daemon.py`, documentation diff, test status.

| Pass | Critical | High | Verdict | Disposition |
| :-- | --: | --: | :-- | :-- |
| 1 | 0 | 2 | NO-GO | H-1 decoy VBA eligibility and H-2 extractor coverage confirmed and fixed |
| 2 | 0 | 1 | NO-GO | extractor skipped oversized/late `vbaProject.bin` members: confirmed and fixed; doc nits fixed |
| 3 | **0** | **0** | **GO** | module-completeness remains a documented opt-in Known Issue (#3) |

**Final: Critical: 0 / High: 0 / Public Release Verdict: GO** (pass 3). The verifier reviewed static code and diffs and did not execute anything; test and replay results are the maintainer's.

---

## Pass 1

**Round 2 verdict.** I judged each finding from your triage matrix and the diff. I don't have my original F-xx text. Line numbers are approximate, taken from diff hunk offsets in the new `daemon.py`.

| ID | Status | Reason |
|---|---|---|
| F-01 | VERIFIED_FIXED | `process_one` replaces the inode with a daemon-owned `.snap`. Stage 2 re-hashes before inference and before release. See the Medium item below about a symlink swap before the claim. |
| F-02 | VERIFIED_FIXED | CLI default is 1.0 s, validated 0..60 and passed to the daemon. |
| F-03 | VERIFIED_FIXED | Per-entry, extractor and loop-level exception boundaries are in place, and post-claim errors now trigger recovery. Leftover `.snap` and `*.pending.json.tmp` files are never cleaned (Low). |
| F-04 | VERIFIED_FIXED | `--status` returns before the lock and before `recover_stale_quarantine`. `once` and `watch` take an OS lock and exit 4 if it is held. |
| F-05 | PARTIAL | The extractor and classifier are now wired in, with exit 3 if the engine is unavailable. That wiring creates a new release path, which is H-1 and H-2 below. The engine path is also hard-coded to Windows `.exe`. |
| F-06 | VERIFIED_FIXED | The 24 h TTL is based on mtime. Failures only ever skip a file, never release it. |
| F-07 | VERIFIED_FIXED | One shared sleep per tick. |
| F-08 | VERIFIED_FIXED | `can_run_stage2` in quiet hours now requires `idle >= preempt_idle_threshold_sec` when preemption is on. |
| F-09 | PARTIAL | The 256 cap bounds the backlog, and exceeding it escalates. Aging is still absent, which you filed as Issue #4. Acceptable as mitigated. |
| F-10 | VERIFIED_FIXED | `JOB_ID_RE` plus filename equality. The corrupt-sidecar path derives names from the on-disk filename, not from the JSON. |
| F-11 | PARTIAL | The allow-list is only a character set. `$` also matches before a trailing `\n`. `raw_slm_label`, `final_label`, `config_id`, `requested_profile` and `effective_backend` still go to the receipt unfiltered, and `raw_slm_label` is model output. |
| F-12 | PARTIAL | The paper and README changes are not in the diff I was given, so I can't verify them. |
| F-13 | PARTIAL | The audit text is not in the diff, so I can't verify it. |
| F-14 | PARTIAL | README and paper changes not in the diff, so unverifiable. |
| F-15 | PARTIAL | Docs and pins not in the diff, so unverifiable. |
| F-16 | PARTIAL | `.gitignore` now covers the state files. The `00_inbox/`, `20_clean/` and `90_escalated/` contents are not ignored, apart from `*.bin`, so you rely on the README advice to keep the root outside the checkout. |
| F-17 | PARTIAL | README not in the diff, so unverifiable. |
| F-18 | VERIFIED_FIXED | Sidecars are written with temp file plus `os.replace`. |
| F-19 | PARTIAL | The reconcile receipt exists only for stale `.quarantine` files. A crash after the Stage 2 receipt but before the move leaves an `.inflight` file, which `recover_stale_quarantine` sends to `90_escalated` while the receipt still says `20_clean` and exit 0. Orphan and corrupt-sidecar moves are the same. |
| F-20 | PARTIAL | Cosmetic, accepted as a known issue. |
| F-21 | VERIFIED_FIXED | A zero or non-positive CPU time delta now returns 100 %. Side effect: after more than 24.8 days idle, Stage 2 never runs. That fails closed but hurts liveness (Low). |
| F-22 | PARTIAL | Maintainer licence decision, no code change. |
| F-23 | PARTIAL | README/NOTICE not in the diff, so unverifiable. |
| F-24 | PARTIAL | The audit-file cleanup is not in the diff. I can't confirm the "0 hits" grep. |

**New or still-open Critical/High issues**

- **H-1: A decoy VBA project can release a file that has other active content.** `process_one` Step 3 (~l.341-352) queues any Exit 11 file once `code_extractor` returns non-None. `default_vba_code_extractor` (~l.139-170) only checks that `zipfile.ZipFile` opens and that some `vbaProject.bin` contains VBA-looking text. Nothing checks that VBA was the only reason for Exit 11, and nothing checks `format_family`.
  - A PDF with JavaScript and an appended ZIP is still a valid ZIP (the central directory sits at the end), so it carries a benign-looking `vbaProject.bin`. It reaches Stage 2, which classifies only the decoy text and then releases the whole file to `20_clean`. The release code (~l.590-610) doesn't re-consult `stage1_flags`.
  - An OOXML file with an XLM macro sheet, DDE or external links plus a decoy VBA project is released the same way.
  - Before F-05 the CLI never wired an extractor, so this path was unreachable. It is opt-in via `--enable-stage2`.
- **H-2: The extractor can miss code, yet the file is still released as benign.** Four gaps in the same function:
  - `"\n".join(pieces)[:MAX_STAGE2_CODE_CHARS]` truncates silently. The `len(extracted_code) > MAX_STAGE2_CODE_CHARS` check in `drain_stage2_queue_once` (~l.560) can therefore never fire, and anything past 64 K characters is never classified.
  - The `scanned < 4096` cap on `\x01` candidates is trivially exhausted by padding. The `blob[i:i+70000]` window and a heuristic (not CFB-sector-aware) decompressor mean fragmented modules decode partially, and `_ovba_decompress` returns partial output on a bad chunk header.
  - Only compressed source is read. VBA stomping (benign source, malicious p-code) is invisible to it.
  - Any single decoy piece satisfies the "pieces non-empty" test.

  Issue #3 says "release only if SHA-256 unchanged", which doesn't cover coverage. The extractor needs to return None on truncation or an exhausted scan budget. It also needs to confirm the Stage 1 Exit 11 reason was VBA-only.

**Not counted as High**
- Medium: `process_one` checks `lstat` and then `os.replace`. If the entry is swapped for a symlink in between, the rename moves the link. `q_path.read_bytes()` then follows it, and the F-01 snapshot materialises the target's bytes. Re-`lstat` `q_path` after the claim, or open with no-follow.
- Medium: the F-11 and F-19 gaps listed in the table above.

Critical: 0
High: 2
Public Release Verdict: NO-GO

---

## Pass 2

## 1. Status of H-1, H-2 and the Medium items

| Item | Status | Reason |
|---|---|---|
| **H-1** decoy VBA eligibility | **VERIFIED_FIXED** | `_stage2_eligible()` is checked at enqueue and again before release (`STAGE2_NOT_ELIGIBLE_AT_RELEASE`). It requires an OOXML family and `flags ⊆ {OOXML_VBA_PROJECT_PRESENT}`. The extractor now runs only after that check, so PDF-JS, DDE and XLM files never reach it. This assumes the OOXML gates add every Exit-11 reason to `flags`. The diff doesn't show that, so I couldn't confirm it. |
| **H-2** extractor coverage | **PARTIAL** | The 70 000-byte window is gone. Truncation over 64 K chars, an exhausted scan budget, and a `vbaProject.bin` with no readable chunk now return `None`. The new "unknown means escalate" rule still has gaps (see the High below). |
| **F-11** label allow-list | **VERIFIED_FIXED** | `fullmatch` is applied to `escalation_reason`, `raw_slm_label`, `final_label`, `config_id`, `requested_profile`, `effective_backend`, `injection_signals` and `pipeline_order_trace`. Nit: `fallback_applied` and `wall_s` are still copied through unvalidated. |
| **F-19** receipt reconcile | **VERIFIED_FIXED** | `_reconcile_recovered_receipt` is called for orphan `.inflight`, `.quarantine`, orphan binaries and corrupt-sidecar moves. Low residual: a crash after the Stage 2 receipt write but before the move requeues the job with a stale "20_clean" receipt. It is overwritten when the job is reprocessed. |
| Symlink swap after `lstat` | **VERIFIED_FIXED** | `process_one` now re-`lstat`s the claimed `q_path` and raises if it is not a regular file. The link is then moved to 90_escalated, never read. |
| Stale `.snap` / `.pending.json.tmp` | **VERIFIED_FIXED** | `recover_stale_quarantine` unlinks both. |

## 2. Documentation findings

- **F-12 VERIFIED_FIXED.** The paper now says 10/58 (17.2%) are non-clean and not triaged. That matches `{0:48,10:5,11:4,12:1}`.
- **F-13 VERIFIED_FIXED.** Both abstracts and §5.5 now give 21 + 3 = 24, and the replay distribution sums to 146.
- **F-14 PARTIAL.**
  - The README "Clean-Room Implementation Friendly" bullet still says an equivalent system can be built "from scratch using only" the paper and specs.
  - The Japanese abstract still says clean-room implementation is possible.
  - The new License section says the specs are not byte-exact, which contradicts those two statements. Soften them to match.
- **F-15 VERIFIED_FIXED.**
  - llama.cpp builds are pinned (`b13077`/`b13045`) and `PYTHONPATH` is set.
  - The weights SHA-256 is given.
  - The manifest work is left to issue #6.
- **F-16 VERIFIED_FIXED.** `.gitignore` covers the runtime-state patterns and the README says to keep the pilot root outside the checkout.
- **F-17 VERIFIED_FIXED.** The test block sets `PYTHONPATH`.
- **F-23 VERIFIED_FIXED (docs).** Third-party components and the dual-track note are added. The licence of `paper/` and `specs/` is still open (issue #7).
- **F-24 cannot be judged from this diff.** The cleaned audit file isn't shown. I'm relying on your `git grep` result of 0 hits. Re-run it over `artifacts/*round2*` as well.
- **Doc nits.**
  - README and paper cite "private GitHub Issues", which public readers can't open. Inline a one-line summary of each, or make the issues public.
  - "`--status` strictly read-only" is slightly overstated, because the `FourBoxBlindDaemon` constructor still runs `mkdir`.

## 3. Remaining or new findings

**High: the extractor skips unreadable or oversized VBA members instead of failing closed.** This is in `default_vba_code_extractor` in `src/yr_quarantine/daemon.py`, roughly L135–145.
- `if not info.filename.lower().endswith("vbaproject.bin") or info.file_size > 8 * 1024 * 1024: continue` treats an oversized `vbaProject.bin` as "not a VBA member".
- `zf.infolist()[:64]` never looks at members after the 64th.
- Failure scenario for the first: the referenced malicious `vbaProject.bin` is 9 MiB (under the ZIP-bomb rule of ratio > 100 AND > 16 MiB), and an unreferenced small `decoy/vbaProject.bin` holds benign-looking VBA. The extractor returns only the decoy text, and a benign Stage 2 label releases the whole file to `20_clean`.
- The same happens if the real project sits at index 65 or later.
- Fix: return `None` when a matching member exceeds the size limit. Also return `None` if the archive has more than 64 entries and any later name matches.

**Medium, documented as Known Issue #3: module completeness isn't checked.**
- `found_here` becomes true as soon as any one container decompresses and looks like VBA. The extractor does not parse the `dir` stream to enumerate modules.
- A project with one benign readable module and one module that fails decompression, falls under the 95%-printable test (CP932 or binary content), or is cut off by the 4×64 K cap passes with only the benign text.
- This is the same class as VBA stomping. The README discloses it, but H-2 isn't fully closed until the module count is enforced.

Low: a transient-named file (`.tmp`, `~$`) with a future mtime is skipped forever. It fails safe, since nothing is released.

Critical: 0
High: 1
Public Release Verdict: NO-GO

---

## Pass 3

## Previous-pass items

- **High, extractor skipped oversized or late `vbaProject.bin` members: VERIFIED_FIXED.** In `daemon.py`, `default_vba_code_extractor` now returns `None` (stays Exit 11) in each of these cases:
  - There are more than 4096 ZIP members.
  - Any `vbaproject.bin` member is over 8 MiB.
  - The 4096-candidate scan budget is exhausted.
  - A VBA member yields no readable container.
  - The joined text is over 64 KiB.

  It loops over every matching member, so late members are no longer skipped. Extractor exceptions are contained at enqueue (`STAGE2_EXTRACTOR_EXCEPTION`) and at drain (`_fail_closed_stage2`).
- **Medium, module completeness not enforced (Known Issue #3): NOT_FIXED, but documented and contained.** See the assessment below.
- **Clean-room wording: VERIFIED_FIXED.** The README, the paper's callout, and the EN and JA abstracts now say "specification aid, not a byte-exact blueprint" and point to Known Issue #6. "Dual-track is not dual licensing" is stated explicitly.
- **Private issue links: VERIFIED_FIXED.** The README says the tracker is private and summarizes issues #1–#8 inline. Paper §5.6 lists the limitations as text.
- **`--status` mkdir: VERIFIED_FIXED.** With `readonly=True` the constructor returns before any `mkdir` or mount check. `main()` takes no lock, runs no recovery, and doesn't build Stage 2 components in `--status`. `_n()` and `pending_stage2_count()` swallow `OSError` on missing directories.
- **Future-mtime transient skip: VERIFIED_FIXED.** `_is_transient_inbox_entry` skips only when `0.0 <= age < 24h`, so a future mtime gives a negative age and the file is inspected normally.
- **Unvalidated `fallback_applied` and `wall_s`: VERIFIED_FIXED.** `fallback_applied` is coerced to `bool` or `None`. `wall_s` goes through `_blind_float`, which rejects NaN, infinity and non-numeric values. Neither field can carry free text into a receipt.

I also checked the earlier decoy-eligibility fix. `excel_gate.py:267-291` and `office_gate.py:181-198` accumulate all triggers without short-circuiting. A flags-subset-of-`{OOXML_VBA_PROJECT_PRESENT}` test in `daemon.py:47-52` therefore does mean VBA is the only Stage 1 reason. The test is also re-applied at release.

## New or remaining Critical/High

None found.

I looked at snapshot-then-rehash release, claim and recovery paths, the instance lock, the sidecar `job_id` regex, and the `PermissionError` containment. Together they fail closed.

## Module-completeness Medium: can it stay an opt-in Known Issue?

Yes, it can stay one. It isn't a release blocker, on these grounds:

- Stage 2 is off by default and refuses to start without the pinned runtime.
- It only judges VBA-only OOXML files.
- A release requires an unchanged SHA-256, and any extraction doubt escalates.
- The README and paper §5.6 say it is not a macro-safety guarantee and that it can't see VBA stomping.

The documented limitation understates one thing. Acceptance needs only one container that looks like VBA (`found_here`), so the gap is wider than "heuristic scan". A decoy benign module plus a hostile module that fails the 95% printable test or the keyword hint is judged on the decoy alone. A malformed later chunk silently truncates a module, and the 1B classifier then sees only the decoy. The hash pin doesn't help, because it pins bytes and not coverage.

The real fix is a CFB and `dir`-stream parser that enumerates every module, which is a v0.4 item. Rejecting every undecodable candidate isn't a cheap patch, because the `dir` and `_VBA_PROJECT` streams would false-escalate. I'd add one sentence to README Known Issue #3 and paper §5.6 item 3: "a file with one readable VBA module and other unreadable or partially decodable modules may be judged on the readable subset only."

## Non-blocking doc fixes before publishing

- `artifacts/sonnet_pre_public_audit_round2_verdict.md` is cited in the paper and README but isn't in the working tree. Create and commit it, or the reference dangles.
- Paper §5.5 says **86** tests pass and you report **90**. Reconcile the number.
- A watch-loop exception after a Stage 2 claim restores the file to pending without incrementing `preempt_count`. A job that keeps raising on its own fail-closed path could retry every tick. That's low severity and a v0.4 item.

Critical: 0
High: 0
Public Release Verdict: GO
