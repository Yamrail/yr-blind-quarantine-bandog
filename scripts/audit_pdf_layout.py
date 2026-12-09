#!/usr/bin/env python3
"""Automated geometric, typographic, font-uniformity, URL-link, and content-integrity PDF auditor (PyMuPDF).

Checks each PDF for:
  1. Tectonic log warnings: Overfull \\hbox / Overfull \\vbox == 0 (when --log-dir is given).
  2. Text span bounding-box overlaps across distinct lines/columns/labels == 0.
  3. Page margin clipping and footer-band intrusion == 0.
  4. Body paragraph font-size uniformity: all body-prose pages match dominant body_pt (~10.0 pt +/- 0.5 pt).
  5. Clickable PDF URI link annotations (get_links) valid and 0 domain mid-breaks (e.g. go.\\njp).
  6. Content integrity: 0 raw Bidi controls (U+202A..U+202E, U+2066..U+2069), 0 empty table-header-only pages,
     0 known conversion bugs / typos / U+FFFD / placeholders / personal paths.

Usage:
    python scripts/audit_pdf_layout.py paper/BANDOG_JA_R001.pdf paper/BANDOG_EN_R001.pdf paper/BANDOG_JA_EN_Alignment_R001.pdf
"""
from __future__ import annotations

import argparse
import collections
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
    "_init_.py",
    "13 11×10",
    "¥b",
    "S066.1",
    "wheneverfile_reador",
    "recomputessnapshotof",
]

RAW_BIDI_RE = re.compile(r"[\u202a-\u202e\u2066-\u2069]")
DOMAIN_BREAK_RE = re.compile(
    r"(?:www\.[a-z0-9.-]+\.\s*\n\s*(?:go|co|lg|ac|or|ne|jp|com|org|gov|edu)\b|"
    r"\.(?:go|co|lg|ac)\.\s*\n\s*jp\b)",
    re.IGNORECASE,
)
PATH_LEAK_RE = re.compile(r"[A-Za-z]:\\Users\\|/Users/|/home/[a-z]|AppData")


def _rect_intersection(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> Tuple[float, float]:
    ix0 = max(a[0], b[0])
    iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2])
    iy1 = min(a[3], b[3])
    return max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)


def audit_pdf(pdf_path: Path) -> Dict[str, Any]:
    doc = pymupdf.open(str(pdf_path))
    is_alignment = "Alignment" in pdf_path.name
    overlaps: List[Dict[str, Any]] = []
    clips: List[Dict[str, Any]] = []
    typos: Dict[str, int] = {}
    ufffd_count = 0
    path_leaks: List[str] = []
    raw_bidi_hits: List[str] = []
    domain_breaks: List[str] = []
    empty_table_pages: List[int] = []

    uri_links_total = 0
    broken_uri_links: List[str] = []
    font_size_anomalies: List[Dict[str, Any]] = []

    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    user_re = re.compile(r"(?<![A-Za-z])" + re.escape(user) + r"(?![A-Za-z])", re.I) if len(user) >= 3 else None

    # First pass: determine dominant body serif font size from page 1
    p1_sizes = collections.Counter()
    for blk in doc[0].get_text("dict").get("blocks", []):
        if blk.get("type") != 0:
            continue
        for ln in blk.get("lines", []):
            for sp in ln.get("spans", []):
                t = (sp.get("text") or "").strip()
                if t and "Mincho" in (sp.get("font") or "") and 8.5 <= sp.get("size", 0) <= 11.5:
                    p1_sizes[round(sp["size"], 1)] += len(t)
    expected_body_pt = p1_sizes.most_common(1)[0][0] if p1_sizes else 10.0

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
        if RAW_BIDI_RE.search(full_txt):
            raw_bidi_hits.append(f"p{pno+1}")
        for m in DOMAIN_BREAK_RE.findall(full_txt):
            domain_breaks.append(f"p{pno+1}:{m!r}")

        # Check clickable URI links
        for lnk in page.get_links():
            uri = lnk.get("uri")
            if uri:
                uri_links_total += 1
                if any(ch.isspace() for ch in uri) or not (uri.startswith("http://") or uri.startswith("https://")):
                    broken_uri_links.append(f"p{pno+1}:{uri!r}")

        spans: List[Dict[str, Any]] = []
        body_text_chars = 0
        d = page.get_text("dict")
        for bi, blk in enumerate(d.get("blocks", [])):
            if blk.get("type") != 0:
                continue
            blk_x0, blk_y0, blk_x1, blk_y1 = blk["bbox"]
            # Check body-prose paragraph blocks (full-width serif prose, excluding headers/footers/tables/figures/code)
            blk_txt = ""
            blk_serif_sizes = collections.Counter()
            blk_mono_chars = 0
            blk_bold_chars = 0
            line_x0s: List[float] = []
            for li, line in enumerate(blk.get("lines", [])):
                ln_bbox = line.get("bbox")
                if ln_bbox:
                    line_x0s.append(ln_bbox[0])
                for si, sp in enumerate(line.get("spans", [])):
                    txt = (sp.get("text") or "").strip()
                    if not txt:
                        continue
                    x0, y0, x1, y1 = sp["bbox"]
                    font = sp.get("font") or ""
                    sz = round(sp.get("size", 0.0), 1)
                    spans.append({
                        "bi": bi, "li": li, "si": si,
                        "bbox": (x0, y0, x1, y1),
                        "text": txt, "size": sz, "font": font,
                    })
                    is_header_footer = (y1 < 55.0) or (y0 > ph - 55.0)
                    if not is_header_footer:
                        body_text_chars += len(txt)
                        blk_txt += txt
                        if "bold" in font.lower() or (sp.get("flags", 0) & 16):
                            blk_bold_chars += len(txt)
                        if "Consolas" in font or "Mono" in font or "Gothic" in font:
                            blk_mono_chars += len(txt)
                        elif "Mincho" in font or "Roman" in font:
                            blk_serif_sizes[sz] += len(txt)

                    is_page_num = bool(re.fullmatch(r"\d{1,3}", txt)) and y0 > ph - 55 and abs((x0 + x1) / 2 - pw / 2) < 40
                    if x0 < 12.0 or x1 > pw - 12.0 or y0 < 12.0 or y1 > ph - 12.0:
                        clips.append({
                            "page": pno + 1, "reason": "page_edge_clip",
                            "bbox": [round(v, 1) for v in (x0, y0, x1, y1)], "text": txt[:40],
                        })
                    elif not is_page_num and y1 > ph - 38.0:
                        clips.append({
                            "page": pno + 1, "reason": "footer_band_intrusion",
                            "bbox": [round(v, 1) for v in (x0, y0, x1, y1)], "text": txt[:40],
                        })

            # Body paragraph font-size uniformity check:
            # Wide (>= 360 pt) non-bold, non-table serif prose block (>= 80 chars, < 30% mono)
            blk_w = blk_x1 - blk_x0
            is_table_block = any(lx > blk_x0 + 60.0 for lx in line_x0s)
            is_heading_block = bool(blk_txt) and (blk_bold_chars >= 0.75 * len(blk_txt))
            if (
                not is_alignment
                and not is_table_block
                and not is_heading_block
                and blk_w >= 360.0
                and len(blk_txt) >= 80
                and blk_mono_chars < 0.30 * len(blk_txt)
                and blk_serif_sizes
                and not blk_txt.startswith(("図 ", "Figure "))
            ):
                dom_sz = blk_serif_sizes.most_common(1)[0][0]
                if dom_sz < 11.8 and abs(dom_sz - expected_body_pt) > 0.5:
                    font_size_anomalies.append({
                        "page": pno + 1,
                        "dominant_pt": dom_sz,
                        "expected_pt": expected_body_pt,
                        "sample": blk_txt[:50],
                    })

        # Empty table-header-only page check (non-header/footer body text < 35 chars)
        if body_text_chars < 35:
            empty_table_pages.append(pno + 1)

        # Pairwise overlap check between spans from DIFFERENT lines or blocks
        n = len(spans)
        for i in range(n):
            a = spans[i]
            for j in range(i + 1, n):
                b = spans[j]
                if a["bi"] == b["bi"] and a["li"] == b["li"]:
                    continue
                iw, ih = _rect_intersection(a["bbox"], b["bbox"])
                min_h = min(a["bbox"][3] - a["bbox"][1], b["bbox"][3] - b["bbox"][1])
                if iw >= 2.0 and ih >= max(3.5, 0.35 * min_h):
                    overlaps.append({
                        "page": pno + 1, "iw": round(iw, 1), "ih": round(ih, 1),
                        "a_text": a["text"][:35], "b_text": b["text"][:35],
                        "a_bbox": [round(v, 1) for v in a["bbox"]],
                        "b_bbox": [round(v, 1) for v in b["bbox"]],
                    })

    # For JA and EN papers, expect clickable URI links (>= 25 for S08 + S06.3)
    links_ok = (len(broken_uri_links) == 0) and (True if is_alignment else uri_links_total >= 25)
    passed = (
        len(overlaps) == 0
        and len(clips) == 0
        and ufffd_count == 0
        and not typos
        and not path_leaks
        and not raw_bidi_hits
        and not domain_breaks
        and not empty_table_pages
        and not font_size_anomalies
        and links_ok
    )
    return {
        "pdf": pdf_path.name,
        "pages": len(doc),
        "bytes": pdf_path.stat().st_size,
        "expected_body_pt": expected_body_pt,
        "font_size_anomalies_count": len(font_size_anomalies),
        "font_size_anomalies_sample": font_size_anomalies[:10],
        "uri_links_total": uri_links_total,
        "broken_uri_links": broken_uri_links[:10],
        "domain_breaks": domain_breaks[:10],
        "raw_bidi_hits": raw_bidi_hits[:10],
        "empty_table_pages": empty_table_pages,
        "overlaps_count": len(overlaps),
        "overlaps_sample": overlaps[:15],
        "clips_count": len(clips),
        "clips_sample": clips[:15],
        "ufffd_count": ufffd_count,
        "typos": typos,
        "path_leaks": path_leaks,
        "pass": passed,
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
            f"[{status}] {r['pdf']}: pages={r['pages']} body_pt={r['expected_body_pt']} "
            f"font_anom={r['font_size_anomalies_count']} uri_links={r['uri_links_total']} "
            f"broken_uri={len(r['broken_uri_links'])} domain_brk={len(r['domain_breaks'])} "
            f"bidi_raw={len(r['raw_bidi_hits'])} empty_tbl_pg={r['empty_table_pages']} "
            f"overlaps={r['overlaps_count']} clips={r['clips_count']} ufffd={r['ufffd_count']} typos={r['typos']}"
        )
        for a in r["font_size_anomalies_sample"][:5]:
            print(f"   FONT_ANOM p{a['page']}: {a['dominant_pt']}pt != {a['expected_pt']}pt :: {a['sample']!r}")
        for d in r["domain_breaks"][:5]:
            print(f"   DOMAIN_BRK: {d}")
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
