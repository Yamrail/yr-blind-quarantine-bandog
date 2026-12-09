#!/usr/bin/env python3
"""Bilingual invariant checker for the BanDog Jxiv trio (JA canonical / EN secondary / alignment table).

Usage (from the repository root):
    python scripts/check_bilingual_invariants.py
    python scripts/check_bilingual_invariants.py --json out.json

Checks (each failure prints a ``FAIL`` line; the run ends with ``FAIL <n>`` and exits 1 when n > 0):
  1. [Cnn] / [Lnn] / [Snnn] tag sets and their order are identical in JA and EN.
  2. All numbers, dates, SHA-256 values, URLs and DOIs match (per block, and per tagged claim sentence).
  3. Block structure (headings, paragraphs, lists, tables, code) is identical.
  4. Appendix A (CLAIMS_EVIDENCE_MAP) is 1:1 with the body [Cnn] tags (no missing, duplicate or extra rows).
  5. Primary numbers are compared against artifacts/*.json (100 % match required).
  6. Frozen-file SHA-256 table matches the files in the working tree.
  7. Metadata (author, e-mail, ORCID, date, canonical-text notice) and absence of personal paths.
The corpus location printed in the paper text is not a code path; this script never reads the corpus.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
ART = ROOT / "artifacts"

TAG_RE = re.compile(r"\[(?:C\d{2,3}|L\d{2}|S\d{3})\]")
CTAG_RE = re.compile(r"\[(C\d{2,3})\]")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
SHA_RE = re.compile(r"\b[0-9a-f]{64}\b")
URL_RE = re.compile(r"https?://[^\s)`\]、。]+")
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s)`\]、。]+")
SENT_SPLIT = re.compile(r"(?<=。)|(?<=[.!?])\s+(?=[A-Z(\[`\"*])")

JA_NOTICE = "本論文の正本（Canonical Primary Text）は日本語版である。解釈上の差異が生じた場合は日本語正本を優先する。"
EN_NOTICE = ("Canonical Primary Text Notice: The Japanese version is the canonical primary text of this paper. "
             "This English version is a secondary translation prepared for international readability. "
             "In the event of any discrepancy in interpretation, the Japanese primary text shall prevail.")
EMAIL, ORCID, DATE = "otu.takehiro@gmail.com", "0009-0001-8888-6277", "2026-12-09"
APPX_A = ("付録A", "Appendix A")
APPX_B = ("付録B", "Appendix B")


def _json(name):
    return json.loads((ART / name).read_text(encoding="utf-8"))


def primary_expectations():
    """Tag -> list of number strings that must appear in the tagged claim sentence (JA and EN)."""
    adv = _json("pdf_hardening_validation_report_v032.json")
    a, b = adv["adversarial_16_suite"], adv["benign_5_controls"]
    r58 = adv["real_world_58_pdf_audit"]
    d31, d32 = r58["v031_exit_dist"], r58["v032_exit_dist"]
    v33 = _json("igpu_idle_daemon_report_v033.json")["profiles"]
    v34j = _json("real_igpu_benchmark_report_v034.json")
    v34 = v34j["profiles"]
    pil = _json("pilot_acceptance_report_v034.json")
    rp = _json("full_146_replay_report_prepublic.json")["phase_1_replay"]
    rh = _json("full_146_replay_report_head_baseline.json")["phase_1_replay"]
    ex = collections.Counter(r["exit_code"] for r in rp["records"])
    s = lambda x: str(x)  # noqa: E731
    rp_ms = f'{sum(r["elapsed_ms"] for r in rp["records"]):.2f}'
    rh_ms = f'{sum(r["elapsed_ms"] for r in rh["records"]):.2f}'
    sc = pil["scenario_C_live_igpu_stage2_and_preemption"]
    rel = v34j["igpu_release_metadata"]

    def row(p):
        return [s(p["threads"]), s(p["wall_ms_median"]), s(p["system_cpu_busy_mean_pct"]), s(p["system_cpu_busy_peak_pct"])]

    adv_nums = [s(a["total_subcases"]), s(a["v031_caught"]), s(a["v031_fn"]), s(a["v032_caught"]), s(a["v032_fn"])]
    return {
        "C02": adv_nums,
        "C03": [s(b["total"]), s(b["v032_fp"])],
        "C04": [s(r58["total_pdfs"]), s(d32["0"]), s(r58["total_pdfs"] - d32["0"])],
        "C05": [s(len(rp["records"])), s(ex[0]), s(ex[10]), s(ex[11]), s(ex[12]), s(ex[13]), s(rp["crash_count"]), s(rp["atomic_clean_exposure_violations"])],
        "C06": [s(rp["blind_log_check_receipts"]["probes_tested"]), s(rp["blind_log_check_receipts"]["leaks_found"])],
        "C41": adv_nums,
        "C42": [s(b["total"]), s(b["v032_fp"])],
        "C43": [s(r58["total_pdfs"])] + [s(d31[k]) for k in ("0", "10", "11", "12")] + [s(d32[k]) for k in ("0", "10", "11", "12")],
        "C44": [s(ex[0]), s(ex[10]), s(ex[11]), s(ex[12]), s(ex[13]), s(rp["crash_count"]), s(rp["atomic_clean_exposure_violations"])],
        "C45": [rp_ms, rh_ms, s(len(rp["latency_spikes_gt_1000ms"])), s(len(rh["latency_spikes_gt_1000ms"]))],
        "C46": [s(v34["CPU_POLITE_BASELINE"]["v4d_equivalence_matches"]), s(v34["CPU_POLITE_BASELINE"]["v4d_equivalence_total"]), s(v34["CPU_POLITE_BASELINE"]["silent_passes"])],
        "C47": row(v33["CPU_FULL_BASELINE"]),
        "C48": row(v33["CPU_POLITE_THROTTLED"]),
        "C49": row(v34["CPU_POLITE_BASELINE"]),
        "C50": row(v34["IGPU_FULL_OFFLOAD"]),
        "C51": row(v34["IGPU_HYBRID_OFFLOAD"]),
        "C52": [rel["release_tag"], s(rel["asset_size_bytes"]), rel["asset_zip_sha256"]],
        "C53": [s(pil["scenario_A_immediate_pass"]["elapsed_ms"]), s(pil["scenario_B_deterministic_quarantine"]["elapsed_ms"]),
                s(pil["scenario_B_deterministic_quarantine"]["premature_clean_exposure"]), s(sc["preempt_elapsed_ms"]),
                s(sc["zombies_after_preempt"]), s(sc["recovery_elapsed_ms"])],
        "C54": [s(pil["blind_leak_check"]["receipts_checked"]), s(pil["blind_leak_check"]["canaries_tested"]), s(pil["blind_leak_check"]["leaks_found"])],
        "C58": [s(v34["IGPU_FULL_OFFLOAD"]["wall_ms_median"]), s(v34["CPU_POLITE_BASELINE"]["wall_ms_median"]),
                s(v34["IGPU_FULL_OFFLOAD"]["system_cpu_busy_mean_pct"]), s(v34["CPU_POLITE_BASELINE"]["system_cpu_busy_mean_pct"])],
        "C60": [s(ex[12])],
    }


# ---------------------------------------------------------------- text helpers
def split_body_appx(md: str):
    """Return (body_text, appendix_a_text, rest_after_appendix_a)."""
    lines = md.split("\n")
    ia = ib = None
    for i, ln in enumerate(lines):
        if ln.startswith("## ") and ln[3:].startswith(APPX_A):
            ia = i
        if ln.startswith("## ") and ln[3:].startswith(APPX_B):
            ib = i
    if ia is None:
        return md, "", ""
    ib = ib if ib is not None else len(lines)
    return "\n".join(lines[:ia]), "\n".join(lines[ia:ib]), "\n".join(lines[ib:])


def blocks(text: str):
    return [b for b in re.split(r"\n\s*\n", text.strip("\n")) if b.strip()]


def strip_tags(s: str) -> str:
    return TAG_RE.sub("", s)


def numbers(s: str):
    return collections.Counter(NUM_RE.findall(strip_tags(s)))


def line_kind(ln: str) -> str:
    if ln.startswith("#"):
        return ln.split(" ")[0]
    if ln.startswith("|"):
        return "|%d" % (ln.count("|"))
    if re.match(r"^\d+\. ", ln):
        return "ol"
    if ln.startswith("- "):
        return "ul"
    if ln.startswith("```"):
        return "```"
    return "p"


def structure(md: str):
    return [line_kind(ln) for ln in md.split("\n") if ln.strip()]


def claim_sentences(body: str):
    """tag -> list of sentences (document order)."""
    out = collections.defaultdict(list)
    for ln in body.split("\n"):
        if not CTAG_RE.search(ln):
            continue
        if ln.startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            tags = [t for c in cells for t in CTAG_RE.findall(c)]
            text = " / ".join(c for c in cells if not re.fullmatch(r"\[C\d{2,3}\]", c))
            for t in tags:
                out[f"[{t}]"].append(text)
            continue
        for sent in SENT_SPLIT.split(ln):
            if not sent:
                continue
            for t in CTAG_RE.findall(sent):
                out[f"[{t}]"].append(sent.strip())
    return out


def tag_sequence(text: str):
    return TAG_RE.findall(text)


# ---------------------------------------------------------------- checks
class Result:
    def __init__(self):
        self.fails: list[str] = []
        self.passes: list[str] = []

    def ok(self, name, detail=""):
        self.passes.append(f"PASS {name}{(' - ' + detail) if detail else ''}")

    def fail(self, name, detail=""):
        self.fails.append(f"FAIL {name}{(' - ' + detail) if detail else ''}")


def run_checks(ja: str, en: str, align: str | None = None) -> Result:
    r = Result()
    jb, ja_a, ja_rest = split_body_appx(ja)
    eb, en_a, en_rest = split_body_appx(en)

    # 1 tags
    sj, se = tag_sequence(jb), tag_sequence(eb)
    if sj == se and sj:
        r.ok("tag-sequence", f"{len(sj)} tag occurrences identical in order")
    else:
        r.fail("tag-sequence", f"JA={len(sj)} EN={len(se)} occurrences differ")
    for kind in ("C", "L", "S"):
        a = sorted({t for t in sj if t[1] == kind})
        b = sorted({t for t in se if t[1] == kind})
        (r.ok if a == b else r.fail)(f"tag-set-{kind}", f"{len(a)} vs {len(b)}")

    # 2 numeric/date/hash/url/doi
    for name, rx in (("dates", DATE_RE), ("sha256", SHA_RE), ("urls", URL_RE), ("dois", DOI_RE)):
        a = collections.Counter(rx.findall(ja)); b = collections.Counter(rx.findall(en))
        (r.ok if a == b else r.fail)(f"all-{name}", f"{sum(a.values())} vs {sum(b.values())}")
    jbl, ebl = blocks(ja), blocks(en)
    if len(jbl) != len(ebl):
        r.fail("block-count", f"JA={len(jbl)} EN={len(ebl)}")
    else:
        r.ok("block-count", f"{len(jbl)} blocks")
        bad = 0
        for i, (x, y) in enumerate(zip(jbl, ebl)):
            if numbers(x) != numbers(y):
                bad += 1
                d1 = numbers(x) - numbers(y); d2 = numbers(y) - numbers(x)
                r.fail("block-numbers", f"block {i}: JA-only={dict(d1)} EN-only={dict(d2)} :: {x[:50]!r}")
        if not bad:
            r.ok("block-numbers", "all numbers match in every block")

    # 3 structure
    (r.ok if structure(ja) == structure(en) else r.fail)("structure", "heading/paragraph/list/table/code sequence")

    # per-claim sentence numbers
    cj, ce = claim_sentences(jb), claim_sentences(eb)
    bad = 0
    for t in sorted(cj):
        if t not in ce or len(cj[t]) != len(ce[t]):
            r.fail("claim-sentence", f"{t}: occurrence mismatch"); bad += 1; continue
        for x, y in zip(cj[t], ce[t]):
            if numbers(x) != numbers(y):
                bad += 1
                r.fail("claim-sentence-numbers", f"{t}: JA-only={dict(numbers(x) - numbers(y))} EN-only={dict(numbers(y) - numbers(x))}")
    if not bad:
        r.ok("claim-sentence-numbers", f"{len(cj)} claims, every sentence pair matches")

    # 4 appendix A 1:1
    body_c = sorted({t for t in sj if t.startswith("[C")})
    for lang, a_txt in (("JA", ja_a), ("EN", en_a)):
        rows = [ln for ln in a_txt.split("\n") if re.match(r"^\| \[C\d{2,3}\] \|", ln)]
        tags = [re.match(r"^\| (\[C\d{2,3}\])", ln).group(1) for ln in rows]
        missing = sorted(set(body_c) - set(tags)); extra = sorted(set(tags) - set(body_c))
        dup = sorted(t for t, n in collections.Counter(tags).items() if n > 1)
        if not missing and not extra and not dup:
            r.ok(f"appendixA-{lang}", f"{len(rows)} rows = {len(body_c)} body tags, missing 0 dup 0 extra 0")
        else:
            r.fail(f"appendixA-{lang}", f"missing={missing} extra={extra} dup={dup}")

    # 5 primary numbers
    exp = primary_expectations()
    bad = 0
    for t, vals in exp.items():
        tag = f"[{t}]"
        for lang, cl in (("JA", cj), ("EN", ce)):
            sents = cl.get(tag, [])
            if not sents:
                bad += 1; r.fail("primary-numbers", f"{t} missing in {lang}"); continue
            joined = " ".join(sents)
            for v in vals:
                if v not in joined:
                    bad += 1; r.fail("primary-numbers", f"{t} {lang}: {v} not in claim sentence")
    if not bad:
        n = sum(len(v) for v in exp.values())
        r.ok("primary-numbers", f"{n} values over {len(exp)} claims = artifacts/*.json (100%)")

    # 6 frozen SHA table
    for lang, txt in (("JA", ja), ("EN", en)):
        rows = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|", txt, flags=re.M)
        bad = [p for p, h in rows if not (ROOT / p).is_file() or hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != h]
        if rows and not bad:
            r.ok(f"frozen-sha-{lang}", f"{len(rows)} files match the working tree")
        else:
            r.fail(f"frozen-sha-{lang}", f"rows={len(rows)} mismatched={bad[:3]}")

    # 7 metadata and hygiene
    for lang, txt, notice in (("JA", ja, JA_NOTICE), ("EN", en, EN_NOTICE)):
        miss = [k for k, v in (("email", EMAIL), ("orcid", ORCID), ("date", DATE), ("notice", notice)) if v not in txt]
        (r.ok if not miss else r.fail)(f"metadata-{lang}", ",".join(miss) or "ok")
        leak = re.findall(r"[A-Za-z]:\\Users\\|/Users/|/home/[a-z]|AppData", txt)
        user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        if len(user) >= 3 and re.search(r"(?<![A-Za-z])" + re.escape(user) + r"(?![A-Za-z])", txt):
            leak.append("<current OS user name>")
        (r.ok if not leak else r.fail)(f"no-personal-paths-{lang}", str(leak[:3]) if leak else "ok")
    for lang, txt in (("JA", ja), ("EN", en)):
        (r.ok if "Appendix B" in txt or "付録B" in txt else r.fail)(f"appendixB-{lang}")
    adv = _json("pdf_hardening_validation_report_v032.json")
    ids = [c["case_id"] for c in adv["adversarial_16_suite"]["cases"]] + [c["case_id"] for c in adv["benign_5_controls"]["cases"]]
    for lang, txt in (("JA", ja_rest), ("EN", en_rest)):
        miss = [i for i in ids if f"`{i}`" not in txt]
        (r.ok if not miss else r.fail)(f"appendixB-cases-{lang}", f"{len(ids)} case ids" if not miss else f"missing {miss}")

    # alignment document
    if align is not None:
        need = ["Part 0", "Part 1", "Part 2", "Part 3"]
        miss = [n for n in need if n not in align]
        (r.ok if not miss else r.fail)("alignment-parts", ",".join(miss) or "Part 0-3 present")
        rows = [ln for ln in align.split("\n") if re.match(r"^\| \[C\d{2,3}\] \|", ln)]
        tags = sorted({re.match(r"^\| (\[C\d{2,3}\])", ln).group(1) for ln in rows})
        (r.ok if tags == body_c else r.fail)("alignment-claims", f"{len(tags)} claims vs {len(body_c)} body tags")
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ja", default=str(PAPER / "BANDOG_JA_R001.md"))
    ap.add_argument("--en", default=str(PAPER / "BANDOG_EN_R001.md"))
    ap.add_argument("--align", default=str(PAPER / "BANDOG_JA_EN_Alignment_R001.md"))
    ap.add_argument("--json", default=None)
    ns = ap.parse_args(argv)
    ja = Path(ns.ja).read_text(encoding="utf-8")
    en = Path(ns.en).read_text(encoding="utf-8")
    al = Path(ns.align).read_text(encoding="utf-8") if Path(ns.align).is_file() else None
    r = run_checks(ja, en, al)
    for ln in r.passes + r.fails:
        print(ln)
    print(f"PASS {len(r.passes)}")
    print(f"FAIL {len(r.fails)}")
    if ns.json:
        Path(ns.json).write_text(json.dumps({"pass": len(r.passes), "fail": len(r.fails), "lines": r.passes + r.fails}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if r.fails else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
