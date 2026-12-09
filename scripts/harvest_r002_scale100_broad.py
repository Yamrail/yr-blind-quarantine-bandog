#!/usr/bin/env python3
r"""
YamRail Blind Quarantine — R002 Scale-100 Broad-Domain Multilingual PDF Harvester (v0.4)
Python 3.11+ stdlib only. Resumable, SHA-256 deduplicated, round-robin balanced across
14 primary languages + 9 peripheral/neighbor languages, covering broad public, infrastructure,
construction, transport, energy, disaster, health, education, law and statistics domains.

Stores ALL raw PDFs OUTSIDE Git:
  G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_scale100\
and emits SHA-256 JSONL + YAML manifests (plus blind copies in artifacts/).
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Set, Tuple

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = WORKSPACE / "artifacts"

MAX_PDF_BYTES = 10 * 1024 * 1024  # 10 MiB per PDF for high-throughput scale harvest
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) YamRail-BanDog-R002-Scale100/0.4"

# (track_group, lang_code, worldbank_lang_name)
LANGUAGE_TRACKS: List[Tuple[str, str, str]] = [
    # Primary 14 languages
    ("primary_14", "ja", "Japanese"),
    ("primary_14", "en", "English"),
    ("primary_14", "zh", "Chinese"),
    ("primary_14", "vi", "Vietnamese"),
    ("primary_14", "tl", "Tagalog"),
    ("primary_14", "ne", "Nepali"),
    ("primary_14", "id", "Indonesian"),
    ("primary_14", "th", "Thai"),
    ("primary_14", "km", "Khmer"),
    ("primary_14", "my", "Burmese"),
    ("primary_14", "mn", "Mongolian"),
    ("primary_14", "es", "Spanish"),
    ("primary_14", "pt", "Portuguese"),
    ("primary_14", "ko", "Korean"),
    # Peripheral & neighbor languages (9 tracks)
    ("adjacent_peripheral", "ar", "Arabic"),
    ("adjacent_peripheral", "fr", "French"),
    ("adjacent_peripheral", "ru", "Russian"),
    ("adjacent_peripheral", "uk", "Ukrainian"),
    ("adjacent_peripheral", "lo", "Lao"),
    ("adjacent_peripheral", "ms", "Malay"),
    ("adjacent_peripheral", "hi", "Hindi"),
    ("adjacent_peripheral", "bn", "Bengali"),
    ("adjacent_peripheral", "sw", "Swahili"),
]

# Supplementary official government/safety PDF index pages for languages with sparse WB PDFs
SUPP_PORTALS: List[Tuple[str, str, str]] = [
    ("occupational_safety", "https://www.mhlw.go.jp/stf/newpage_11114.html"),
    ("public_admin_living", "https://www.moj.go.jp/isa/guidebook_all.html"),
    ("occupational_safety", "https://www.osha.gov/languages"),
]

LINK_RE = re.compile(r'<a\s+[^>]*href\s*=\s*["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\'][^>]*>(.*?)</a>', re.I | re.S)
TAG_STRIP_RE = re.compile(r"<[^>]+>")

LANG_CUES: List[Tuple[str, re.Pattern[str]]] = [
    ("vi", re.compile(r"(?:ベトナム|viet|tieng|[\W_]vi[\W_.])", re.I)),
    ("my", re.compile(r"(?:ミャンマー|ビルマ|myanmar|burm|[\W_]my[\W_.])", re.I)),
    ("ne", re.compile(r"(?:ネパール|nepal|[\W_]ne[\W_.])", re.I)),
    ("id", re.compile(r"(?:インドネシア|indones|[\W_]id[\W_.])", re.I)),
    ("tl", re.compile(r"(?:フィリピ|タガログ|filipin|tagalog|[\W_]tl[\W_.]|[\W_]fil[\W_.])", re.I)),
    ("th", re.compile(r"(?:タイ語|thai|[\W_]th[\W_.])", re.I)),
    ("km", re.compile(r"(?:カンボジア|クメール|khmer|cambod|[\W_]km[\W_.])", re.I)),
    ("mn", re.compile(r"(?:モンゴル|mongol|[\W_]mn[\W_.])", re.I)),
    ("pt", re.compile(r"(?:ポルトガル|portug|[\W_]pt[\W_.])", re.I)),
    ("es", re.compile(r"(?:スペイン|spanis|espanol|[\W_]es[\W_.])", re.I)),
    ("ko", re.compile(r"(?:韓国|korean|hangul|[\W_]ko[\W_.])", re.I)),
    ("zh", re.compile(r"(?:中国語|chines|[\W_]zh[\W_.])", re.I)),
    ("ar", re.compile(r"(?:アラビア|arab|[\W_]ar[\W_.])", re.I)),
    ("ru", re.compile(r"(?:ロシア|russian|[\W_]ru[\W_.])", re.I)),
    ("uk", re.compile(r"(?:ウクライナ|ukrain|[\W_]uk[\W_.])", re.I)),
    ("fr", re.compile(r"(?:フランス|french|[\W_]fr[\W_.])", re.I)),
    ("sw", re.compile(r"(?:swahili|[\W_]sw[\W_.])", re.I)),
    ("en", re.compile(r"(?:英語|english|[\W_]en[\W_.])", re.I)),
    ("ja", re.compile(r"(?:日本語|japanese|[\W_]ja[\W_.])", re.I)),
]


def classify_domain(raw_meta: str) -> str:
    low = (raw_meta or "").lower()
    if any(k in low for k in ("transport", "road", "rail", "port", "energy", "power", "water", "urban", "construct", "infra", "telecom", "bridge")):
        return "infrastructure_transport_energy"
    if any(k in low for k in ("disaster", "climate", "flood", "earthquake", "hazard", "environ", "safety", "osh", "occupational")):
        return "disaster_climate_safety"
    if any(k in low for k in ("health", "medical", "educat", "social", "labor", "labour", "employ")):
        return "health_education_labor"
    if any(k in low for k in ("govern", "law", "legal", "public", "procure", "admin", "policy", "living")):
        return "public_admin_law_procurement"
    return "statistics_macro_other"


def fetch_bytes(url: str, max_bytes: int, timeout: int = 14) -> Tuple[bytes, str, int, Dict[str, str]]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        status = int(getattr(resp, "status", 200))
        final_url = resp.geturl()
        hdrs = {k.lower(): v for k, v in resp.headers.items() if k.lower() != "set-cookie"}
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("SIZE_LIMIT_EXCEEDED")
        return data, final_url, status, hdrs


def query_worldbank_candidates(wb_lang: str, rows: int = 120) -> Tuple[int, List[Tuple[str, str]]]:
    """Query World Bank WDS API with polite retry on 429/503; returns (total_available, [(pdfurl, domain)])."""
    u = (
        "https://search.worldbank.org/api/v2/wds?format=json"
        f"&rows={rows}&fl=id,pdfurl,lang,majdocty,majtheme,sectr"
        f"&lang_exact={urllib.parse.quote(wb_lang)}"
    )
    for attempt in range(3):
        try:
            raw, _, _, _ = fetch_bytes(u, max_bytes=4 * 1024 * 1024, timeout=14)
            d = json.loads(raw.decode("utf-8", errors="replace"))
            total = int(d.get("total", 0))
            docs = d.get("documents") or {}
            out: List[Tuple[str, str]] = []
            for k, doc in docs.items():
                if k == "facets" or not isinstance(doc, dict):
                    continue
                purl = (doc.get("pdfurl") or "").strip()
                if not purl or not purl.startswith(("http://", "https://")):
                    continue
                if purl.startswith("http://"):
                    purl = "https://" + purl[7:]
                meta_str = f"{doc.get('majdocty','')} {doc.get('majtheme','')} {doc.get('sectr','')}"
                out.append((purl, classify_domain(meta_str)))
            return total, out
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and attempt < 2:
                time.sleep(2.0 * (attempt + 1))
                continue
            return 0, []
        except Exception:
            if attempt < 2:
                time.sleep(1.5)
                continue
            return 0, []
    return 0, []


def _yaml_escape(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val).replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "\\n")
    return f'"{s}"'


def dump_yaml_summary(summary: Dict[str, Any]) -> str:
    lines = [
        "# BanDog R002 Scale-100 Broad-Domain Corpus Manifest Summary (YAML)",
        f"schema_id: {_yaml_escape(summary['schema_id'])}",
        f"started_at_jst: {_yaml_escape(summary['started_at_jst'])}",
        f"completed_at_jst: {_yaml_escape(summary['completed_at_jst'])}",
        f"archive_location_note: {_yaml_escape(summary['archive_location_note'])}",
        f"target_per_language: {summary['target_per_language']}",
        f"total_files: {summary['total_files']}",
        f"total_bytes: {summary['total_bytes']}",
        f"duplicates_skipped_sha256: {summary['duplicates_skipped_sha256']}",
        f"manifest_jsonl_sha256: {_yaml_escape(summary['manifest_jsonl_sha256'])}",
        "per_language_counts:",
    ]
    for k, v in sorted(summary["per_language_counts"].items()):
        lines.append(f"  {k}: {v}")
    lines.append("per_domain_counts:")
    for k, v in sorted(summary["per_domain_counts"].items()):
        lines.append(f"  {k}: {v}")
    lines.append("worldbank_api_total_available_by_lang:")
    for k, v in sorted(summary["worldbank_api_total_available_by_lang"].items()):
        lines.append(f"  {k}: {v}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Resumable Scale-100 Broad-Domain Multilingual PDF Harvester.")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--per-lang", type=int, default=100, help="Target PDFs per language (default: 100)")
    ap.add_argument("--max-runtime-sec", type=int, default=240, help="Soft wall-clock budget per batch run (resumable)")
    ap.add_argument("--workers", type=int, default=6, help="Concurrent PDF download workers")
    args = ap.parse_args()

    if args.out_dir:
        out_dir = pathlib.Path(args.out_dir)
    else:
        cr = os.environ.get("YR_CORPUS_ROOT")
        if not cr:
            print("ERROR: set --out-dir or YR_CORPUS_ROOT", file=sys.stderr)
            return 2
        out_dir = pathlib.Path(cr) / "corpus_multilingual_r002_scale100"

    out_dir.mkdir(parents=True, exist_ok=True)
    jst = dt.timezone(dt.timedelta(hours=9))
    started_at = dt.datetime.now(jst).isoformat(timespec="seconds")
    t0 = time.monotonic()

    # Resume from existing MANIFEST.jsonl if present
    manifest_jsonl_path = out_dir / "MANIFEST.jsonl"
    records: List[Dict[str, Any]] = []
    seen_hashes: Set[str] = set()
    seen_urls: Set[str] = set()
    per_lang_counts: Dict[str, int] = {lc: 0 for _, lc, _ in LANGUAGE_TRACKS}
    per_domain_counts: collections.Counter[str] = collections.Counter()
    dups_skipped = 0

    if manifest_jsonl_path.is_file():
        for ln in manifest_jsonl_path.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            records.append(r)
            seen_hashes.add(r["sha256"])
            seen_urls.add(r["source_url"])
            lc = r["lang_code"]
            per_lang_counts[lc] = per_lang_counts.get(lc, 0) + 1
            per_domain_counts[r["domain_category"]] += 1
        print(f"RESUMED: {len(records)} existing records loaded from {manifest_jsonl_path.name}")

    # Step 1: Discover candidate URLs across all 23 tracks from World Bank WDS API (polite 0.8s spacing)
    candidates_by_lang: Dict[str, List[Tuple[str, str, str]]] = {lc: [] for _, lc, _ in LANGUAGE_TRACKS}
    wb_totals: Dict[str, int] = {}
    group_map = {lc: grp for grp, lc, _ in LANGUAGE_TRACKS}

    for grp, lc, wb_name in LANGUAGE_TRACKS:
        if per_lang_counts.get(lc, 0) >= args.per_lang:
            continue
        tot, cands = query_worldbank_candidates(wb_name, rows=min(140, args.per_lang + 40))
        wb_totals[lc] = tot
        for purl, dom in cands:
            if purl not in seen_urls:
                candidates_by_lang[lc].append((purl, dom, "worldbank_wds"))
        time.sleep(0.8)

    # Also harvest supplementary official safety/admin portal links for any sparse tracks
    for dom_cat, portal_url in SUPP_PORTALS:
        try:
            raw_html, final_url, _, _ = fetch_bytes(portal_url, max_bytes=3 * 1024 * 1024, timeout=12)
            html_txt = raw_html.decode("utf-8", errors="replace")
            for m in LINK_RE.finditer(html_txt):
                abs_u = urllib.parse.urljoin(final_url, m.group(1).strip())
                if abs_u in seen_urls or not abs_u.startswith(("http://", "https://")):
                    continue
                anchor = TAG_STRIP_RE.sub(" ", m.group(2)).strip()
                combo = f"{urllib.parse.unquote(abs_u)} {anchor}"
                for lc, pat in LANG_CUES:
                    if pat.search(combo) and lc in candidates_by_lang:
                        candidates_by_lang[lc].append((abs_u, dom_cat, "official_portal"))
                        break
        except Exception:
            continue

    print(f"DISCOVERY_DONE in {time.monotonic() - t0:.1f}s: wb_totals_nonzero={sum(1 for v in wb_totals.values() if v > 0)}/23")

    # Step 2: Round-robin balanced download queue so EVERY language builds up evenly!
    rr_queue: List[Tuple[str, str, str, str]] = []
    max_len = max((len(v) for v in candidates_by_lang.values()), default=0)
    for idx in range(max_len):
        for _, lc, _ in LANGUAGE_TRACKS:
            cands = candidates_by_lang[lc]
            if idx < len(cands):
                purl, dom, src_kind = cands[idx]
                rr_queue.append((lc, purl, dom, src_kind))

    def _download_one(item: Tuple[str, str, str, str]) -> Optional[Tuple[str, str, str, str, bytes, str, int, Dict[str, str]]]:
        lc, purl, dom, src_kind = item
        try:
            data, final_url, status, hdrs = fetch_bytes(purl, max_bytes=MAX_PDF_BYTES, timeout=12)
            if not data.startswith(b"%PDF-"):
                return None
            return (lc, purl, dom, src_kind, data, final_url, status, hdrs)
        except Exception:
            return None

    # Process in waves of 24 concurrent items until target or soft wall-clock budget reached
    q_pos = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        while q_pos < len(rr_queue) and (time.monotonic() - t0) < args.max_runtime_sec:
            batch: List[Tuple[str, str, str, str]] = []
            while q_pos < len(rr_queue) and len(batch) < 24:
                item = rr_queue[q_pos]
                q_pos += 1
                lc, purl, _, _ = item
                if per_lang_counts.get(lc, 0) >= args.per_lang or purl in seen_urls:
                    continue
                seen_urls.add(purl)
                batch.append(item)
            if not batch:
                break
            for res in pool.map(_download_one, batch):
                if res is None:
                    continue
                lc, _, dom, src_kind, data, final_url, status, hdrs = res
                if per_lang_counts.get(lc, 0) >= args.per_lang:
                    continue
                sha = hashlib.sha256(data).hexdigest()
                if sha in seen_hashes:
                    dups_skipped += 1
                    continue
                seen_hashes.add(sha)
                per_lang_counts[lc] = per_lang_counts.get(lc, 0) + 1
                per_domain_counts[dom] += 1
                idx_num = per_lang_counts[lc]
                grp = group_map[lc]
                stored_name = f"s100_{grp[:3]}_{lc}_{idx_num:03d}_{sha[:12]}.pdf"
                (out_dir / stored_name).write_bytes(data)
                rec = {
                    "stored_filename": stored_name,
                    "track_group": grp,
                    "lang_code": lc,
                    "domain_category": dom,
                    "source_kind": src_kind,
                    "source_domain": (urllib.parse.urlparse(final_url).hostname or "").lower(),
                    "source_url": final_url,
                    "fetched_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
                    "http_status": status,
                    "content_type": hdrs.get("content-type", "application/pdf"),
                    "size_bytes": len(data),
                    "sha256": sha,
                }
                records.append(rec)

    jsonl_txt = "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + ("\n" if records else "")
    jsonl_sha = hashlib.sha256(jsonl_txt.encode("utf-8")).hexdigest()

    summary = {
        "schema_id": "yr.bandog.r002_scale100_broad_manifest.v1",
        "started_at_jst": started_at,
        "completed_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
        "archive_location_note": r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_scale100 (Outside Git)",
        "target_per_language": args.per_lang,
        "total_files": len(records),
        "total_bytes": sum(r["size_bytes"] for r in records),
        "duplicates_skipped_sha256": dups_skipped,
        "manifest_jsonl_sha256": jsonl_sha,
        "per_language_counts": per_lang_counts,
        "per_domain_counts": dict(per_domain_counts),
        "worldbank_api_total_available_by_lang": wb_totals,
    }
    yaml_txt = dump_yaml_summary(summary)

    manifest_jsonl_path.write_text(jsonl_txt, encoding="utf-8")
    (out_dir / "MANIFEST.yaml").write_text(yaml_txt, encoding="utf-8")
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS_DIR / "scale100_r002_manifest.jsonl").write_text(jsonl_txt, encoding="utf-8")
    (ARTIFACTS_DIR / "scale100_r002_manifest.yaml").write_text(yaml_txt, encoding="utf-8")

    print(f"SCALE100_HARVEST_DONE in {time.monotonic() - t0:.1f}s: total_files={len(records)} total_bytes={summary['total_bytes']} dups={dups_skipped} sha={jsonl_sha}")
    print("PER_LANG:", {k: v for k, v in per_lang_counts.items() if v > 0})
    print("PER_DOMAIN:", dict(per_domain_counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
