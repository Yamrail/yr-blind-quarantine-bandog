#!/usr/bin/env python3
"""Automated geometric & typographic PDF layout auditor using PyMuPDF.

Checks each PDF for:
  1. Tectonic log warnings: Overfull \\hbox / Overfull \\vbox == 0 (when --log-dir is given).
  2. Text span bounding-box overlaps across distinct lines/columns/labels == 0.
  3. Page margin clipping and footer-band intrusion == 0.
  4. Known typos, replacement chars (U+FFFD), unresolved refs (??), placeholders == 0.

Usage:
    python scripts/audit_pdf_layout.py paper/BANDOG_JA_R001.pdf paper/BANDOG_EN_R001.pdf paper/BANDOG_JA_EN_Alignment_R001.pdf
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pymupdf

BAD_PATTERNS = [
    "1stat",
    "1lama",
    "Iが作成",
    "ペンチマーク",
    "派生值",
    "%%E0F",
    "2.24箱",
    "2.24 箱",
    "??",
    "Missing character",
    "【著者記入】",
    "[Author to complete]",
    "title only",
]

PATH_LEAK_RE = re.compile(r"[A-Za-z]:\\Users\\|/Users/|/home/[a-z]|AppData")


def _rect_intersection(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> Tuple[float, float]:
    ix0 = max(a[0], b[0])
    iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2])
    iy1 = min(a[3], b[3])
    return max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)


def audit_pdf(pdf_path: Path) -> Dict[str, Any]:
    doc = pymupdf.open(str(pdf_path))
    overlaps: List[Dict[str, Any]] = []
    clips: List[Dict[str, Any]] = []
    typos: Dict[str, int] = {}
    ufffd_count = 0
    path_leaks: List[str] = []

    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    user_re = re.compile(r"(?<![A-Za-z])" + re.escape(user) + r"(?![A-Za-z])", re.I) if len(user) >= 3 else None

    for pno in range(len(doc)):
        page = doc[pno]
        pw, ph = page.rect.width, page.rect.height
        full_txt = page.get_text("text")
        ufffd_count += full_txt.count("\ufffd")
        for pat in BAD_PATTERNS:
            c = full_txt.count(pat)
            if c:
                typos[pat] = typos.get(pat, 0) + c
        for m in PATH_LEAK_RE.findall(full_txt):
            path_leaks.append(f"p{pno+1}:{m}")
        if user_re and user_re.search(full_txt):
            path_leaks.append(f"p{pno+1}:<os_user>")

        # Collect non-empty line-level or span-level boxes
        # Merge adjacent spans on the same line that share nearly identical y and small x gap,
        # OR check span-vs-span across distinct lines/blocks.
        spans: List[Dict[str, Any]] = []
        d = page.get_text("dict")
        for bi, blk in enumerate(d.get("blocks", [])):
            if blk.get("type") != 0:
                continue
            for li, line in enumerate(blk.get("lines", [])):
                for si, sp in enumerate(line.get("spans", [])):
                    txt = (sp.get("text") or "").strip()
                    if not txt:
                        continue
                    x0, y0, x1, y1 = sp["bbox"]
                    # Skip tiny math/punctuation glyphs <= 2pt wide that can legitimately sit tight
                    spans.append({
                        "bi": bi,
                        "li": li,
                        "si": si,
                        "bbox": (x0, y0, x1, y1),
                        "text": txt,
                        "size": sp.get("size", 0.0),
                    })
                    # Margin / clip checks
                    is_page_num = bool(re.fullmatch(r"\d{1,3}", txt)) and y0 > ph - 50 and abs((x0 + x1) / 2 - pw / 2) < 40
                    if x0 < 12.0 or x1 > pw - 12.0 or y0 < 12.0 or y1 > ph - 12.0:
                        clips.append({
                            "page": pno + 1,
                            "reason": "page_edge_clip",
                            "bbox": [round(v, 1) for v in (x0, y0, x1, y1)],
                            "text": txt[:40],
                        })
                    elif not is_page_num and y1 > ph - 38.0:
                        clips.append({
                            "page": pno + 1,
                            "reason": "footer_band_intrusion",
                            "bbox": [round(v, 1) for v in (x0, y0, x1, y1)],
                            "text": txt[:40],
                        })

        # Pairwise overlap check between spans from DIFFERENT lines or blocks
        n = len(spans)
        for i in range(n):
            a = spans[i]
            for j in range(i + 1, n):
                b = spans[j]
                if a["bi"] == b["bi"] and a["li"] == b["li"]:
                    continue
                iw, ih = _rect_intersection(a["bbox"], b["bbox"])
                # Require meaningful 2D overlap (not just 1-2pt vertical ascender/descender touch between normal lines)
                min_h = min(a["bbox"][3] - a["bbox"][1], b["bbox"][3] - b["bbox"][1])
                if iw >= 2.0 and ih >= max(3.5, 0.35 * min_h):
                    overlaps.append({
                        "page": pno + 1,
                        "iw": round(iw, 1),
                        "ih": round(ih, 1),
                        "a_text": a["text"][:35],
                        "b_text": b["text"][:35],
                        "a_bbox": [round(v, 1) for v in a["bbox"]],
                        "b_bbox": [round(v, 1) for v in b["bbox"]],
                    })

    return {
        "pdf": pdf_path.name,
        "pages": len(doc),
        "bytes": pdf_path.stat().st_size,
        "overlaps_count": len(overlaps),
        "overlaps_sample": overlaps[:15],
        "clips_count": len(clips),
        "clips_sample": clips[:15],
        "ufffd_count": ufffd_count,
        "typos": typos,
        "path_leaks": path_leaks,
        "pass": (len(overlaps) == 0 and len(clips) == 0 and ufffd_count == 0 and not typos and not path_leaks),
    }


def audit_logs(log_dir: Path) -> Dict[str, Any]:
    overfull_h = 0
    overfull_v = 0
    details: List[str] = []
    for p in sorted(log_dir.glob("*.build.log")):
        txt = p.read_text(encoding="utf-8", errors="replace")
        for ln in txt.splitlines():
            if "Overfull \\hbox" in ln:
                overfull_h += 1
                details.append(f"{p.name}: {ln.strip()}")
            elif "Overfull \\vbox" in ln:
                overfull_v += 1
                details.append(f"{p.name}: {ln.strip()}")
    return {
        "overfull_hbox": overfull_h,
        "overfull_vbox": overfull_v,
        "details_sample": details[:20],
        "pass": (overfull_h == 0 and overfull_v == 0),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdfs", nargs="+", help="PDF files to audit")
    ap.add_argument("--log-dir", default=None, help="Optional directory containing *.build.log from Tectonic")
    ap.add_argument("--json", default=None, help="Optional JSON report path")
    ns = ap.parse_args(argv)

    results = [audit_pdf(Path(p)) for p in ns.pdfs]
    log_res = audit_logs(Path(ns.log_dir)) if ns.log_dir else None

    all_pass = all(r["pass"] for r in results) and (log_res["pass"] if log_res else True)
    for r in results:
        status = "PASS" if r["pass"] else "FAIL"
        print(
            f"[{status}] {r['pdf']}: pages={r['pages']} overlaps={r['overlaps_count']} "
            f"clips={r['clips_count']} ufffd={r['ufffd_count']} typos={r['typos']} leaks={len(r['path_leaks'])}"
        )
        for ov in r["overlaps_sample"][:5]:
            print(f"   OVERLAP p{ov['page']}: ({ov['iw']}x{ov['ih']}pt) {ov['a_text']!r} <-> {ov['b_text']!r}")
        for cl in r["clips_sample"][:5]:
            print(f"   CLIP p{cl['page']} ({cl['reason']}): {cl['bbox']} {cl['text']!r}")
    if log_res:
        lstat = "PASS" if log_res["pass"] else "FAIL"
        print(f"[{lstat}] Tectonic logs: overfull_hbox={log_res['overfull_hbox']} overfull_vbox={log_res['overfull_vbox']}")
        for d in log_res["details_sample"][:10]:
            print(f"   LOG: {d}")

    if ns.json:
        Path(ns.json).write_text(
            json.dumps({"all_pass": all_pass, "pdfs": results, "tectonic_logs": log_res}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
