I finished the audit, but only as a static review. I couldn't run Python here because every execution needed an approval prompt I couldn't get. I didn't run the existing test suite, and I didn't run any PoC. Every finding below comes from reading the code. I traced each one, but none has been reproduced.

## Verdict: do not ship as a security boundary

Stage 1 will stop commodity malware. It has fail-open gaps that a deliberate attacker can reach, and the daemon dies on a single hostile file. Stage 2 is not wired into the shipped daemon at all.

## Critical and high

**H1. One hostile file crashes the daemon and strands the file** (`daemon.py:94-101`, `350-355`, `433-449`)
- `process_one` moves the file to quarantine, then calls `route_bytes` with no error handling.
- A password-protected ZIP member makes `zf.read` raise `RuntimeError` in `router.py:85`. A corrupt member raises `BadZipFile`. A writer still holding the file open makes `os.replace` raise `PermissionError`.
- The exception escapes `drain_inbox` and `run_watch_loop` and kills the process. The file stays in `10_quarantine` with no receipt, and nothing recovers it on restart.
- `install_user_background_task.ps1` sets no restart-on-failure, so the daemon stays dead until the next logon.
- An attacker can switch the daemon off with one dropped file.

**H2. Stage 2 is not deployed, though the docs say it is** (`daemon.py:489`)
- `main()` builds `FourBoxBlindDaemon` without `enable_stage2_queue`, a classifier or a code extractor.
- The installer description says "idle-aware Stage 2", and the specs and artifacts report Stage 2 results.
- In the shipped daemon, Stage 2 never runs. Any exit-11 file just goes to `90_escalated`. The Stage 2 pipeline is exercised only by tests with injected fakes.

**H3. Stage 2 failures orphan files** (`daemon.py:222-236`)
- The job moves to `.inflight` before the extractor and classifier run. Only `BandogPreemptedError` is handled.
- Any other exception propagates and leaves the file in `.inflight`. The next drain then hits `SKIPPED_MISSING_BIN` and deletes the metadata, which loses the job permanently.
- An attacker can trigger this. `_flatten_deterministic` calls `int(raw, 10)` on `Chr(<5000 digits>)`, and Python 3.11's 4300-digit limit raises `ValueError`.
- The `EXTRACTION_EMPTY_FAIL_CLOSED` path at `daemon.py:226-232` also writes no receipt.

**H4. PDF token matching is bypassed by name escapes** (`pdf_gate.py:47`)
- PDF names allow `#xx` hex escapes, so `/J#61vaScript`, `/#4AS` and `/Launc#68` are valid.
- `_COMPILED_TOKEN_RES` matches literal bytes only, so these bypass the high-risk token check and the file exits 0.
- `/AA`, `/OpenAction`, `/URI` and `/JS` are exposed the same way.

**H5. PDF gate gaps that return exit 0** (`pdf_gate.py:44`, `747-764`)
- `/EmbeddedFile`, `/FileAttachment`, `/ImportData` and `/Movie` are not in `HIGH_RISK_TOKENS`. A PDF carrying an attached EXE is accepted.
- `flate_cap_hit` is recorded but never escalates. After 2048 streams or 32 MiB of output, the rest goes unscanned and the file is still clean.
- Flate output is silently truncated at 4 MiB (`_apply_single_filter`, `_decode_pdf_stream`).
- Unsupported filters such as LZW and RunLength skip the stream (`return None, False`) without escalating.
- `_extract_filters` reads only the 512 bytes before `stream`. A padded dictionary hides an A85+Flate chain.
- Each of these fails open.

**H6. Office gates skip large members** (`office_gate.py:89`, `excel_gate.py:182`)
- Any member over 16 MiB is skipped with `continue`. That includes `.rels`, `document.xml` and worksheets.
- A 17 MiB rels file padded with XML comments compresses at about 2x. That stays under the bomb ratio and the 128 MiB cap, so the file passes.
- The UNC or HTTP relationship inside the skipped member is never seen, and the file exits 0.
- The same skip should escalate to 12.

**H7. Embedded payloads in Office files are accepted** (`office_gate.py:168`, `excel_gate.py:277`)
- `embeddings/*` content, such as an EXE or a nested OOXML with macros, is only flagged `CDR_STRIP_CANDIDATE`, and the file exits 0.
- No CDR step exists in the daemon. The original bytes are released to `20_clean` unchanged.
- Nothing recurses into the embedded content, so `activeX` and OLE packages pass.

**H8. OLE2 gate fails open** (`common.py:417-521`, `router.py:143-146`)
- If the directory sector is unreadable, `_read_sec` returns `None` and the loop breaks silently. `cfb_parsed` is still `True`, there are 0 entries and `stream_classes` is empty.
- The router then calls `analyze_excel_ole2` and returns exit 0.
- A malformed CFB that Office's more tolerant parser can recover accepts as clean.
- The directory walk is capped at 2048 sectors and the FAT at 2048 entries. A VBA storage placed beyond the cap is missed, and the file exits 0.
- The spec header says XLM macros exit 11, but `.xls` only checks VBA storages. BIFF Excel 4 macro sheets pass as clean.

**H9. Magic classification lets a binary through as a DXF** (`common.py:304`)
- DXF detection searches the first 4096 bytes for `\n0\nSECTION\n`, and it runs before `UNKNOWN_BINARY`.
- `is_executable_magic` is only consulted for `UNKNOWN_BINARY` (`router.py:133`).
- A PE or ELF with that string in its first 4 KiB routes to `analyze_dxf`, which has no content checks and exits 0 when an EOF marker is present.
- The fix is to run the executable-magic check before any other classification.

## Medium

- **M1. Verdict TOCTOU.** The receipt hashes the bytes read from quarantine, not the released file, and nothing re-hashes before release. A writer holding an open handle (POSIX fd, or a Windows share-delete handle) can alter the file after classification. There is also no file-stability check on inbox files that are still being written.
- **M2. Receipts are written after release and non-atomically.** `os.replace` into `20_clean` happens before `write_text` for the receipt. A consumer can take a clean file with no receipt, and a crash leaves a truncated or missing receipt. There is no `fsync` and no temp-file rename.
- **M3. Quiet-hours truncation** (`daemon.py:358-369`). Minutes are dropped, so `07:00-07:30` becomes `(7, 7)`. `is_quiet_hours` treats `start == end` as always quiet (`scheduler.py:130`), so Stage 2 bypasses the idle requirement 24/7.
- **M4. Word DDE detection fails on split field codes** (`office_gate.py:113-117`). The regex runs per `instrText` element, and Word splits field text across runs, so `D`, `DE` and `E` in separate elements evade it. Complex fields built from `fldChar` are not reassembled.
- **M5. M1 gate ignores file-write and file-read signals** (`guardrails.py:47-57`). `file_write_api_name` and `file_read_api_name` are computed but not in `M1_RISK_SIGNAL_KEYS`. If the 1B model labels `Set-Content`-style code `formatting_only`, it releases to `20_clean`.
- **M6. API pattern gaps in the Stage 2 prescan.**
  - VBA `Shell(...)` without a leading space is not matched.
  - `Declare ... Lib "kernel32"`, `Open ... For Output`, `GetObject("winmgmts:")`, `SendKeys` and `CallByName` are not matched.
  - `.Run` needs a literal paren, so VBA's paren-less `x.Run "calc"` can slip past the `.Run (` pattern.
  - Real protection then rests on the SLM, which an attacker can steer.
- **M7. Override receipts are not authenticated** (`override.py`).
  - The chain is a plain SHA-256 with no HMAC or signature, so anyone with write access can forge a parent receipt and a matching override.
  - `operator_id` is free text.
  - "Immutable" means only an `exists()` check followed by `write_text`, which is racy.
  - The parent receipt is not validated against `20_clean` contents.
- **M8. Symlinks and reparse points in the inbox** (`daemon.py:94-100`). `os.replace` moves the link and `read_bytes` follows it, so the receipt's sha256 and size reveal facts about an arbitrary local file. Use `lstat` and reject non-regular files.
- **M9. Nested-ZIP resource use** (`router.py`). Each member is read fully, and the 128 MiB cap is per archive, not cumulative across nesting. Worst-case memory and CPU are roughly 1 GiB before the depth limit stops it.

## Low and operational

- **L1.** The idle API fails closed. On any `GetLastInputInfo` failure the idle time is 0, so Stage 2 never runs outside quiet hours. That is correct, but it hides the case where the daemon is not in an interactive session.
- **L2.** `get_cpu_busy_pct` computes a delta from the previous call, so `--status` polling changes the scheduler's sample window.
- **L3.** The installer resolves `python.exe` from PATH, and the daemon is not run at `IDLE_PRIORITY_CLASS` despite the description. The task ID is fixed and `-Force` overwrites an existing task of the same name.
- **L4.** `classify_zip_aux_member` accepts anything with PNG or JPEG magic or a `.txt` extension as benign. That is an uninspected polyglot channel.
- **L5.** `BENIGN_LABELS` in `guardrails.py` differs from `BENIGN_STAGE2_LABELS` in `daemon.py`. The daemon's set is narrower, which is safe, but the two sets will drift.
- **L6.** Receipts and status stay blind: I found no filename, member name or raw string leaking into them. `return` dicts do carry absolute paths, but `main` prints only exit codes.

## What held up
- The monotonic exit-code merge is correct.
- ZIP traversal and bomb predicates are sound.
- Atomic same-mount renames are used. The cross-device check is correct.
- Stage 2 final placement is allowlist-based, so `unknown` or invalid output escalates.
- The `.bin` rename on release is good hygiene.

## Test gaps
There are no tests for `#`-escaped PDF names, for oversized Office members, for malformed CFB directories, for XLM in `.xls`, or for a DXF-magic polyglot. There are none for failures in `process_one`, for classifier exceptions, or for stale `.inflight` recovery. The 146-file replay measures only known corpora, so it says nothing about these evasions.

## Fix order
1. Wrap `process_one` and the Stage 2 drain in try/except. Quarantine to `90_escalated` with a code-12-style receipt, add startup recovery of stale `10_quarantine` and `.inflight` files, and add a task restart policy (H1, H3).
2. Turn every skip into an escalation. That covers over-size members, `flate_cap_hit`, unsupported filters, unreadable CFB directories and the sector caps (H5, H6, H8).
3. Normalize `#xx` names before token scanning, and add the attachment tokens (H4, H5).
4. Move the executable-magic check to the top of classification (H9).
5. Fix the rest, then wire Stage 2 into `main()` or correct the documentation (H2).

The Python gates in each of these areas are the first thing I'd run PoCs against, once you can approve execution or run them yourself.
