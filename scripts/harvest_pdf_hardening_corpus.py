#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Real-World PDF Hardening Corpus Harvester (v0.3.2)
Python 3.11+ stdlib only.
Harvests 20-30 additional real-world PDFs from allowlisted Japanese infrastructure
and government domains (NEXCO, Hanshin Exp, Shutoko, NTT West, MLIT, NTA, Digital,
MOJ, MHLW, METI) with strict %PDF- magic-byte check and SHA-256 deduplication
against existing 32 PDFs.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import ssl
import sys
import urllib.parse
import urllib.request
from typing import Dict, List, Set, Tuple

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = WORKSPACE / "corpus_pdf_hardening"
EXISTING_PDF_DIRS = [
    WORKSPACE / "corpus_gov_independent",
    WORKSPACE.parent / "infra_corpus_survey_r3_20261208" / "corpus",
]

ALLOWED_SUFFIXES = (
    ".go.jp",
    ".lg.jp",
    ".c-nexco.co.jp",
    ".e-nexco.co.jp",
    ".w-nexco.co.jp",
    ".ri-nexco.co.jp",
    ".hanshin-exp.co.jp",
    ".shutoko.jp",
    ".ntt-west.co.jp",
)
ALLOWED_EXACT = {
    "c-nexco.co.jp",
    "e-nexco.co.jp",
    "w-nexco.co.jp",
    "ri-nexco.co.jp",
    "hanshin-exp.co.jp",
    "shutoko.jp",
    "ntt-west.co.jp",
}

MAX_PDF_BYTES = 12 * 1024 * 1024  # 12 MiB cap
TARGET_NEW_COUNT = 26
PER_SEED_LIMIT = 4

# Curated official index pages covering CAD/OCG, technical specs, AcroForm/e-sig, scanned notices, manuals
SEED_PAGES: List[Tuple[str, str]] = [
    ("nexco_c_proc", "https://www.c-nexco.co.jp/corporate/contract/"),
    ("nexco_c_corp", "https://www.c-nexco.co.jp/corporate/"),
    ("nexco_w_proc", "https://corp.w-nexco.co.jp/procurement/"),
    ("shutoko_home", "https://www.shutoko.co.jp/"),
    ("shutoko_corp", "https://www.shutoko.co.jp/company/"),
    ("mlit_tec", "https://www.mlit.go.jp/tec/tec_tk_000037.html"),
    ("mlit_road", "https://www.mlit.go.jp/road/ir/ir-council/"),
    ("nta_shinkoku", "https://www.nta.go.jp/taxes/tetsuzuki/shinsei/annai/shinkoku/mokuji.htm"),
    ("nta_hojin", "https://www.nta.go.jp/taxes/tetsuzuki/shinsei/annai/hojin/mokuji.htm"),
    ("env_ghg", "https://ghg-santeikohyo.env.go.jp/manual"),
    ("meti_hojo", "https://www.meti.go.jp/information/publicoffer/kobo.html"),
    ("nexco_e_proc", "https://www.e-nexco.co.jp/bids/"),
    ("hanshin_bid", "https://www.hanshin-exp.co.jp/company/nyusatsu/"),
    ("ntt_west_tech", "https://www.ntt-west.co.jp/open/"),
    ("moj_reg", "https://www.moj.go.jp/MINJI/minji05_00343.html"),
    ("mhlw_esig", "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/koyou/koyouhoken/index_00003.html"),
]

# Also allow www.shutoko.co.jp (official corporate domain of Metropolitan Expressway)
ALLOWED_SUFFIXES_EXT = ALLOWED_SUFFIXES + (".shutoko.co.jp",)
ALLOWED_EXACT_EXT = ALLOWED_EXACT | {"shutoko.co.jp"}

HREF_RE = re.compile(r'href\s*=\s*["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\']', re.IGNORECASE)
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) YamRail-BlindQuarantine-Research/0.3.2"


def is_allowed_host(url: str) -> bool:
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
    except Exception:
        return False
    if host in ALLOWED_EXACT_EXT:
        return True
    return any(host.endswith(suf) for suf in ALLOWED_SUFFIXES_EXT)


def fetch_url(url: str, max_bytes: int, timeout: int = 15) -> Tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        final_url = resp.geturl()
        if not is_allowed_host(final_url):
            raise ValueError(f"REDIRECT_OUTSIDE_ALLOWLIST:{urllib.parse.urlparse(final_url).hostname}")
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("SIZE_LIMIT_EXCEEDED")
        return data, final_url


def load_existing_hashes() -> Set[str]:
    hashes: Set[str] = set()
    for d in EXISTING_PDF_DIRS:
        if not d.exists():
            continue
        for p in d.rglob("*.pdf"):
            if p.is_file():
                hashes.add(hashlib.sha256(p.read_bytes()).hexdigest())
    if OUT_DIR.exists():
        for p in OUT_DIR.glob("*.pdf"):
            if p.is_file():
                hashes.add(hashlib.sha256(p.read_bytes()).hexdigest())
    return hashes


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    existing_hashes = load_existing_hashes()
    manifest_path = OUT_DIR / "pdf_hardening_manifest.json"
    records: List[Dict[str, object]] = []
    if manifest_path.exists():
        try:
            old = json.loads(manifest_path.read_text(encoding="utf-8"))
            records = list(old.get("specimens", []))
        except Exception:
            records = []

    already_count = len(list(OUT_DIR.glob("*.pdf")))
    if already_count >= TARGET_NEW_COUNT:
        print(f"ALREADY_HARVESTED: {already_count} PDFs in {OUT_DIR}")
        return 0

    seen_urls: Set[str] = set(str(r.get("source_url", "")) for r in records)
    seq = already_count

    for seed_tag, seed_url in SEED_PAGES:
        if seq >= TARGET_NEW_COUNT:
            break
        if not is_allowed_host(seed_url):
            continue
        try:
            html_bytes, resolved_seed = fetch_url(seed_url, max_bytes=2 * 1024 * 1024, timeout=12)
            html_text = html_bytes.decode("utf-8", errors="ignore")
        except Exception as exc:
            print(f"SEED_SKIP {seed_tag}: {type(exc).__name__}")
            continue

        pdf_links: List[str] = []
        for m in HREF_RE.finditer(html_text):
            href = m.group(1).strip()
            abs_url = urllib.parse.urljoin(resolved_seed, href)
            if abs_url in seen_urls or not is_allowed_host(abs_url):
                continue
            if abs_url not in pdf_links:
                pdf_links.append(abs_url)

        got_from_seed = 0
        for pdf_url in pdf_links:
            if seq >= TARGET_NEW_COUNT or got_from_seed >= PER_SEED_LIMIT:
                break
            seen_urls.add(pdf_url)
            try:
                blob, final_url = fetch_url(pdf_url, max_bytes=MAX_PDF_BYTES, timeout=18)
            except Exception:
                continue
            if not blob[:512].lstrip().startswith(b"%PDF-"):
                continue
            h = hashlib.sha256(blob).hexdigest()
            if h in existing_hashes:
                continue
            existing_hashes.add(h)
            seq += 1
            got_from_seed += 1
            sid = f"PDFH_{seq:03d}_{seed_tag}_{h[:8]}"
            out_file = OUT_DIR / f"{sid}.pdf"
            out_file.write_bytes(blob)
            host = urllib.parse.urlparse(final_url).hostname or ""
            records.append(
                {
                    "specimen_id": sid,
                    "filename": out_file.name,
                    "seed_tag": seed_tag,
                    "source_host": host,
                    "source_url": final_url,
                    "size_bytes": len(blob),
                    "sha256": h,
                }
            )
            print(f"SAVED [{seq}/{TARGET_NEW_COUNT}] {sid}.pdf ({len(blob)} B) host={host}")

    manifest = {
        "document": "YR_PDF_HARDENING_CORPUS_MANIFEST_20261208",
        "count": len(records),
        "specimens": records,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"HARVEST_DONE: total_new={len(records)} dir={OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
