#!/usr/bin/env python3
r"""
YamRail Blind Quarantine — R002 Office Trio (.docx / .xlsx / .pptx) Live Harvester (v0.4)
Python 3.11+ stdlib only.

Harvests real-world public / infrastructure / safety / statistical .docx, .xlsx, and .pptx
files from official government portals (.go.jp, .gov, .gov.uk), validates OOXML ZIP magic
and internal structure ([Content_Types].xml + word/ / xl/ / ppt/), deduplicates by SHA-256,
stores raw files OUTSIDE Git at:
  G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio\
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
import os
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
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) YamRail-BanDog-R002-OfficeTrio/0.4"
OFFICE_LINK_RE = re.compile(
    r'href\s*=\s*["\']([^"\']+\.(?:docx|xlsx|pptx)(?:\?[^"\']*)?)["\']',
    re.IGNORECASE,
)

# Official public/infrastructure/safety/statistical seed pages hosting real DOCX/XLSX/PPTX files
# (lang_hint, domain_category, url)
SEED_PAGES: List[Tuple[str, str, str]] = [
    # Japan government & infrastructure (.go.jp)
    ("multi_14", "disaster_meteorology", "https://www.data.jma.go.jp/developer/multilingual.html"),
    ("ja", "public_admin_digital", "https://www.digital.go.jp/resources/standard_guidelines"),
    ("ja", "public_admin_digital", "https://www.digital.go.jp/policies/data_strategy_government_standard"),
    ("ja", "infrastructure_transport", "https://www.mlit.go.jp/tec/tec_tk_000037.html"),
    ("ja", "infrastructure_transport", "https://www.mlit.go.jp/road/ir/ir-council/"),
    ("ja", "infrastructure_transport", "https://www.mlit.go.jp/sogoseisaku/constplan/sosei_constplan_tk_000031.html"),
    ("ja", "occupational_safety", "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudoukijun/anzen/index.html"),
    ("ja", "occupational_safety", "https://www.mhlw.go.jp/stf/newpage_11114.html"),
    ("ja", "statistics_macro", "https://www.stat.go.jp/data/jinsui/2.html"),
    ("ja", "statistics_macro", "https://www.esri.cao.go.jp/jp/sna/data/data_list/sokuhou/files/2024/qe243_2/gdemenuja.html"),
    ("ja", "public_admin_law", "https://www.meti.go.jp/information/publicoffer/kobo.html"),
    ("ja", "public_admin_law", "https://www.moj.go.jp/isa/applications/procedures/16-2.html"),
    ("ja", "disaster_safety", "https://www.bousai.go.jp/taisaku/hinanjo/index.html"),
    # US / UK official safety, training & public templates (.gov / .gov.uk)
    ("en", "occupational_safety", "https://www.osha.gov/training/outreach/construction/materials"),
    ("en", "occupational_safety", "https://www.osha.gov/publications"),
    ("en", "disaster_safety", "https://www.ready.gov/publications"),
    ("en", "public_admin_standards", "https://www.nist.gov/cyberframework"),
    ("en", "public_admin_law", "https://www.gov.uk/government/publications/health-and-safety-at-work-summary-statistics-for-great-britain"),
    ("en", "infrastructure_transport", "https://www.gov.uk/government/statistical-data-sets/road-traffic-statistics-tra"),
]


def fetch_raw(url: str, max_bytes: int, timeout: int = 14) -> Tuple[bytes, str, int, Dict[str, str]]:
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
        "# BanDog R002 Office Trio (DOCX/XLSX/PPTX) Corpus Manifest Summary (YAML)",
        f"schema_id: {_yaml_escape(summary['schema_id'])}",
        f"started_at_jst: {_yaml_escape(summary['started_at_jst'])}",
        f"completed_at_jst: {_yaml_escape(summary['completed_at_jst'])}",
        f"archive_location_note: {_yaml_escape(summary['archive_location_note'])}",
        f"total_files: {summary['total_files']}",
        f"total_bytes: {summary['total_bytes']}",
        f"manifest_jsonl_sha256: {_yaml_escape(summary['manifest_jsonl_sha256'])}",
        "per_format_counts:",
    ]
    for k, v in sorted(summary["per_format_counts"].items()):
        lines.append(f"  {k}: {v}")
    lines.append("per_language_counts:")
    for k, v in sorted(summary["per_language_counts"].items()):
        lines.append(f"  {k}: {v}")
    lines.append("per_domain_counts:")
    for k, v in sorted(summary["per_domain_counts"].items()):
        lines.append(f"  {k}: {v}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Harvest real public DOCX/XLSX/PPTX files outside Git.")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--per-format", type=int, default=15)
    args = ap.parse_args()

    if args.out_dir:
        out_dir = pathlib.Path(args.out_dir)
    else:
        cr = os.environ.get("YR_CORPUS_ROOT")
        if not cr:
            print("ERROR: set --out-dir or YR_CORPUS_ROOT", file=sys.stderr)
            return 2
        out_dir = pathlib.Path(cr) / "corpus_multilingual_r002_office_trio"

    out_dir.mkdir(parents=True, exist_ok=True)
    jst = dt.timezone(dt.timedelta(hours=9))
    started_at = dt.datetime.now(jst).isoformat(timespec="seconds")

    candidates: Dict[str, List[Tuple[str, str, str]]] = {"docx": [], "xlsx": [], "pptx": []}
    seen_urls: Set[str] = set()

    for lang_hint, dom, seed_url in SEED_PAGES:
        try:
            raw_html, final_url, _, _ = fetch_raw(seed_url, max_bytes=3 * 1024 * 1024, timeout=12)
            html_txt = raw_html.decode("utf-8", errors="replace")
            for m in OFFICE_LINK_RE.finditer(html_txt):
                abs_u = urllib.parse.urljoin(final_url, m.group(1).strip())
                if abs_u in seen_urls or not abs_u.startswith(("http://", "https://")):
                    continue
                seen_urls.add(abs_u)
                ext = pathlib.Path(urllib.parse.urlparse(abs_u).path).suffix.lower().lstrip(".")
                if ext in candidates:
                    candidates[ext].append((lang_hint, dom, abs_u))
        except Exception:
            continue

    print("DISCOVERED_LINKS:", {k: len(v) for k, v in candidates.items()})

    records: List[Dict[str, Any]] = []
    seen_hashes: Set[str] = set()
    per_fmt: Dict[str, int] = {"docx": 0, "xlsx": 0, "pptx": 0}
    per_lang: collections.Counter[str] = collections.Counter()
    per_dom: collections.Counter[str] = collections.Counter()

    # Round-robin download across docx / xlsx / pptx
    for fmt in ("docx", "xlsx", "pptx"):
        for lang_hint, dom, url in candidates[fmt]:
            if per_fmt[fmt] >= args.per_format:
                break
            try:
                data, final_url, status, hdrs = fetch_raw(url, max_bytes=MAX_FILE_BYTES, timeout=14)
                kind = verify_ooxml_kind(data)
                if kind != fmt:
                    continue
                sha = hashlib.sha256(data).hexdigest()
                if sha in seen_hashes:
                    continue
                seen_hashes.add(sha)
                per_fmt[fmt] += 1
                per_lang[lang_hint] += 1
                per_dom[dom] += 1
                idx = per_fmt[fmt]
                stored_name = f"office_{fmt}_{lang_hint}_{idx:02d}_{sha[:12]}.{fmt}"
                (out_dir / stored_name).write_bytes(data)
                records.append(
                    {
                        "stored_filename": stored_name,
                        "format": fmt,
                        "lang_hint": lang_hint,
                        "domain_category": dom,
                        "source_domain": (urllib.parse.urlparse(final_url).hostname or "").lower(),
                        "source_url": final_url,
                        "fetched_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
                        "http_status": status,
                        "content_type": hdrs.get("content-type", ""),
                        "size_bytes": len(data),
                        "sha256": sha,
                    }
                )
            except Exception:
                continue

    # Also check if any existing verified .pptx / .docx / .xlsx in $YR_CORPUS_ROOT/corpus_gov_independent
    # can supplement any sparse format (e.g., pptx) with zero duplication
    gov_dir = out_dir.parent / "corpus_gov_independent"
    if gov_dir.is_dir():
        for fmt in ("pptx", "docx", "xlsx"):
            if per_fmt[fmt] >= args.per_format:
                continue
            for p in sorted(gov_dir.glob(f"*.{fmt}")):
                if per_fmt[fmt] >= args.per_format:
                    break
                data = p.read_bytes()
                if verify_ooxml_kind(data) != fmt:
                    continue
                sha = hashlib.sha256(data).hexdigest()
                if sha in seen_hashes:
                    continue
                seen_hashes.add(sha)
                per_fmt[fmt] += 1
                per_lang["ja"] += 1
                per_dom["public_admin_gov_archive"] += 1
                idx = per_fmt[fmt]
                stored_name = f"office_{fmt}_ja_arch_{idx:02d}_{sha[:12]}.{fmt}"
                (out_dir / stored_name).write_bytes(data)
                records.append(
                    {
                        "stored_filename": stored_name,
                        "format": fmt,
                        "lang_hint": "ja",
                        "domain_category": "public_admin_gov_archive",
                        "source_domain": "gov.jp_archived",
                        "source_url": f"archive://corpus_gov_independent/{sha[:12]}.{fmt}",
                        "fetched_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
                        "http_status": 200,
                        "content_type": f"application/vnd.openxmlformats.{fmt}",
                        "size_bytes": len(data),
                        "sha256": sha,
                    }
                )

    jsonl_txt = "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + ("\n" if records else "")
    jsonl_sha = hashlib.sha256(jsonl_txt.encode("utf-8")).hexdigest()

    summary = {
        "schema_id": "yr.bandog.r002_office_trio_manifest.v1",
        "started_at_jst": started_at,
        "completed_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
        "archive_location_note": r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio (Outside Git)",
        "total_files": len(records),
        "total_bytes": sum(r["size_bytes"] for r in records),
        "manifest_jsonl_sha256": jsonl_sha,
        "per_format_counts": per_fmt,
        "per_language_counts": dict(per_lang),
        "per_domain_counts": dict(per_dom),
    }
    yaml_txt = dump_yaml(summary)

    (out_dir / "MANIFEST.jsonl").write_text(jsonl_txt, encoding="utf-8")
    (out_dir / "MANIFEST.yaml").write_text(yaml_txt, encoding="utf-8")
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS_DIR / "office_trio_r002_manifest.jsonl").write_text(jsonl_txt, encoding="utf-8")
    (ARTIFACTS_DIR / "office_trio_r002_manifest.yaml").write_text(yaml_txt, encoding="utf-8")

    print(f"OFFICE_HARVEST_DONE: total={len(records)} bytes={summary['total_bytes']} sha={jsonl_sha}")
    print("PER_FORMAT:", per_fmt)
    print("PER_LANG:", dict(per_lang))
    print("PER_DOMAIN:", dict(per_dom))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
