# Round 2 Verdict Report: YamRail Blind Quarantine Daemon and BanDog Stage 2

**Basis and limits.** This is a static review of the supplied matrix, the 11 new PoC tests (36/36 pass, 146-replay 0 crashes and 0 leaks, as reported) and the code excerpts. I did not run anything. Several excerpts are truncated, including `process_one`, `drain_inbox`, `main()`, `excel_gate.py` and the PDF stream decoder. Where a fix is claimed but not visible, I accept it only if the claim is plausible and a test or the visible code supports it, and I say so.

## 1. Verification table

| ID | Status | Rationale |
|---|---|---|
| H1 | RESOLVED | The router now catches encrypted and corrupt members, and the corrupt-ZIP PoC passes with exit 12, a receipt and an empty quarantine. The installer now sets `-RestartCount 3`. The `process_one` try/except, `PermissionError` skip and `recover_stale_quarantine` are not visible in the excerpts, so they rest on the matrix. |
| H2 | REMAINING_OPEN (Low, docs/config) | `--enable-stage2` is opt-in and the default fails closed to `90_escalated`, so there is no security regression. But the installer description still says "idle-aware Stage 2" and does not pass the flag, so the shipped task contradicts its own text. The wiring in `main()` is unverified. |
| H3 | RESOLVED | The Chr digit cap and the all-exception Stage 2 handler with receipt are both covered by a passing PoC. Confirm that over-long `Chr()` arguments set `unexpanded_obfuscation_present`. The test only asserts that `framed_text` is not None. |
| H4 | RESOLVED | `#xx` names are decoded on raw and expanded buffers, and the PoC covers `/J#61vaScript` and `/#4AS`. |
| H5 | **REMAINING_OPEN (High, partial)** | Fixed and tested: the attachment tokens and unsupported filters (LZW). Fixed per the matrix but untested: `flate_cap_hit` and truncation now escalate. **Not fixed:** the filter-lookahead bypass. Widening the window from 512 to 4096 bytes only moves the threshold. A dictionary padded past 4 KiB still hides an A85+Flate chain, so the stream is neither decoded nor escalated, and `/JavaScript` inside a compressed ObjStm passes. The fix is to scan back to the preceding `obj` keyword. A cheaper fail-closed guard is to escalate 12 when a stream body has zlib or A85 magic but no filter was detected. |
| H6 | RESOLVED | Members over 16 MiB now escalate 12 in `office_gate` (visible). `excel_gate` is not shown, and there is no PoC. |
| H7 | REBUTTAL_ACCEPTED | Embedded EXE and LNK escalate 13, and embedded OLE VBA, macro OOXML and activeX `.bin` escalate 11. Passing benign embeddings with a CDR-candidate flag is a defensible, documented policy. One residual: the `MZ\x90\x00` search in OLE packages covers only the first 4 KiB, and script payloads (.vbs, .js, .hta) in embeddings are not inspected. Record this as accepted risk. |
| H8 | DEFERRED_ACCEPTED (conditional) | Unreadable directory sectors, cap overruns and zero entries now fail closed with exit 12, and the PoC covers the unreadable-sector case. The XLM-in-`.xls` gap still exits 0. I accept the deferral only if the release notes state that BIFF Excel 4 macro sheets in `.xls` are not detected. A cheap interim option is a `BoundSheet8` sheet-type check. |
| H9 | RESOLVED | The executable-magic check now runs first in `classify_magic_bytes`, and the PE/DXF polyglot PoC returns 13. |
| M1 | RESOLVED | The hash is recomputed before release, and a mismatch fails closed. The Windows share-mode rebuttal is reasonable. The remaining window between rehash and rename is negligible. |
| M2 | RESOLVED | The receipt is written atomically (temp file, fsync, replace) before the file moves. A crash now leaves a receipt without a file, which is the safe direction. |
| M3 | RESOLVED | Windows now use minute precision and an equal start and end is rejected. The PoC passes. |
| M4 | RESOLVED | `instrText` elements are concatenated before the regex runs, and the DD+EAUTO PoC passes. Confirm the join is per field or separator-aware, because a plain concatenation can break the `\b` boundary (`A` + `DDEAUTO`). |
| M5 | RESOLVED | `file_write_api_name` is now in `M1_RISK_SIGNAL_KEYS`, and the gate PoC passes. `file_read` is excluded by the narrower `BENIGN_STAGE2_LABELS`. |
| M6 | RESOLVED | The prescan patterns were added, and the `Shell(` and `Open … For Output` cases are tested. The other additions (`Declare Lib`, `GetObject`, `CallByName`, `SendKeys`, paren-less `.Run`) are untested. |
| M7 | DEFERRED_ACCEPTED | Exclusive create is fixed and tested. HMAC or signature authentication is deferred to v0.4. Until then, receipts must sit under an operator-only ACL, and that should be documented. |
| M8 | RESOLVED | `lstat` rejects symlinks and non-regular files. A small race remains between the `lstat` and the move (swap to a symlink), with Low impact limited to size and hash disclosure. |
| M9 | RESOLVED | A cumulative 128 MiB budget is now passed through nested recursion. |

The Low items (L1–L6) were not re-audited. The rebuttals are plausible and none affects shipment.

## 2. Remaining Critical/High open issues

- **Critical open: 0**
- **High open: 1**, the H5 residual (padded-dictionary filter-chain bypass).

H2 is open but is a Low documentation and configuration mismatch, because the default fails closed.

## 3. Final Shipment Verdict: **NO_GO** (narrow, easily cleared)

Round 1's structural problems are fixed: the daemon crash, the orphaned files, the PDF name escapes, the magic-check ordering, the oversized-member skips and the OLE fail-open. The remaining blockers are small. All three conditions must be met to flip to **GO**:

1. **H5:** Close the filter-lookahead bypass by parsing the dictionary back to `obj`, or escalate 12 when a stream looks encoded but no filter was parsed. Add a PoC with more than 4 KiB of padding before `/Filter`.
2. **H2:** Either pass `--enable-stage2` in the installer or correct the installer description and README so they match the fail-closed Stage 1 default.
3. **H8/H7:** State in the release notes that XLM macros in `.xls` and non-MZ payloads inside OLE embeddings are known, accepted gaps. Also document the ACL requirement for `receipts/`.

I'd also add PoCs for H6, the H5 flate-cap paths, M1, M8 and the H8 sector caps. The 146-specimen replay covers only known corpora and says nothing about these evasions. With conditions 1–3 met, I'd move to GO as a Stage 1 commodity and policy filter, not as a hardened boundary against a determined attacker.

---

## Round 2 Closure Verification (Post-Condition Patch)

## Round 2 Closure Addendum (static review, nothing executed)

| Condition | Status | Basis |
|---|---|---|
| 1. H5 obj-backscan + >4 KiB padded-dict PoC | **PARTIAL** | The backscan is in `pdf_gate.py`, and the 5.2 KB PoC is reported passing. The PoC body is truncated in the excerpt, so I'm relying on the 36/36 report. |
| 2. H2 installer description + `-EnableStage2` | **CLOSED** | The switch exists, and the flag is passed to the daemon. The task description is conditional on it. Nit: the `.DESCRIPTION` help block still says "idle-aware Stage 2" unconditionally. |
| 3. H8/H7/M7 scope and receipts ACL in README | **CLOSED** | The README documents the `receipts/` operator-only ACL, BIFF8 XLM in `.xls`, and non-MZ payloads in OLE embeddings. |

**Condition 1 gap.** `data.rfind(b"obj", ...)` returns the *last* `obj` substring before the stream, not the object header. A dictionary like `<< /Filter [/ASCII85Decode /FlateDecode] /X (obj) >>` puts an `obj` after `/Filter`, so the window starts past it and `_extract_filters` sees nothing. The same happens with more than 64 KiB of padding, which falls back to the 4 KiB window. In both cases `dec is None`, the stream hits `continue`, and nothing is escalated. That is the same fail-open class as before, just with a different trigger. The fail-closed guard I suggested (a stream with zlib or A85 magic but no detected filter escalates 12) is not in the diff.

- **Critical: 0**
- **High: 1** (H5, remaining bypass)

## Final Shipment Verdict: **NO_GO** (one small fix away)

To flip to GO:
1. Anchor the header on a real object header, such as the last `\d+\s+\d+\s+obj\b` match, instead of a bare `obj` substring.
2. Add the fail-closed guard: escalate 12 when a stream body starts with zlib or A85 magic and no filter was parsed.
3. Add a PoC with `(obj)` after `/Filter`, and one with more than 64 KiB of padding.

With those in and the tests green, I'd move to GO as a Stage 1 policy filter, not a hardened boundary.

---

## Final H5 Closure Confirmation

# H5 Final Confirmation (static review; nothing executed, "36/36 pass" is as reported)
1. **Item 1, real header anchor: SATISFIED.** `_OBJ_HDR_RE` matches `\d+ \d+ obj` at line start, and the last match within 256 KiB sets `hdr_start`. A bare `(obj)` after `/Filter` no longer moves the window.
2. **Item 2, fail-closed guard: SATISFIED.** A stream with no parsed filter and `<~`, `~>` or zlib magic (`78 9c/da/01`) escalates 12 as `PDF_UNPARSED_ENCODED_STREAM`. No header match plus a stream beyond 4 KiB escalates 12 as `PDF_OVERSIZED_OR_UNANCHORED_STREAM_HEADER`.
3. **Item 3, PoCs: SATISFIED.** The `(obj)` plus 5.2 KB padding case asserts exit 11 and `/JavaScript`. The 70 KB case asserts only `(11, 12)`, which is loose but fail-closed.
4. **Residual (Medium, non-blocking):** a literal string containing `\n2 0 obj` can still re-anchor the window past `/Filter`. The magic list also omits zlib `78 5e` (levels 2–5), so the guard misses that payload. Fix: validate the zlib header with `(CMF & 0x0f) == 8 and ((CMF << 8) | FLG) % 31 == 0`.
5. **Residual (Low):** the excerpt still has `...` elisions, so I could not review it end to end. There is also no PoC for a header more than 256 KiB back.
6. I have not run the tests, so 36/36 rests on your report.
7. **Critical: 0**
8. **High: 0**
9. **Scope:** a Stage 1 commodity and policy filter, not a hardened boundary against a determined attacker. Ship the residual fix in the next patch.
10. **Final Shipment Verdict: GO**
