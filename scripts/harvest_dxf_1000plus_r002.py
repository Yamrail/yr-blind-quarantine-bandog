#!/usr/bin/env python3
r"""
YamRail Blind Quarantine — R002 1,000+ Real DXF 4-Track Resumable Harvester (v0.4 Finale)
Python 3.11+ stdlib only.

Harvests >= 1,000 unique real ASCII/Binary DXF drawings across 4 source tracks:
  - track_1_jp_public_civil_and_standards
  - track_2_global_and_jp_manufacturer_cad_parts
  - track_3_gis_survey_and_open_data_portals
  - track_4_bim_3d_and_multilingual_oss_cad

Supports:
  - Direct .dxf download + .zip archive extraction (recording parent_zip_url + inner_relpath + dxf_sha256)
  - Per-host rate limiting, 6-worker concurrency, connect/read timeouts, 120 MiB single archive cap
  - SHA-256 deduplication and resumable checkpointing every 50 files
  - Stores raw files OUTSIDE Git at:
      G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf_1000plus\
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
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from typing import Any, Dict, List, Optional, Set, Tuple

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = WORKSPACE / "artifacts"

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) YamRail-BanDog-R002-DXF1000/0.4"
MAX_SINGLE_ARCHIVE_BYTES = 120 * 1024 * 1024  # 120 MiB
MAX_SINGLE_DXF_BYTES = 24 * 1024 * 1024       # 24 MiB

ACADVER_RE = re.compile(rb"\$ACADVER\r?\n\s*1\r?\n\s*(AC\d{4})")
EOF_RE = re.compile(rb"(?:^|\r?\n)\s*0\r?\n\s*EOF\b")
LINK_DXF_OR_ZIP_RE = re.compile(
    r'href\s*=\s*["\']([^"\']+\.(?:dxf|zip)(?:\?[^"\']*)?)["\']',
    re.IGNORECASE,
)

# Per-host rate limiter
_HOST_LOCKS: Dict[str, threading.Lock] = {}
_HOST_LAST_TS: Dict[str, float] = {}
_HOST_MAP_LOCK = threading.Lock()
RATE_LIMIT_SEC = 0.8


def _rate_limit(url: str) -> None:
    host = urllib.parse.urlparse(url).netloc.lower()
    # raw.githubusercontent.com / api.github.com use lighter spacing if needed, but respect 0.8s default for external hosts
    delay = 0.15 if host == "raw.githubusercontent.com" else RATE_LIMIT_SEC
    with _HOST_MAP_LOCK:
        lk = _HOST_LOCKS.setdefault(host, threading.Lock())
    with lk:
        now = time.monotonic()
        last = _HOST_LAST_TS.get(host, 0.0)
        wait = delay - (now - last)
        if wait > 0:
            time.sleep(wait)
        _HOST_LAST_TS[host] = time.monotonic()


def fetch_raw(url: str, max_bytes: int, timeout: int = 35) -> Tuple[bytes, str, int]:
    _rate_limit(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        status = int(getattr(resp, "status", 200))
        final_url = resp.geturl()
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("SIZE_LIMIT_EXCEEDED")
        return data, final_url, status


def detect_dxf_meta(data: bytes) -> Optional[Tuple[str, str, str]]:
    """Validate ASCII or Binary DXF and return (kind, acadver, encoding)."""
    if data.startswith(b"AutoCAD Binary DXF"):
        return ("BINARY_DXF", "BINARY", "BINARY")
    if b"SECTION" not in data[:4096] or not EOF_RE.search(data[-4096:]):
        return None
    m = ACADVER_RE.search(data[:32768])
    acadver = m.group(1).decode("ascii") if m else "UNKNOWN"
    enc = "ASCII"
    if any(b >= 0x80 for b in data[:65536]):
        try:
            data[:65536].decode("utf-8", errors="strict")
            enc = "UTF-8"
        except UnicodeDecodeError:
            enc = "CP932_OR_LEGACY"
    return ("ASCII_DXF", acadver, enc)


# Curated high-yield GitHub repo trees mapped to the 4 tracks
# (track, repo, branch, path_prefix, max_files)
GITHUB_TRACK_SOURCES: List[Tuple[str, str, str, str, int]] = [
    # Track 2: Global & JP CAD Parts / Blocks / Symbols (massive libraries!)
    ("track_2_global_and_jp_manufacturer_cad_parts", "qcad/qcad", "master", "libraries", 450),
    ("track_2_global_and_jp_manufacturer_cad_parts", "LibreCAD/LibreCAD", "master", "librecad/support/library", 250),
    # Track 4: BIM / 3D / OSS CAD / Multi-generation AC1009..AC1032
    ("track_4_bim_3d_and_multilingual_oss_cad", "mozman/ezdxf", "master", "", 400),
    ("track_4_bim_3d_and_multilingual_oss_cad", "openscad/openscad", "master", "tests/data/dxf", 250),
    ("track_4_bim_3d_and_multilingual_oss_cad", "qcad/qcad", "master", "examples", 100),
    ("track_4_bim_3d_and_multilingual_oss_cad", "gdsestimating/dxf-parser", "master", "", 60),
    ("track_4_bim_3d_and_multilingual_oss_cad", "bjnortier/dxf", "master", "", 60),
    ("track_4_bim_3d_and_multilingual_oss_cad", "FreeCAD/FreeCAD", "main", "src/Mod/Draft", 80),
    ("track_4_bim_3d_and_multilingual_oss_cad", "LibreCAD/libdxfrw", "master", "", 80),
    ("track_4_bim_3d_and_multilingual_oss_cad", "codelibs/jww2dxf", "master", "", 50),
]

# Dynamic GitHub repository search queries for Track 1 (JP civil/standards) & Track 3 (GIS/survey)
GITHUB_SEARCH_TRACKS: List[Tuple[str, str, int]] = [
    ("track_1_jp_public_civil_and_standards", "dxf+japan+OR+jww+OR+sxf+OR+cad+jp", 8),
    ("track_1_jp_public_civil_and_standards", "dxf+civil+OR+architectural+OR+standard+drawing", 8),
    ("track_3_gis_survey_and_open_data_portals", "dxf+gis+OR+survey+OR+contour+OR+map+OR+geojson", 10),
    ("track_3_gis_survey_and_open_data_portals", "dxf+topography+OR+qgis+OR+utm+OR+parcel", 8),
    ("track_2_global_and_jp_manufacturer_cad_parts", "dxf+blocks+OR+cad+parts+OR+symbols", 8),
]

# Japanese public civil/standard CAD portals hosting .zip / .dxf
JP_PUBLIC_CAD_SEEDS: List[Tuple[str, str]] = [
    ("track_1_jp_public_civil_and_standards", "https://www.mlit.go.jp/tec/tec_tk_000037.html"),
    ("track_1_jp_public_civil_and_standards", "https://www.nilim.go.jp/lab/qbg/bunya/cals/hyoujunzu.html"),
    ("track_1_jp_public_civil_and_standards", "https://www.kensetsu.metro.tokyo.lg.jp/jigyo/tech/start/03-jyouhou/hyoujunzu/index.html"),
    ("track_1_jp_public_civil_and_standards", "https://www.gesui.metro.tokyo.lg.jp/business/b3/hyoujunzu/index.html"),
    ("track_1_jp_public_civil_and_standards", "https://www.pref.kanagawa.jp/docs/f4i/cnt/f417369/index.html"),
    ("track_1_jp_public_civil_and_standards", "https://www.pref.saitama.lg.jp/a1002/dobokuhyoujunzu.html"),
    ("track_1_jp_public_civil_and_standards", "https://www.pref.osaka.lg.jp/o130040/jigyokanri/hyojunsekkeizu/index.html"),
    ("track_1_jp_public_civil_and_standards", "https://www.pref.aichi.jp/soshiki/kensetsu-kikaku/hyoujunzu.html"),
]

# Open-data CKAN portals for Track 3 (GIS/survey DXF & ZIP)
CKAN_DXF_ENDPOINTS: List[Tuple[str, str, str]] = [
    ("track_3_gis_survey_and_open_data_portals", "https://catalog.data.gov/api/3/action/package_search", "DXF"),
    ("track_3_gis_survey_and_open_data_portals", "https://open.canada.ca/data/api/3/action/package_search", "DXF"),
    ("track_3_gis_survey_and_open_data_portals", "https://data.humdata.org/api/3/action/package_search", "DXF"),
]


def discover_github_tree_dxfs(repo: str, branch: str, prefix: str, track: str, cap: int) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for br in (branch, "main" if branch == "master" else "master"):
        api_url = f"https://api.github.com/repos/{repo}/git/trees/{br}?recursive=1"
        try:
            raw, _, _ = fetch_raw(api_url, max_bytes=12 * 1024 * 1024, timeout=20)
            tree = json.loads(raw.decode("utf-8", errors="replace")).get("tree", [])
            for entry in tree:
                if entry.get("type") != "blob":
                    continue
                path = entry.get("path", "")
                if not path.lower().endswith(".dxf"):
                    continue
                if prefix and not path.startswith(prefix):
                    continue
                out.append({
                    "track": track,
                    "kind": "dxf",
                    "url": f"https://raw.githubusercontent.com/{repo}/{br}/{urllib.parse.quote(path)}",
                    "source_tag": f"github:{repo}",
                })
                if len(out) >= cap:
                    break
            if out:
                break
        except Exception:
            continue
    return out


def discover_repo_zip_candidates() -> List[Dict[str, str]]:
    """Fast bulk ZIP archive discovery for high-yield OSS CAD, parts, JP civil, and GIS repos."""
    curated_zips = [
        # Track 2: CAD parts / blocks / symbols (huge libraries inside repo ZIPs!)
        ("track_2_global_and_jp_manufacturer_cad_parts", "https://github.com/qcad/qcad/archive/refs/heads/master.zip", "github_zip:qcad/qcad"),
        ("track_2_global_and_jp_manufacturer_cad_parts", "https://github.com/LibreCAD/LibreCAD/archive/refs/heads/master.zip", "github_zip:LibreCAD/LibreCAD"),
        # Track 4: BIM / 3D / multi-generation AC1009..AC1032
        ("track_4_bim_3d_and_multilingual_oss_cad", "https://github.com/mozman/ezdxf/archive/refs/heads/master.zip", "github_zip:mozman/ezdxf"),
        ("track_4_bim_3d_and_multilingual_oss_cad", "https://github.com/openscad/openscad/archive/refs/heads/master.zip", "github_zip:openscad/openscad"),
        ("track_4_bim_3d_and_multilingual_oss_cad", "https://github.com/LibreCAD/libdxfrw/archive/refs/heads/master.zip", "github_zip:LibreCAD/libdxfrw"),
        ("track_4_bim_3d_and_multilingual_oss_cad", "https://github.com/gdsestimating/dxf-parser/archive/refs/heads/master.zip", "github_zip:gdsestimating/dxf-parser"),
        ("track_4_bim_3d_and_multilingual_oss_cad", "https://github.com/bjnortier/dxf/archive/refs/heads/master.zip", "github_zip:bjnortier/dxf"),
    ]
    out: List[Dict[str, str]] = [
        {"track": tk, "kind": "zip", "url": u, "source_tag": tag}
        for (tk, u, tag) in curated_zips
    ]
    # Also fetch top GitHub search repos for Track 1 (JP/civil/standards) & Track 3 (GIS/survey) as repo ZIPs
    seen_repos = {"qcad/qcad", "LibreCAD/LibreCAD", "mozman/ezdxf", "openscad/openscad", "LibreCAD/libdxfrw", "gdsestimating/dxf-parser", "bjnortier/dxf"}
    for track, q, max_repos in GITHUB_SEARCH_TRACKS:
        url = f"https://api.github.com/search/repositories?q={q}&sort=stars&per_page={max_repos}"
        try:
            raw, _, _ = fetch_raw(url, max_bytes=2 * 1024 * 1024, timeout=14)
            for it in json.loads(raw.decode("utf-8", errors="replace")).get("items", []):
                full = it.get("full_name", "")
                br = it.get("default_branch", "main")
                size_kb = int(it.get("size", 0))
                if not full or full in seen_repos or size_kb > 95_000:
                    continue
                seen_repos.add(full)
                out.append({
                    "track": track,
                    "kind": "zip",
                    "url": f"https://github.com/{full}/archive/refs/heads/{br}.zip",
                    "source_tag": f"github_zip:{full}",
                })
        except Exception:
            continue
    return out


def discover_github_search_repos() -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    seen_repos: Set[str] = {r for (_, r, _, _, _) in GITHUB_TRACK_SOURCES}
    for track, q, max_repos in GITHUB_SEARCH_TRACKS:
        url = f"https://api.github.com/search/repositories?q={q}&sort=stars&per_page={max_repos}"
        try:
            raw, _, _ = fetch_raw(url, max_bytes=2 * 1024 * 1024, timeout=16)
            items = json.loads(raw.decode("utf-8", errors="replace")).get("items", [])
            for it in items:
                full = it.get("full_name", "")
                br = it.get("default_branch", "main")
                if not full or full in seen_repos:
                    continue
                seen_repos.add(full)
                found = discover_github_tree_dxfs(full, br, "", track, 80)
                out.extend(found)
        except Exception:
            continue
    return out


def discover_jp_public_seeds() -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    seen: Set[str] = set()
    for track, seed_url in JP_PUBLIC_CAD_SEEDS:
        try:
            raw, final_url, _ = fetch_raw(seed_url, max_bytes=4 * 1024 * 1024, timeout=18)
            html = raw.decode("utf-8", errors="ignore")
            links = LINK_DXF_OR_ZIP_RE.findall(html)
            # Prioritize .dxf and CAD-related .zip links
            cnt = 0
            for rel in links:
                abs_u = urllib.parse.urljoin(final_url, rel)
                if abs_u in seen:
                    continue
                low = abs_u.lower()
                kind = "dxf" if ".dxf" in low else "zip"
                seen.add(abs_u)
                out.append({
                    "track": track,
                    "kind": kind,
                    "url": abs_u,
                    "source_tag": f"jp_portal:{urllib.parse.urlparse(final_url).netloc}",
                })
                cnt += 1
                if cnt >= 25:
                    break
        except Exception:
            continue
    return out


def discover_ckan_dxf() -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    seen: Set[str] = set()
    for track, ep, fmt in CKAN_DXF_ENDPOINTS:
        url = ep + "?" + urllib.parse.urlencode({"fq": f"res_format:{fmt}", "rows": 40})
        try:
            raw, _, _ = fetch_raw(url, max_bytes=4 * 1024 * 1024, timeout=20)
            pkgs = json.loads(raw.decode("utf-8", errors="replace")).get("result", {}).get("results", [])
            for pkg in pkgs:
                for res in pkg.get("resources", []):
                    rurl = (res.get("url") or "").strip()
                    rfmt = (res.get("format") or "").strip().lower()
                    if not rurl.startswith(("http://", "https://")) or rurl in seen:
                        continue
                    if rfmt == "dxf" or ".dxf" in rurl.lower():
                        seen.add(rurl)
                        out.append({"track": track, "kind": "dxf", "url": rurl, "source_tag": f"ckan:{urllib.parse.urlparse(ep).netloc}"})
                    elif rfmt == "zip" or ".zip" in rurl.lower():
                        seen.add(rurl)
                        out.append({"track": track, "kind": "zip", "url": rurl, "source_tag": f"ckan:{urllib.parse.urlparse(ep).netloc}"})
        except Exception:
            continue
    return out


def dump_yaml(summary: Dict[str, Any]) -> str:
    lines = [
        "# BanDog R002 1,000+ Real DXF Corpus Manifest Summary (YAML)",
        f'schema_id: "{summary["schema_id"]}"',
        f'started_at_jst: "{summary["started_at_jst"]}"',
        f'completed_at_jst: "{summary["completed_at_jst"]}"',
        f'archive_location_note: "{summary["archive_location_note"]}"',
        f'total_files: {summary["total_files"]}',
        f'total_bytes: {summary["total_bytes"]}',
        f'manifest_jsonl_sha256: "{summary["manifest_jsonl_sha256"]}"',
    ]
    for key in ("per_track_counts", "per_acadver_counts", "per_encoding_counts", "per_kind_counts"):
        lines.append(f"{key}:")
        for k, v in sorted(summary[key].items()):
            lines.append(f"  {k}: {v}")
    return "\n".join(lines) + "\n"


def _write_checkpoint(archive_root: pathlib.Path, records: List[Dict[str, Any]], started_at: str) -> Dict[str, Any]:
    completed_at = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    jsonl_text = "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + ("\n" if records else "")
    (archive_root / "MANIFEST.jsonl").write_text(jsonl_text, encoding="utf-8")
    manifest_sha = hashlib.sha256(jsonl_text.encode("utf-8")).hexdigest()
    summary: Dict[str, Any] = {
        "schema_id": "yr.bandog.r002_dxf_1000plus_manifest.v1",
        "started_at_jst": started_at,
        "completed_at_jst": completed_at,
        "archive_location_note": r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf_1000plus (Outside Git)",
        "total_files": len(records),
        "total_bytes": sum(r["size_bytes"] for r in records),
        "manifest_jsonl_sha256": manifest_sha,
        "per_track_counts": dict(collections.Counter(r["track"] for r in records)),
        "per_acadver_counts": dict(collections.Counter(r["acadver"] for r in records)),
        "per_encoding_counts": dict(collections.Counter(r["encoding"] for r in records)),
        "per_kind_counts": dict(collections.Counter(r["dxf_kind"] for r in records)),
    }
    yaml_text = dump_yaml(summary)
    (archive_root / "MANIFEST.yaml").write_text(yaml_text, encoding="utf-8")
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS_DIR / "dxf_1000plus_r002_manifest.jsonl").write_text(jsonl_text, encoding="utf-8")
    (ARTIFACTS_DIR / "dxf_1000plus_r002_manifest.yaml").write_text(yaml_text, encoding="utf-8")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description="R002 1,000+ Real DXF 4-Track Resumable Harvester")
    ap.add_argument(
        "--archive-root",
        default=r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf_1000plus",
    )
    ap.add_argument("--target-cap", type=int, default=1600)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    archive_root = pathlib.Path(args.archive_root)
    archive_root.mkdir(parents=True, exist_ok=True)
    for t in (
        "track_1_jp_public_civil_and_standards",
        "track_2_global_and_jp_manufacturer_cad_parts",
        "track_3_gis_survey_and_open_data_portals",
        "track_4_bim_3d_and_multilingual_oss_cad",
    ):
        (archive_root / t).mkdir(parents=True, exist_ok=True)

    started_at = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    records: List[Dict[str, Any]] = []
    seen_sha: Set[str] = set()
    manifest_path = archive_root / "MANIFEST.jsonl"
    if manifest_path.exists():
        for line in manifest_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                records.append(r)
                seen_sha.add(r["sha256"])

    print(f"[RESUME] Existing unique DXFs: {len(records)}", flush=True)

    # Seed from existing 57-DXF archive if present (instant, zero network!)
    prior_57 = pathlib.Path(r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf\MANIFEST.jsonl")
    if prior_57.exists() and len(records) < 50:
        for line in prior_57.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r["sha256"] in seen_sha:
                continue
            src_fp = prior_57.parent / r["archive_relpath"]
            if not src_fp.exists():
                continue
            data = src_fp.read_bytes()
            meta = detect_dxf_meta(data)
            if not meta:
                continue
            track = (
                "track_2_global_and_jp_manufacturer_cad_parts"
                if "librecad" in r.get("domain_category", "")
                else "track_4_bim_3d_and_multilingual_oss_cad"
            )
            rel = f"{track}/{meta[1]}_{r['sha256'][:16]}.dxf"
            (archive_root / rel).write_bytes(data)
            seen_sha.add(r["sha256"])
            records.append({
                "sha256": r["sha256"],
                "track": track,
                "dxf_kind": meta[0],
                "acadver": meta[1],
                "encoding": meta[2],
                "source_tag": r.get("source_repo", "prior_r002_dxf"),
                "source_url": r.get("source_url", ""),
                "parent_zip_url": None,
                "inner_relpath": None,
                "size_bytes": len(data),
                "archive_relpath": rel,
                "harvested_at_jst": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
            })

    # Discover candidates across all 4 tracks (fast Repo-ZIPs first + JP public portals + CKAN)
    print("[DISCOVER] Querying repo ZIPs, JP public portals, and CKAN...", flush=True)
    cands: List[Dict[str, str]] = []
    cands.extend(discover_repo_zip_candidates())
    cands.extend(discover_jp_public_seeds())
    cands.extend(discover_ckan_dxf())

    # Deduplicate candidate URLs & interleave by track for balanced 4-track coverage
    by_track: Dict[str, List[Dict[str, str]]] = collections.defaultdict(list)
    seen_urls: Set[str] = set()
    for c in cands:
        if c["url"] not in seen_urls:
            seen_urls.add(c["url"])
            by_track[c["track"]].append(c)

    print("[DISCOVER] Candidates per track:", {k: len(v) for k, v in by_track.items()}, flush=True)

    ordered: List[Dict[str, str]] = []
    max_d = max((len(v) for v in by_track.values()), default=0)
    for idx in range(max_d):
        for tk in sorted(by_track.keys()):
            if idx < len(by_track[tk]):
                ordered.append(by_track[tk][idx])

    lock = threading.Lock()
    since_ckpt = 0

    def _process_candidate(c: Dict[str, str]) -> List[Tuple[bytes, Tuple[str, str, str], Optional[str], Optional[str], str]]:
        """Download direct DXF or extract DXFs from ZIP. Returns list of (bytes, meta, parent_zip, inner_rel, final_url)."""
        out_items: List[Tuple[bytes, Tuple[str, str, str], Optional[str], Optional[str], str]] = []
        try:
            max_b = MAX_SINGLE_ARCHIVE_BYTES if c["kind"] == "zip" else MAX_SINGLE_DXF_BYTES
            data, final_url, _ = fetch_raw(c["url"], max_bytes=max_b, timeout=22)
            if c["kind"] == "zip" or data.startswith(b"PK\x03\x04"):
                try:
                    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
                        extracted = 0
                        for zi in zf.infolist():
                            if zi.is_dir() or zi.file_size > MAX_SINGLE_DXF_BYTES:
                                continue
                            if not zi.filename.lower().endswith(".dxf"):
                                continue
                            dxf_bytes = zf.read(zi)
                            meta = detect_dxf_meta(dxf_bytes)
                            if meta:
                                out_items.append((dxf_bytes, meta, final_url, zi.filename, final_url))
                                extracted += 1
                                if extracted >= 500:
                                    break
                except Exception:
                    pass
            else:
                meta = detect_dxf_meta(data)
                if meta:
                    out_items.append((data, meta, None, None, final_url))
        except Exception:
            pass
        return out_items

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        fut_to_c = {}
        for c in ordered:
            if len(records) >= args.target_cap:
                break
            fut = ex.submit(_process_candidate, c)
            fut_to_c[fut] = c

        for fut in concurrent.futures.as_completed(fut_to_c):
            c = fut_to_c[fut]
            try:
                items = fut.result()
            except Exception:
                continue
            with lock:
                for dxf_bytes, meta, parent_zip, inner_rel, final_url in items:
                    if len(records) >= args.target_cap:
                        break
                    sha = hashlib.sha256(dxf_bytes).hexdigest()
                    if sha in seen_sha:
                        continue
                    seen_sha.add(sha)
                    rel = f"{c['track']}/{meta[1]}_{sha[:16]}.dxf"
                    (archive_root / rel).write_bytes(dxf_bytes)
                    records.append({
                        "sha256": sha,
                        "track": c["track"],
                        "dxf_kind": meta[0],
                        "acadver": meta[1],
                        "encoding": meta[2],
                        "source_tag": c["source_tag"],
                        "source_url": c["url"],
                        "parent_zip_url": parent_zip,
                        "inner_relpath": inner_rel,
                        "size_bytes": len(dxf_bytes),
                        "archive_relpath": rel,
                        "harvested_at_jst": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
                    })
                    since_ckpt += 1
                    if since_ckpt >= 50:
                        since_ckpt = 0
                        sm = _write_checkpoint(archive_root, records, started_at)
                        print(f"[CKPT] total={sm['total_files']} tracks={sm['per_track_counts']}", flush=True)
            if len(records) >= args.target_cap:
                break

    final_summary = _write_checkpoint(archive_root, records, started_at)
    print(json.dumps(final_summary, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
