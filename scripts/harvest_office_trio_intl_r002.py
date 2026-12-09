#!/usr/bin/env python3
r"""
YamRail Blind Quarantine — R002 International / Multilingual Office Trio (.docx / .xlsx / .pptx) Harvester (v0.4)
Python 3.11+ stdlib only.

Discovers and harvests real live public / international / native-country .docx, .xlsx, and .pptx
files across the 14 R002 baseline languages + peripheral/neighbor languages using:
  1) UN OCHA Humanitarian Data Exchange (HDX) CKAN API (XLSX / DOCX / PPTX resources)
  2) World Bank Documents & Reports API v2 (lang_exact filtered official DOCX / XLSX)
  3) Official public safety / infrastructure / multilateral HTML portals (OSHA, GOV.UK, etc.)

Validates OOXML ZIP magic + [Content_Types].xml + format root XML (word/ / xl/ / ppt/),
deduplicates by SHA-256, stores raw files OUTSIDE Git at:
  G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio_intl\
and emits SHA-256 JSONL + YAML manifests (plus blind copies in artifacts/).
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import datetime as dt
import hashlib
import io
import json
import pathlib
import re
import ssl
import sys
import urllib.parse
import urllib.request
import zipfile
from typing import Any, Dict, List, Optional, Set, Tuple

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = WORKSPACE / "artifacts"

MAX_FILE_BYTES = 14 * 1024 * 1024  # 14 MiB cap
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) YamRail-BanDog-R002-OfficeTrio-Intl/0.4"
OFFICE_LINK_RE = re.compile(
    r'href\s*=\s*["\']([^"\']+\.(?:docx|xlsx|pptx)(?:\?[^"\']*)?)["\']',
    re.IGNORECASE,
)

# 1) HDX CKAN queries: (lang_tag, lang_group, domain_category, query_term, format_filter)
HDX_QUERIES: List[Tuple[str, str, str, str, str]] = [
    # 14 baseline languages (via country/regional humanitarian/disaster/infra datasets)
    ("ne", "baseline_14", "disaster_safety", "nepal", "XLSX"),
    ("ne", "baseline_14", "disaster_safety", "nepal", "DOCX"),
    ("ne", "baseline_14", "disaster_safety", "nepal", "PPTX"),
    ("my", "baseline_14", "disaster_safety", "myanmar", "XLSX"),
    ("my", "baseline_14", "disaster_safety", "myanmar", "DOCX"),
    ("my", "baseline_14", "disaster_safety", "myanmar", "PPTX"),
    ("km", "baseline_14", "disaster_safety", "cambodia", "XLSX"),
    ("km", "baseline_14", "disaster_safety", "cambodia", "DOCX"),
    ("km", "baseline_14", "disaster_safety", "cambodia", "PPTX"),
    ("th", "baseline_14", "disaster_safety", "thailand", "XLSX"),
    ("th", "baseline_14", "disaster_safety", "thailand", "DOCX"),
    ("vi", "baseline_14", "disaster_safety", "vietnam", "XLSX"),
    ("vi", "baseline_14", "disaster_safety", "vietnam", "DOCX"),
    ("tl", "baseline_14", "disaster_safety", "philippines", "XLSX"),
    ("tl", "baseline_14", "disaster_safety", "philippines", "DOCX"),
    ("tl", "baseline_14", "disaster_safety", "philippines", "PPTX"),
    ("id", "baseline_14", "disaster_safety", "indonesia", "XLSX"),
    ("id", "baseline_14", "disaster_safety", "indonesia", "DOCX"),
    ("id", "baseline_14", "disaster_safety", "indonesia", "PPTX"),
    ("mn", "baseline_14", "disaster_safety", "mongolia", "XLSX"),
    ("mn", "baseline_14", "disaster_safety", "mongolia", "DOCX"),
    ("es", "baseline_14", "disaster_safety", "colombia", "XLSX"),
    ("es", "baseline_14", "disaster_safety", "peru", "DOCX"),
    ("es", "baseline_14", "disaster_safety", "mexico", "PPTX"),
    ("pt", "baseline_14", "disaster_safety", "mozambique", "XLSX"),
    ("pt", "baseline_14", "disaster_safety", "brazil", "DOCX"),
    ("pt", "baseline_14", "disaster_safety", "mozambique", "PPTX"),
    ("zh", "baseline_14", "public_health_stats", "china", "XLSX"),
    ("ko", "baseline_14", "public_health_stats", "korea", "XLSX"),
    ("en", "baseline_14", "disaster_safety", "global infrastructure", "PPTX"),
    ("en", "baseline_14", "disaster_safety", "global shelter", "DOCX"),
    # Peripheral / neighbor languages
    ("ar", "peripheral", "disaster_safety", "yemen", "XLSX"),
    ("ar", "peripheral", "disaster_safety", "syria", "DOCX"),
    ("ar", "peripheral", "disaster_safety", "jordan", "PPTX"),
    ("uk", "peripheral", "disaster_safety", "ukraine", "XLSX"),
    ("uk", "peripheral", "disaster_safety", "ukraine", "DOCX"),
    ("uk", "peripheral", "disaster_safety", "ukraine", "PPTX"),
    ("fr", "peripheral", "disaster_safety", "haiti", "XLSX"),
    ("fr", "peripheral", "disaster_safety", "mali", "DOCX"),
    ("fr", "peripheral", "disaster_safety", "drc", "PPTX"),
    ("lo", "peripheral", "disaster_safety", "lao", "XLSX"),
    ("lo", "peripheral", "disaster_safety", "lao", "DOCX"),
    ("sw", "peripheral", "disaster_safety", "kenya", "XLSX"),
    ("sw", "peripheral", "disaster_safety", "tanzania", "DOCX"),
    ("ru", "peripheral", "disaster_safety", "kyrgyzstan", "XLSX"),
    ("ru", "peripheral", "disaster_safety", "tajikistan", "DOCX"),
    ("bn", "peripheral", "disaster_safety", "bangladesh", "PPTX"),
    # Broad PPTX / DOCX / Arabic / Japan boost queries
    ("en", "baseline_14", "disaster_safety", "", "PPTX"),
    ("en", "baseline_14", "disaster_safety", "training", "PPTX"),
    ("en", "baseline_14", "disaster_safety", "assessment", "DOCX"),
    ("es", "baseline_14", "disaster_safety", "informe", "DOCX"),
    ("es", "baseline_14", "disaster_safety", "presentacion", "PPTX"),
    ("fr", "peripheral", "disaster_safety", "rapport", "DOCX"),
    ("fr", "peripheral", "disaster_safety", "presentation", "PPTX"),
    ("pt", "baseline_14", "disaster_safety", "relatorio", "DOCX"),
    ("ar", "peripheral", "disaster_safety", "sudan", "XLSX"),
    ("ar", "peripheral", "disaster_safety", "lebanon", "XLSX"),
    ("ar", "peripheral", "disaster_safety", "iraq", "DOCX"),
    ("ar", "peripheral", "disaster_safety", "lebanon", "PPTX"),
    ("ja", "baseline_14", "disaster_safety", "japan", "XLSX"),
    ("ja", "baseline_14", "disaster_safety", "japan", "DOCX"),
    ("uk", "peripheral", "disaster_safety", "ukraine response", "PPTX"),
    ("my", "baseline_14", "disaster_safety", "myanmar cluster", "PPTX"),
    ("ne", "baseline_14", "disaster_safety", "nepal earthquake", "PPTX"),
]

# 2) World Bank Documents API v2 queries: (lang_tag, lang_group, wb_lang_exact, domain_category)
WB_LANG_QUERIES: List[Tuple[str, str, str, str]] = [
    ("en", "baseline_14", "English", "infrastructure_admin"),
    ("es", "baseline_14", "Spanish", "infrastructure_admin"),
    ("pt", "baseline_14", "Portuguese", "infrastructure_admin"),
    ("zh", "baseline_14", "Chinese", "infrastructure_admin"),
    ("vi", "baseline_14", "Vietnamese", "infrastructure_admin"),
    ("id", "baseline_14", "Indonesian", "infrastructure_admin"),
    ("th", "baseline_14", "Thai", "infrastructure_admin"),
    ("km", "baseline_14", "Khmer", "infrastructure_admin"),
    ("my", "baseline_14", "Burmese", "infrastructure_admin"),
    ("mn", "baseline_14", "Mongolian", "infrastructure_admin"),
    ("ne", "baseline_14", "Nepali", "infrastructure_admin"),
    ("ko", "baseline_14", "Korean", "infrastructure_admin"),
    ("ja", "baseline_14", "Japanese", "infrastructure_admin"),
    ("ar", "peripheral", "Arabic", "infrastructure_admin"),
    ("ru", "peripheral", "Russian", "infrastructure_admin"),
    ("fr", "peripheral", "French", "infrastructure_admin"),
    ("uk", "peripheral", "Ukrainian", "infrastructure_admin"),
    ("lo", "peripheral", "Lao", "infrastructure_admin"),
    ("sw", "peripheral", "Swahili", "infrastructure_admin"),
]

# 3) Official HTML seed pages hosting direct .pptx / .docx / .xlsx links
HTML_SEED_PAGES: List[Tuple[str, str, str, str]] = [
    ("en", "baseline_14", "occupational_safety", "https://www.osha.gov/training/outreach/construction-materials"),
    ("en", "baseline_14", "occupational_safety", "https://www.osha.gov/training/outreach/general-industry-materials"),
    ("en", "baseline_14", "occupational_safety", "https://www.osha.gov/dte/outreach/other_presentations.html"),
    ("en", "baseline_14", "occupational_safety", "https://www.osha.gov/harwoodgrants/grantmaterials/bytopic"),
    ("es", "baseline_14", "occupational_safety", "https://www.osha.gov/harwoodgrants/grantmaterials/bylanguage"),
    ("es", "baseline_14", "occupational_safety", "https://www.osha.gov/spanish"),
    ("en", "baseline_14", "occupational_safety", "https://www.hse.gov.uk/statistics/tables/index.htm"),
    ("en", "baseline_14", "infrastructure_transport", "https://www.gov.uk/government/statistical-data-sets/road-traffic-statistics-tra"),
    ("en", "baseline_14", "occupational_safety", "https://www.cdc.gov/niosh/training/default.html"),
    ("pt", "baseline_14", "occupational_safety", "https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora"),
    ("es", "baseline_14", "occupational_safety", "https://www.insst.es/"),
    ("ko", "baseline_14", "public_admin_stats", "https://kosis.kr/"),
]

DIRECT_OFFICE_URLS: List[Tuple[str, str, str, str, str]] = [
    ("en", "baseline_14", "public_health_stats", "docx", "https://cdn.who.int/media/docs/default-source/ncds/nch/shpps/2023-g-shpps-questionnaire-en.docx"),
    ("en", "baseline_14", "public_health_stats", "docx", "https://apps.who.int/iris/bitstream/handle/10665/342118/covid-health-products-20210707-clean.docx"),
    ("en", "baseline_14", "disaster_safety", "docx", "https://www.ohchr.org/sites/default/files/Documents/Issues/Disability/HRCart11SGR.docx"),
    ("en", "baseline_14", "infrastructure_transport", "docx", "https://ggim.un.org/meetings/GGIM-committee/13th-Session/documents/Roadmap-to-modernise-a-country-GRS_EN_v0_2%20(3).docx"),
]


def fetch_raw(url: str, max_bytes: int, timeout: int = 16) -> Tuple[bytes, str, int, Dict[str, str]]:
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


def verify_ooxml_kind(data: bytes) -> Optional[str]:
    if not data.startswith(b"PK\x03\x04"):
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            names = {n.lower() for n in zf.namelist()}
            if "[content_types].xml" not in names:
                return None
            if any(n.startswith("word/") for n in names):
                return "docx"
            if any(n.startswith("xl/") for n in names):
                return "xlsx"
            if any(n.startswith("ppt/") for n in names):
                return "pptx"
    except Exception:
        return None
    return None


def _yaml_escape(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val).replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "\\n")
    return f'"{s}"'


def dump_yaml(summary: Dict[str, Any]) -> str:
    lines = [
        "# BanDog R002 International/Multilingual Office Trio (DOCX/XLSX/PPTX) Corpus Manifest Summary (YAML)",
        f"schema_id: {_yaml_escape(summary['schema_id'])}",
        f"started_at_jst: {_yaml_escape(summary['started_at_jst'])}",
        f"completed_at_jst: {_yaml_escape(summary['completed_at_jst'])}",
        f"archive_location_note: {_yaml_escape(summary['archive_location_note'])}",
        f"total_files: {summary['total_files']}",
        f"total_bytes: {summary['total_bytes']}",
        f"manifest_jsonl_sha256: {_yaml_escape(summary['manifest_jsonl_sha256'])}",
    ]
    for key in ("per_format_counts", "per_language_counts", "per_lang_group_counts", "per_domain_counts", "per_source_api_counts"):
        lines.append(f"{key}:")
        for k, v in sorted(summary[key].items()):
            lines.append(f"  {k}: {v}")
    return "\n".join(lines) + "\n"


def discover_hdx_candidates() -> List[Dict[str, str]]:
    candidates: List[Dict[str, str]] = []
    seen: Set[str] = set()

    def _query_one(item: Tuple[str, str, str, str, str]) -> List[Dict[str, str]]:
        lang, group, domain, q, fmt = item
        out: List[Dict[str, str]] = []
        params = {"fq": f"res_format:{fmt}", "rows": 20 if fmt in ("PPTX", "DOCX") else 8}
        if q:
            params["q"] = q
        url = "https://data.humdata.org/api/3/action/package_search?" + urllib.parse.urlencode(params)
        try:
            raw, _, _, _ = fetch_raw(url, max_bytes=2 * 1024 * 1024, timeout=14)
            payload = json.loads(raw.decode("utf-8", errors="replace"))
            for pkg in payload.get("result", {}).get("results", []):
                for res in pkg.get("resources", []):
                    rfmt = (res.get("format") or "").strip().lower()
                    rurl = (res.get("url") or "").strip()
                    if rfmt not in ("docx", "xlsx", "pptx"):
                        continue
                    if not rurl.startswith(("http://", "https://")):
                        continue
                    out.append({
                        "url": rurl,
                        "lang_hint": lang,
                        "lang_group": group,
                        "domain_category": domain,
                        "expected_format": rfmt,
                        "source_api": "hdx_ckan",
                    })
                    if len(out) >= (12 if fmt in ("PPTX", "DOCX") else 6):
                        break
                if len(out) >= (12 if fmt in ("PPTX", "DOCX") else 6):
                    break
        except Exception:
            pass
        return out

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for batch in ex.map(_query_one, HDX_QUERIES):
            for c in batch:
                if c["url"] not in seen:
                    seen.add(c["url"])
                    candidates.append(c)
    return candidates


def discover_wb_candidates() -> List[Dict[str, str]]:
    candidates: List[Dict[str, str]] = []
    seen: Set[str] = set()

    def _query_one(item: Tuple[str, str, str, str]) -> List[Dict[str, str]]:
        lang, group, wb_lang, domain = item
        out: List[Dict[str, str]] = []
        url = (
            "https://search.worldbank.org/api/v2/wds?"
            + urllib.parse.urlencode({
                "format": "json",
                "rows": 15,
                "lang_exact": wb_lang,
                "fl": "id,lang,docxurl,xlsurl,docty",
            })
        )
        try:
            raw, _, _, _ = fetch_raw(url, max_bytes=2 * 1024 * 1024, timeout=14)
            payload = json.loads(raw.decode("utf-8", errors="replace"))
            docs = payload.get("documents", {})
            for k, v in docs.items():
                if k == "facets" or not isinstance(v, dict):
                    continue
                for field, fmt in (("docxurl", "docx"), ("xlsurl", "xlsx")):
                    u = (v.get(field) or "").strip()
                    if u.startswith(("http://", "https://")) and u.lower().endswith(f".{fmt}"):
                        out.append({
                            "url": u,
                            "lang_hint": lang,
                            "lang_group": group,
                            "domain_category": domain,
                            "expected_format": fmt,
                            "source_api": "worldbank_wds",
                        })
        except Exception:
            pass
        return out[:8]

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for batch in ex.map(_query_one, WB_LANG_QUERIES):
            for c in batch:
                if c["url"] not in seen:
                    seen.add(c["url"])
                    candidates.append(c)
    return candidates


def discover_ckan_pptx_docx() -> List[Dict[str, str]]:
    """Query additional open-government CKAN portals for real international PPTX & DOCX."""
    endpoints = [
        ("en", "baseline_14", "infrastructure_transport", "https://catalog.data.gov/api/3/action/package_search", "PPTX", "safety OR transport OR energy"),
        ("en", "baseline_14", "infrastructure_transport", "https://catalog.data.gov/api/3/action/package_search", "DOCX", "safety OR disaster OR infrastructure"),
        ("fr", "peripheral", "public_admin_stats", "https://open.canada.ca/data/api/3/action/package_search", "PPTX", "securite OR transport"),
        ("fr", "peripheral", "public_admin_stats", "https://open.canada.ca/data/api/3/action/package_search", "DOCX", "securite OR urgence"),
    ]
    candidates: List[Dict[str, str]] = []
    seen: Set[str] = set()

    def _q(item: Tuple[str, str, str, str, str, str]) -> List[Dict[str, str]]:
        lang, grp, dom, ep, fmt, q = item
        out: List[Dict[str, str]] = []
        url = ep + "?" + urllib.parse.urlencode({"q": q, "fq": f"res_format:{fmt}", "rows": 15})
        try:
            raw, _, _, _ = fetch_raw(url, max_bytes=2 * 1024 * 1024, timeout=14)
            payload = json.loads(raw.decode("utf-8", errors="replace"))
            for pkg in payload.get("result", {}).get("results", []):
                for res in pkg.get("resources", []):
                    rfmt = (res.get("format") or "").strip().lower()
                    rurl = (res.get("url") or "").strip()
                    if rfmt not in ("pptx", "docx") and not re.search(r"\.(pptx|docx)(?:\?|$)", rurl, re.I):
                        continue
                    efmt = "pptx" if (rfmt == "pptx" or ".pptx" in rurl.lower()) else "docx"
                    if rurl.startswith(("http://", "https://")):
                        out.append({
                            "url": rurl,
                            "lang_hint": lang,
                            "lang_group": grp,
                            "domain_category": dom,
                            "expected_format": efmt,
                            "source_api": "ckan_gov_portal",
                        })
        except Exception:
            pass
        return out[:15]

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for batch in ex.map(_q, endpoints):
            for c in batch:
                if c["url"] not in seen:
                    seen.add(c["url"])
                    candidates.append(c)
    return candidates


def discover_html_candidates() -> List[Dict[str, str]]:
    candidates: List[Dict[str, str]] = []
    seen: Set[str] = set()

    def _crawl(item: Tuple[str, str, str, str]) -> List[Dict[str, str]]:
        lang, group, domain, seed_url = item
        out: List[Dict[str, str]] = []
        try:
            raw, final_url, _, _ = fetch_raw(seed_url, max_bytes=3 * 1024 * 1024, timeout=14)
            html = raw.decode("utf-8", errors="replace")
            for m in OFFICE_LINK_RE.finditer(html):
                abs_url = urllib.parse.urljoin(final_url, m.group(1))
                ext_m = re.search(r"\.(docx|xlsx|pptx)(?:\?|$)", abs_url, re.IGNORECASE)
                if not ext_m:
                    continue
                out.append({
                    "url": abs_url,
                    "lang_hint": lang,
                    "lang_group": group,
                    "domain_category": domain,
                    "expected_format": ext_m.group(1).lower(),
                    "source_api": "html_portal",
                })
        except Exception:
            pass
        return out[:36]

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for batch in ex.map(_crawl, HTML_SEED_PAGES):
            for c in batch:
                if c["url"] not in seen:
                    seen.add(c["url"])
                    candidates.append(c)
    return candidates


def main() -> int:
    ap = argparse.ArgumentParser(description="R002 International/Multilingual Office Trio Live Harvester")
    ap.add_argument(
        "--archive-root",
        default=r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio_intl",
        help="Git-external archive directory",
    )
    ap.add_argument("--per-lang-format-cap", type=int, default=3, help="Max files per (lang, format) bucket")
    ap.add_argument("--max-total", type=int, default=90, help="Overall file cap")
    args = ap.parse_args()

    archive_root = pathlib.Path(args.archive_root)
    archive_root.mkdir(parents=True, exist_ok=True)
    for fmt in ("docx", "xlsx", "pptx"):
        (archive_root / fmt).mkdir(parents=True, exist_ok=True)

    started_at = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")

    # Load existing records if resuming
    manifest_jsonl_path = archive_root / "MANIFEST.jsonl"
    existing_records: List[Dict[str, Any]] = []
    seen_sha: Set[str] = set()
    bucket_counts: Dict[Tuple[str, str], int] = collections.Counter()
    if manifest_jsonl_path.exists():
        for line in manifest_jsonl_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                existing_records.append(rec)
                seen_sha.add(rec["sha256"])
                bucket_counts[(rec["lang_hint"], rec["format"])] += 1

    print("[DISCOVER] Querying HDX CKAN, World Bank WDS, and official HTML portals...", flush=True)
    cands_direct = [
        {
            "url": u,
            "lang_hint": lang,
            "lang_group": grp,
            "domain_category": dom,
            "expected_format": fmt,
            "source_api": "direct_un_who",
        }
        for (lang, grp, dom, fmt, u) in DIRECT_OFFICE_URLS
    ]
    cands_hdx = discover_hdx_candidates()
    cands_ckan = discover_ckan_pptx_docx()
    cands_wb = discover_wb_candidates()
    cands_html = discover_html_candidates()
    all_cands = cands_direct + cands_ckan + cands_html + cands_wb + cands_hdx
    print(
        f"[DISCOVER] candidates: direct={len(cands_direct)}, ckan={len(cands_ckan)}, html={len(cands_html)}, wb={len(cands_wb)}, hdx={len(cands_hdx)}, total={len(all_cands)}",
        flush=True,
    )

    # Prioritize balanced selection across (lang_hint, expected_format)
    # Shuffle/interleave by bucket so all languages & formats get fair coverage
    buckets: Dict[Tuple[str, str], List[Dict[str, str]]] = collections.defaultdict(list)
    for c in all_cands:
        buckets[(c["lang_hint"], c["expected_format"])].append(c)

    ordered_cands: List[Dict[str, str]] = []
    max_depth = max((len(v) for v in buckets.values()), default=0)
    for depth in range(max_depth):
        for bkey in sorted(buckets.keys()):
            if depth < len(buckets[bkey]):
                ordered_cands.append(buckets[bkey][depth])

    new_records: List[Dict[str, Any]] = []

    def _download_one(c: Dict[str, str]) -> Optional[Tuple[Dict[str, str], bytes, str, int, Dict[str, str], str]]:
        try:
            data, final_url, status, hdrs = fetch_raw(c["url"], max_bytes=MAX_FILE_BYTES, timeout=18)
            kind = verify_ooxml_kind(data)
            if not kind:
                return None
            return c, data, final_url, status, hdrs, kind
        except Exception:
            return None

    # Pre-filter candidates that can still fit into buckets (over-sample slightly in parallel batches)
    pending: List[Dict[str, str]] = []
    planned_bucket: Dict[Tuple[str, str], int] = collections.Counter(bucket_counts)
    for c in ordered_cands:
        bkey = (c["lang_hint"], c["expected_format"])
        if planned_bucket[bkey] < args.per_lang_format_cap + 2:
            pending.append(c)
            planned_bucket[bkey] += 1

    print(f"[HARVEST] Downloading up to {len(pending)} prioritized candidates (cap={args.max_total})...", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for res in ex.map(_download_one, pending):
            if res is None:
                continue
            if len(existing_records) + len(new_records) >= args.max_total:
                break
            c, data, final_url, status, hdrs, kind = res
            bkey = (c["lang_hint"], kind)
            if bucket_counts[bkey] >= args.per_lang_format_cap:
                continue
            sha = hashlib.sha256(data).hexdigest()
            if sha in seen_sha:
                continue
            seen_sha.add(sha)
            bucket_counts[bkey] += 1

            rel_name = f"{kind}/{c['lang_hint']}_{sha[:16]}.{kind}"
            out_path = archive_root / rel_name
            out_path.write_bytes(data)

            rec = {
                "sha256": sha,
                "format": kind,
                "lang_hint": c["lang_hint"],
                "lang_group": c["lang_group"],
                "domain_category": c["domain_category"],
                "source_api": c["source_api"],
                "source_url": c["url"],
                "final_url": final_url,
                "http_status": status,
                "content_type": hdrs.get("content-type", ""),
                "size_bytes": len(data),
                "archive_relpath": rel_name,
                "harvested_at_jst": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
            }
            new_records.append(rec)

    all_records = existing_records + new_records
    completed_at = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")

    jsonl_text = "\n".join(json.dumps(r, ensure_ascii=False) for r in all_records) + ("\n" if all_records else "")
    manifest_jsonl_path.write_text(jsonl_text, encoding="utf-8")
    manifest_sha = hashlib.sha256(jsonl_text.encode("utf-8")).hexdigest()

    summary: Dict[str, Any] = {
        "schema_id": "yr.bandog.r002_office_trio_intl_manifest.v1",
        "started_at_jst": started_at,
        "completed_at_jst": completed_at,
        "archive_location_note": r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio_intl (Outside Git)",
        "total_files": len(all_records),
        "total_bytes": sum(r["size_bytes"] for r in all_records),
        "manifest_jsonl_sha256": manifest_sha,
        "per_format_counts": dict(collections.Counter(r["format"] for r in all_records)),
        "per_language_counts": dict(collections.Counter(r["lang_hint"] for r in all_records)),
        "per_lang_group_counts": dict(collections.Counter(r["lang_group"] for r in all_records)),
        "per_domain_counts": dict(collections.Counter(r["domain_category"] for r in all_records)),
        "per_source_api_counts": dict(collections.Counter(r["source_api"] for r in all_records)),
    }
    yaml_text = dump_yaml(summary)
    (archive_root / "MANIFEST.yaml").write_text(yaml_text, encoding="utf-8")

    # Also write blind copies into repo artifacts/
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS_DIR / "office_trio_intl_r002_manifest.jsonl").write_text(jsonl_text, encoding="utf-8")
    (ARTIFACTS_DIR / "office_trio_intl_r002_manifest.yaml").write_text(yaml_text, encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
