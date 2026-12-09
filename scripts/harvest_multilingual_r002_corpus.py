#!/usr/bin/env python3
"""
YamRail Blind Quarantine — R002 Multilingual Public & Infrastructure Live Corpus Harvester (v0.4)
Python 3.11+ stdlib only.

Harvests real-world multilingual public & infrastructure documents across the 14 MHLW
Anzeninfo baseline languages (ja, en, zh, vi, tl, ne, id, th, km, my, mn, es, pt, ko)
from allowlisted official Japanese government / safety / disaster portals (.go.jp),
archives raw binaries OUTSIDE Git (default: $YR_CORPUS_ROOT/corpus_multilingual_r002),
and generates a SHA-256 verified manifest.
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

ALLOWED_SUFFIXES = (".go.jp",)
MAX_FILE_BYTES = 14 * 1024 * 1024  # 14 MiB cap
PER_LANG_LIMIT = 3
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) YamRail-BlindQuarantine-R002-Research/0.4"

TARGET_LANGUAGES = (
    "ja", "en", "zh", "vi", "tl", "ne", "id",
    "th", "km", "my", "mn", "es", "pt", "ko",
)

# Official allowlisted .go.jp multilingual safety, labor, living & disaster-prevention index pages
SEED_PAGES: List[Tuple[str, str]] = [
    ("mhlw_foreign_safety", "https://www.mhlw.go.jp/stf/newpage_11114.html"),
    ("mhlw_industry_safety", "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/0000118557.html"),
    ("moj_isa_guidebook", "https://www.moj.go.jp/isa/guidebook_all.html"),
    ("jma_multilingual_dict", "https://www.data.jma.go.jp/developer/multilingual.html"),
]

# Language cue patterns matched against URL path + anchor text (reference metadata only; never speaker identity!)
LANG_CUES: List[Tuple[str, re.Pattern[str]]] = [
    ("vi", re.compile(r"(?:ベトナム|viet|tieng|[\W_]vi[\W_.]|/vi/)", re.I)),
    ("my", re.compile(r"(?:ミャンマー|ビルマ|myanmar|burm|[\W_]my[\W_.]|/my/)", re.I)),
    ("ne", re.compile(r"(?:ネパール|nepal|[\W_]ne[\W_.]|/ne/)", re.I)),
    ("id", re.compile(r"(?:インドネシア|indones|[\W_]id[\W_.]|/id/)", re.I)),
    ("tl", re.compile(r"(?:フィリピ|タガログ|filipin|tagalog|[\W_]tl[\W_.]|[\W_]fil[\W_.])", re.I)),
    ("th", re.compile(r"(?:タイ語|thai|[\W_]th[\W_.]|/th/)", re.I)),
    ("km", re.compile(r"(?:カンボジア|クメール|khmer|cambod|[\W_]km[\W_.]|/km/)", re.I)),
    ("mn", re.compile(r"(?:モンゴル|mongol|[\W_]mn[\W_.]|/mn/)", re.I)),
    ("pt", re.compile(r"(?:ポルトガル|portug|[\W_]pt[\W_.]|/pt/)", re.I)),
    ("es", re.compile(r"(?:スペイン|spanis|espanol|[\W_]es[\W_.]|/es/)", re.I)),
    ("ko", re.compile(r"(?:韓国|朝鮮|korean|hangul|[\W_]ko[\W_.]|[\W_]kr[\W_.])", re.I)),
    ("zh", re.compile(r"(?:中国語|簡体|繁体|chines|[\W_]zh[\W_.]|[\W_]cn[\W_.])", re.I)),
    ("en", re.compile(r"(?:英語|english|[\W_]en[\W_.]|/en/)", re.I)),
    ("ja", re.compile(r"(?:日本語|やさしい日本語|japanese|[\W_]ja[\W_.]|[\W_]jp[\W_.])", re.I)),
]

LINK_RE = re.compile(
    r'<a\s+[^>]*href\s*=\s*["\']([^"\']+\.(?:pdf|xlsx|xls|zip|csv|json)(?:\?[^"\']*)?)["\'][^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
TAG_STRIP_RE = re.compile(r"<[^>]+>")


def is_allowed_host(url: str) -> bool:
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
    except Exception:
        return False
    return any(host.endswith(suf) for suf in ALLOWED_SUFFIXES)


def fetch_url(url: str, max_bytes: int, timeout: int = 20) -> Tuple[bytes, str, int]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        status = getattr(resp, "status", 200)
        final_url = resp.geturl()
        if not is_allowed_host(final_url):
            raise ValueError(f"REDIRECT_OUTSIDE_ALLOWLIST:{urllib.parse.urlparse(final_url).hostname}")
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("SIZE_LIMIT_EXCEEDED")
        return data, final_url, int(status)


def classify_magic(data: bytes, ext: str) -> Optional[str]:
    if data.startswith(b"%PDF-"):
        return "PDF"
    if data.startswith(b"PK\x03\x04"):
        return "XLSX" if ext == ".xlsx" else "ZIP"
    if data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "OLE2_XLS"
    if ext in (".csv", ".json") and not data.lstrip()[:20].lower().startswith((b"<!doctype html", b"<html")):
        return ext.lstrip(".").upper()
    return None


def infer_lang_tag(url: str, anchor_text: str) -> str:
    combo = f"{urllib.parse.unquote(url)} {anchor_text}"
    for code, pat in LANG_CUES:
        if pat.search(combo):
            return code
    return "multi_or_unknown"


def main() -> int:
    ap = argparse.ArgumentParser(description="Harvest R002 14-language public/infra corpus outside Git.")
    ap.add_argument(
        "--out-dir",
        default=None,
        help="External archive directory (defaults to $YR_CORPUS_ROOT/corpus_multilingual_r002).",
    )
    ap.add_argument("--per-lang", type=int, default=PER_LANG_LIMIT)
    args = ap.parse_args()

    if args.out_dir:
        out_dir = pathlib.Path(args.out_dir)
    else:
        cr = os.environ.get("YR_CORPUS_ROOT")
        if not cr:
            print("ERROR: set --out-dir or YR_CORPUS_ROOT (raw corpus must stay outside Git)", file=sys.stderr)
            return 2
        out_dir = pathlib.Path(cr) / "corpus_multilingual_r002"

    out_dir.mkdir(parents=True, exist_ok=True)
    jst = dt.timezone(dt.timedelta(hours=9))
    started_at = dt.datetime.now(jst).isoformat(timespec="seconds")

    candidates_by_lang: Dict[str, List[Tuple[str, str]]] = {k: [] for k in TARGET_LANGUAGES}
    candidates_by_lang["multi_or_unknown"] = []
    seen_urls: Set[str] = set()
    seed_logs: List[Dict[str, Any]] = []

    for seed_id, seed_url in SEED_PAGES:
        try:
            raw_html, final_url, status = fetch_url(seed_url, max_bytes=4 * 1024 * 1024)
            html_txt = raw_html.decode("utf-8", errors="replace")
            found = 0
            for m in LINK_RE.finditer(html_txt):
                href = m.group(1).strip()
                anchor = TAG_STRIP_RE.sub(" ", m.group(2)).strip()
                abs_url = urllib.parse.urljoin(final_url, href)
                if not is_allowed_host(abs_url) or abs_url in seen_urls:
                    continue
                seen_urls.add(abs_url)
                lang = infer_lang_tag(abs_url, anchor)
                candidates_by_lang.setdefault(lang, []).append((seed_id, abs_url))
                found += 1
            seed_logs.append({"seed_id": seed_id, "url": final_url, "http_status": status, "links_discovered": found})
        except Exception as exc:
            seed_logs.append({"seed_id": seed_id, "url": seed_url, "error": type(exc).__name__})

    records: List[Dict[str, Any]] = []
    seen_hashes: Set[str] = set()
    per_lang_counts: Dict[str, int] = {k: 0 for k in TARGET_LANGUAGES}
    per_lang_counts["multi_or_unknown"] = 0

    for lang in list(TARGET_LANGUAGES) + ["multi_or_unknown"]:
        limit = args.per_lang if lang != "multi_or_unknown" else 4
        for seed_id, url in candidates_by_lang.get(lang, []):
            if per_lang_counts[lang] >= limit:
                break
            ext = pathlib.Path(urllib.parse.urlparse(url).path).suffix.lower() or ".bin"
            try:
                data, final_url, status = fetch_url(url, max_bytes=MAX_FILE_BYTES)
                magic = classify_magic(data, ext)
                if not magic:
                    continue
                sha = hashlib.sha256(data).hexdigest()
                if sha in seen_hashes:
                    continue
                seen_hashes.add(sha)
                per_lang_counts[lang] += 1
                idx = per_lang_counts[lang]
                stored_name = f"r002_{lang}_{seed_id}_{idx:02d}_{sha[:12]}{ext}"
                (out_dir / stored_name).write_bytes(data)
                records.append(
                    {
                        "stored_filename": stored_name,
                        "reference_lang_tag": lang,
                        "seed_id": seed_id,
                        "source_domain": (urllib.parse.urlparse(final_url).hostname or "").lower(),
                        "source_url": final_url,
                        "http_status": status,
                        "fetched_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
                        "magic_type": magic,
                        "size_bytes": len(data),
                        "sha256": sha,
                    }
                )
            except Exception:
                continue

    missing_langs = [k for k in TARGET_LANGUAGES if per_lang_counts[k] == 0]
    manifest: Dict[str, Any] = {
        "schema_id": "yr.bandog.r002_multilingual_corpus_manifest.v1",
        "started_at_jst": started_at,
        "completed_at_jst": dt.datetime.now(jst).isoformat(timespec="seconds"),
        "archive_location_note": r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002 (Outside Git)",
        "total_files": len(records),
        "total_bytes": sum(r["size_bytes"] for r in records),
        "per_language_counts": per_lang_counts,
        "missing_target_languages": missing_langs,
        "seed_crawl_summary": seed_logs,
        "records": records,
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    manifest["manifest_sha256_of_records_payload"] = manifest_sha
    final_json = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"

    (out_dir / "MULTILINGUAL_R002_MANIFEST.json").write_text(final_json, encoding="utf-8")
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS_DIR / "multilingual_r002_corpus_manifest.json").write_text(final_json, encoding="utf-8")

    print(f"HARVEST_COMPLETE: total_files={len(records)} total_bytes={manifest['total_bytes']} manifest_sha={manifest_sha}")
    print(f"PER_LANG: {per_lang_counts}")
    print(f"MISSING_LANGS: {missing_langs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
