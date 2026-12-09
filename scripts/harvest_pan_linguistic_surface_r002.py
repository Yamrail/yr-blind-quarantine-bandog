#!/usr/bin/env python3
r"""
YamRail Blind Quarantine — R002 Pan-Linguistic Native-Origin Surface Harvester (v0.4)
Python 3.11+ stdlib only.

Harvests native-origin and international public-agency official PDFs across the 14 R002
primary languages PLUS adjacent & peripheral languages (Malay, Lao, Arabic/RTL, Hindi,
Bengali, Sinhala, French, Ukrainian/Russian Cyrillic, Swahili, Polish), archives raw PDFs
OUTSIDE Git (G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_pan_surface),
and writes both SHA-256 JSONL and YAML manifests preserving raw HTTP headers & source URLs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import ssl
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Set, Tuple

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = WORKSPACE / "artifacts"

MAX_PDF_BYTES = 15 * 1024 * 1024  # 15 MiB cap
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
LINK_RE = re.compile(
    r'<a\s+[^>]*href\s*=\s*["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\'][^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
TAG_STRIP_RE = re.compile(r"<[^>]+>")

PRIMARY_14 = ("ja", "en", "zh", "vi", "tl", "ne", "id", "th", "km", "my", "mn", "es", "pt", "ko")
ADJACENT_TRACKS = ("ms", "lo", "ar", "hi", "bn", "si", "fr", "uk", "ru", "sw", "pl")

LANG_CUES: List[Tuple[str, re.Pattern[str]]] = [
    ("vi", re.compile(r"(?:vietnam|tieng|[\W_]vi[\W_.]|/vi/|viet)", re.I)),
    ("my", re.compile(r"(?:myanmar|burm|[\W_]my[\W_.]|/my/)", re.I)),
    ("ne", re.compile(r"(?:nepal|[\W_]ne[\W_.]|/ne/)", re.I)),
    ("id", re.compile(r"(?:indones|bahasa[\W_]+indones|[\W_]id[\W_.]|/id/)", re.I)),
    ("tl", re.compile(r"(?:filipin|tagalog|[\W_]tl[\W_.]|[\W_]fil[\W_.])", re.I)),
    ("th", re.compile(r"(?:thai|[\W_]th[\W_.]|/th/)", re.I)),
    ("km", re.compile(r"(?:khmer|cambod|[\W_]km[\W_.]|/km/)", re.I)),
    ("mn", re.compile(r"(?:mongol|[\W_]mn[\W_.]|/mn/)", re.I)),
    ("pt", re.compile(r"(?:portug|brasil|brazil|[\W_]pt[\W_.]|/pt/)", re.I)),
    ("es", re.compile(r"(?:spanis|espanol|español|[\W_]es[\W_.]|/es/|3167)", re.I)),
    ("ko", re.compile(r"(?:korean|hangul|[\W_]ko[\W_.]|[\W_]kr[\W_.])", re.I)),
    ("zh", re.compile(r"(?:chines|mandarin|canton|[\W_]zh[\W_.]|[\W_]tc[\W_.]|[\W_]sc[\W_.])", re.I)),
    ("ms", re.compile(r"(?:malay|bahasa[\W_]+melayu|[\W_]ms[\W_.])", re.I)),
    ("lo", re.compile(r"(?:lao(?:tian)?|[\W_]lo[\W_.])", re.I)),
    ("ar", re.compile(r"(?:arab|[\W_]ar[\W_.]|/ar/)", re.I)),
    ("hi", re.compile(r"(?:hindi|[\W_]hi[\W_.]|/hi/)", re.I)),
    ("bn", re.compile(r"(?:bengal|bangla|[\W_]bn[\W_.])", re.I)),
    ("si", re.compile(r"(?:sinhal|[\W_]si[\W_.])", re.I)),
    ("fr", re.compile(r"(?:french|francais|français|[\W_]fr[\W_.]|/fr/)", re.I)),
    ("uk", re.compile(r"(?:ukrain|[\W_]uk[\W_.]|/uk/)", re.I)),
    ("ru", re.compile(r"(?:russian|русск|[\W_]ru[\W_.]|/ru/)", re.I)),
    ("sw", re.compile(r"(?:swahili|kiswahili|[\W_]sw[\W_.])", re.I)),
    ("pl", re.compile(r"(?:polish|polski|[\W_]pl[\W_.])", re.I)),
]

# Fixed native home-country official sources: (track_group, lang, origin_type, cat, mode, url)
FIXED_SOURCES: List[Tuple[str, str, str, str, str, str]] = [
    ("primary_14", "ja", "native_home_gov", "disaster_safety_gov_jp", "direct", "https://www.bousai.go.jp/jishin/nankai/pdf/leaflet.pdf"),
    ("primary_14", "en", "native_home_gov", "occupational_safety_gov_us", "direct", "https://www.osha.gov/sites/default/files/publications/osha3151.pdf"),
    ("primary_14", "en", "native_home_gov", "occupational_safety_gov_us", "direct", "https://www.osha.gov/sites/default/files/publications/OSHA3885.pdf"),
    ("primary_14", "es", "international_public_gov", "occupational_safety_gov_us_es", "direct", "https://www.osha.gov/sites/default/files/publications/osha3167.pdf"),
    ("primary_14", "es", "native_home_gov", "occupational_safety_gov_es", "index", "https://www.insst.es/documentacion/catalogo-de-publicaciones"),
    ("primary_14", "zh", "native_home_gov", "meteorology_gov_hk", "index", "https://www.hko.gov.hk/tc/publica/pubgen.htm"),
    ("primary_14", "zh", "native_home_gov", "labor_safety_gov_hk", "index", "https://www.labour.gov.hk/tc/public/content2_8.htm"),
    ("primary_14", "pt", "native_home_gov", "occupational_safety_gov_br", "index", "https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/nr-1"),
    ("primary_14", "pt", "native_home_gov", "occupational_safety_gov_pt", "index", "https://portal.act.gov.pt/Pages/Home.aspx"),
    ("primary_14", "ko", "native_home_gov", "meteorology_gov_kr", "index", "https://www.kma.go.kr/kma/"),
    ("primary_14", "id", "native_home_gov", "disaster_safety_gov_id", "direct", "https://repositori.kemdikbud.go.id/13210/1/MODUL%202%20MANAJEMEN%20BENCANA%20SEKOLAH.pdf"),
    ("primary_14", "tl", "native_home_gov", "disaster_safety_gov_ph", "direct", "https://climate.gov.ph/files/Disaster-Preparedness-and-First-Aid-Handbook.pdf"),
    ("primary_14", "th", "native_home_gov", "disaster_safety_gov_th", "direct", "https://www.disaster.go.th/upload/download/file_6161a0b38779b.pdf"),
    ("adjacent_peripheral", "ms", "native_home_gov", "occupational_safety_gov_my", "index", "https://www.dosh.gov.my/index.php/legislation/guidelines"),
    ("adjacent_peripheral", "hi", "native_home_gov", "disaster_safety_gov_in", "index", "https://ndma.gov.in/Resources/publications"),
    ("adjacent_peripheral", "fr", "native_home_gov", "occupational_safety_inrs_fr", "index", "https://www.inrs.fr/publications/essentiels.html"),
]

# Multi-language official government safety/emergency hubs (auto-classified by language cue)
MULTI_HUBS: List[Tuple[str, str, str]] = [
    ("international_public_gov", "occupational_safety_osha_multi", "https://www.osha.gov/publications"),
    ("international_public_gov", "occupational_safety_osha_langs", "https://www.osha.gov/languages"),
    ("international_public_gov", "disaster_safety_fema_ready", "https://www.ready.gov/be-informed/ready-your-language"),
    ("international_public_gov", "disaster_safety_fema_pubs", "https://www.ready.gov/publications"),
    ("international_public_gov", "emergency_safety_nsw_ses", "https://www.ses.nsw.gov.au/resources-folder/translated-resources"),
    ("international_public_gov", "health_safety_mhcs_nsw", "https://www.mhcs.health.nsw.gov.au/publications"),
]


def fetch_raw(url: str, max_bytes: int, timeout: int = 12) -> Tuple[bytes, str, int, Dict[str, str]]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        status = int(getattr(resp, "status", 200))
        final_url = resp.geturl()
        headers = {k.lower(): v for k, v in resp.headers.items()}
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("SIZE_LIMIT_EXCEEDED")
        return data, final_url, status, headers


def infer_lang(url: str, anchor: str) -> Optional[str]:
    combo = f"{urllib.parse.unquote(url)} {anchor}"
    for code, pat in LANG_CUES:
        if pat.search(combo):
            return code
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


def dump_simple_yaml(manifest: Dict[str, Any]) -> str:
    lines = [
        "# BanDog R002 Pan-Linguistic Surface Corpus Manifest (YAML)",
        f"schema_id: {_yaml_escape(manifest['schema_id'])}",
        f"started_at_jst: {_yaml_escape(manifest['started_at_jst'])}",
        f"completed_at_jst: {_yaml_escape(manifest['completed_at_jst'])}",
        f"archive_location_note: {_yaml_escape(manifest['archive_location_note'])}",
        f"total_files: {manifest['total_files']}",
        f"total_bytes: {manifest['total_bytes']}",
        f"manifest_jsonl_sha256: {_yaml_escape(manifest['manifest_jsonl_sha256'])}",
        "per_language_counts:",
    ]
    for k, v in sorted(manifest["per_language_counts"].items()):
        lines.append(f"  {k}: {v}")
    lines.append("missing_primary_14:")
    for m in manifest["missing_primary_14"]:
        lines.append(f"  - {_yaml_escape(m)}")
    lines.append("records:")
    for r in manifest["records"]:
        lines.append(f"  - stored_filename: {_yaml_escape(r['stored_filename'])}")
        for fld in (
            "track_group", "lang_code", "origin_type", "institution_category", "source_domain",
            "source_url", "fetched_at_jst", "http_status", "content_type",
            "size_bytes", "sha256",
        ):
            lines.append(f"    {fld}: {_yaml_escape(r[fld])}")
        lines.append("    raw_response_headers:")
        for hk, hv in sorted(r["raw_response_headers"].items()):
            lines.append(f"      {hk}: {_yaml_escape(hv)}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Harvest R002 pan-linguistic PDFs outside Git.")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--per-lang", type=int, default=2)
    args = ap.parse_args()

    if args.out_dir:
        out_dir = pathlib.Path(args.out_dir)
    else:
        cr = os.environ.get("YR_CORPUS_ROOT")
        if not cr:
            print("ERROR: set --out-dir or YR_CORPUS_ROOT", file=sys.stderr)
            return 2
        out_dir = pathlib.Path(cr) / "corpus_multilingual_r002_pan_surface"

    out_dir.mkdir(parents=True, exist_ok=True)
    jst = dt.timezone(dt.timedelta(hours=9))
    started_at = dt.datetime.now(jst).isoformat(timespec="seconds")

    records: List[Dict[str, Any]] = []
    seen_hashes: Set[str] = set()
    seen_urls: Set[str] = set()
    per_lang_counts: Dict[str, int] = {k: 0 for k in PRIMARY_14 + ADJACENT_TRACKS}

    def try_save_pdf(group: str, lang: str, origin_type: str, cat: str, purl: str) -> bool:
        if per_lang_counts.get(lang, 0) >= args.per_lang or purl in seen_urls:
            return False
        seen_urls.add(purl)
        try:
            data, final_url, status, headers = fetch_raw(purl, max_bytes=MAX_PDF_BYTES, timeout=14)
            if not data.startswith(b"%PDF-"):
                return False
            sha = hashlib.sha256(data).hexdigest()
            if sha in seen_hashes:
                return False
            seen_hashes.add(sha)
            per_lang_counts[lang] = per_lang_counts.get(lang, 0) + 1
            idx = per_lang_counts[lang]
            stored_name = f"pan_{group[:3]}_{lang}_{idx:02d}_{sha[:12]}.pdf"
            (out_dir / stored_name).write_bytes(data)
            clean_hdrs = {k: v for k, v in headers.items() if k != "set-cookie"}
            records.append(
                {
                    "stored_filename": stored_name,
                    "track_group": group,
                    "lang_code": lang,
                    "origin_type": origin_type,
                    "institution_category": cat,
                    "source_domain": (urllib.parse.urlparse(final_url).hostname or "").lower(),
                    "source_url": final_url,
                    "fetched_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
                    "http_status": status,
                    "content_type": headers.get("content-type", "application/pdf"),
                    "raw_response_headers": clean_hdrs,
                    "size_bytes": len(data),
                    "sha256": sha,
                }
            )
            print(f"OK [{group}:{lang}:{origin_type}] {stored_name} ({len(data)} B) <- {urllib.parse.urlparse(final_url).hostname}")
            return True
        except Exception:
            return False

    # 1. Fixed native-origin & verified official sources
    for group, lang, origin_type, cat, mode, url in FIXED_SOURCES:
        if per_lang_counts.get(lang, 0) >= args.per_lang:
            continue
        if mode == "direct":
            try_save_pdf(group, lang, origin_type, cat, url)
        else:
            try:
                raw_html, final_url, _, _ = fetch_raw(url, max_bytes=2 * 1024 * 1024, timeout=10)
                html_txt = raw_html.decode("utf-8", errors="replace")
                for m in LINK_RE.finditer(html_txt):
                    if per_lang_counts.get(lang, 0) >= args.per_lang:
                        break
                    abs_u = urllib.parse.urljoin(final_url, m.group(1).strip())
                    if abs_u.startswith(("http://", "https://")):
                        try_save_pdf(group, lang, origin_type, cat, abs_u)
            except Exception:
                continue

    # 2. Multi-language official government safety/emergency hubs
    for origin_type, cat, hub_url in MULTI_HUBS:
        try:
            raw_html, final_url, _, _ = fetch_raw(hub_url, max_bytes=3 * 1024 * 1024, timeout=12)
            html_txt = raw_html.decode("utf-8", errors="replace")
            for m in LINK_RE.finditer(html_txt):
                abs_u = urllib.parse.urljoin(final_url, m.group(1).strip())
                anchor = TAG_STRIP_RE.sub(" ", m.group(2)).strip()
                lang = infer_lang(abs_u, anchor)
                if not lang or per_lang_counts.get(lang, 0) >= args.per_lang:
                    continue
                grp = "primary_14" if lang in PRIMARY_14 else "adjacent_peripheral"
                try_save_pdf(grp, lang, origin_type, cat, abs_u)
        except Exception:
            continue

    missing_p14 = sorted(k for k in PRIMARY_14 if per_lang_counts.get(k, 0) == 0)
    jsonl_txt = "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + ("\n" if records else "")
    jsonl_sha = hashlib.sha256(jsonl_txt.encode("utf-8")).hexdigest()

    manifest = {
        "schema_id": "yr.bandog.r002_pan_linguistic_surface_manifest.v1",
        "started_at_jst": started_at,
        "completed_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
        "archive_location_note": r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_pan_surface (Outside Git)",
        "total_files": len(records),
        "total_bytes": sum(r["size_bytes"] for r in records),
        "manifest_jsonl_sha256": jsonl_sha,
        "per_language_counts": per_lang_counts,
        "missing_primary_14": missing_p14,
        "records": records,
    }
    yaml_txt = dump_simple_yaml(manifest)

    (out_dir / "MANIFEST.jsonl").write_text(jsonl_txt, encoding="utf-8")
    (out_dir / "MANIFEST.yaml").write_text(yaml_txt, encoding="utf-8")
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS_DIR / "pan_linguistic_r002_manifest.jsonl").write_text(jsonl_txt, encoding="utf-8")
    (ARTIFACTS_DIR / "pan_linguistic_r002_manifest.yaml").write_text(yaml_txt, encoding="utf-8")

    print(f"PAN_HARVEST_DONE: total_files={len(records)} total_bytes={manifest['total_bytes']} jsonl_sha={jsonl_sha}")
    print(f"PER_LANG: { {k: v for k, v in per_lang_counts.items() if v > 0} }")
    print(f"MISSING_PRIMARY_14: {missing_p14}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
