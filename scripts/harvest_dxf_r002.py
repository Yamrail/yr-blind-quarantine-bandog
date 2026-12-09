#!/usr/bin/env python3
r"""
YamRail Blind Quarantine — R002 Real-World DXF Corpus Harvester (v0.4)
Python 3.11+ stdlib only.

Harvests real ASCII .dxf drawings (AC1009..AC1032, architectural/civil/mechanical/electrical/CAD
standards) from public open-source CAD repositories and official portals, validates ASCII DXF
structure (SECTION + EOF), records $ACADVER & encoding (ASCII/UTF-8/CP932), deduplicates by
SHA-256, stores raw files OUTSIDE Git at:
  G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf\
and emits SHA-256 JSONL + YAML manifests (plus blind copies in artifacts/).
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import datetime as dt
import hashlib
import json
import pathlib
import re
import ssl
import urllib.request
from typing import Any, Dict, List, Optional, Set, Tuple

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = WORKSPACE / "artifacts"

MAX_DXF_BYTES = 16 * 1024 * 1024  # 16 MiB cap
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) YamRail-BanDog-R002-DXF/0.4"

# Public open-source CAD repositories with real AutoCAD / QCAD / LibreCAD DXF drawings
GITHUB_REPOS: List[Tuple[str, str, str, str]] = [
    ("qcad/qcad", "master", "examples", "cad_arch_mech_elec"),
    ("gdsestimating/dxf-parser", "master", "test/data", "cad_autocad_samples"),
    ("bjnortier/dxf", "master", "test/resources", "cad_autocad_samples"),
    ("mozman/ezdxf", "master", "examples_dxf", "cad_ezdxf_generations"),
    ("LibreCAD/LibreCAD", "master", "librecad/support/library", "cad_librecad_blocks"),
]

ACADVER_RE = re.compile(rb"\$ACADVER\r?\n\s*1\r?\n\s*(AC\d{4})")
EOF_RE = re.compile(rb"(?:^|\r?\n)\s*0\r?\n\s*EOF\b")


def fetch_raw(url: str, max_bytes: int, timeout: int = 16) -> Tuple[bytes, str, int]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        status = int(getattr(resp, "status", 200))
        final_url = resp.geturl()
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("SIZE_LIMIT_EXCEEDED")
        return data, final_url, status


def discover_github_dxf_urls() -> List[Dict[str, str]]:
    candidates: List[Dict[str, str]] = []
    seen: Set[str] = set()

    for repo, branch, prefix, domain in GITHUB_REPOS:
        api_url = f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1"
        try:
            raw, _, _ = fetch_raw(api_url, max_bytes=8 * 1024 * 1024, timeout=18)
            tree = json.loads(raw.decode("utf-8", errors="replace")).get("tree", [])
            found = 0
            for entry in tree:
                if entry.get("type") != "blob":
                    continue
                path = entry.get("path", "")
                if not path.lower().endswith(".dxf"):
                    continue
                if prefix and not path.startswith(prefix):
                    continue
                raw_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{path}"
                if raw_url not in seen:
                    seen.add(raw_url)
                    candidates.append({
                        "url": raw_url,
                        "repo": repo,
                        "domain_category": domain,
                    })
                    found += 1
                    if found >= 15:
                        break
        except Exception:
            continue
    return candidates


def detect_dxf_meta(data: bytes) -> Optional[Tuple[str, str]]:
    """Validate ASCII DXF (non-binary, contains SECTION and EOF) and return (acadver, encoding)."""
    if data.startswith(b"AutoCAD Binary DXF"):
        return None
    if b"SECTION" not in data[:4096] or not EOF_RE.search(data[-4096:]):
        return None
    m = ACADVER_RE.search(data[:32768])
    acadver = m.group(1).decode("ascii") if m else "UNKNOWN"
    enc = "ASCII"
    if any(b >= 0x80 for b in data[:65536]):
        try:
            data[:65536].decode("utf-8")
            enc = "UTF-8"
        except UnicodeDecodeError:
            enc = "CP932_OR_LEGACY"
    return acadver, enc


def dump_yaml(summary: Dict[str, Any]) -> str:
    lines = [
        "# BanDog R002 Real-World DXF Corpus Manifest Summary (YAML)",
        f'schema_id: "{summary["schema_id"]}"',
        f'started_at_jst: "{summary["started_at_jst"]}"',
        f'completed_at_jst: "{summary["completed_at_jst"]}"',
        f'archive_location_note: "{summary["archive_location_note"]}"',
        f'total_files: {summary["total_files"]}',
        f'total_bytes: {summary["total_bytes"]}',
        f'manifest_jsonl_sha256: "{summary["manifest_jsonl_sha256"]}"',
    ]
    for key in ("per_acadver_counts", "per_encoding_counts", "per_domain_counts"):
        lines.append(f"{key}:")
        for k, v in sorted(summary[key].items()):
            lines.append(f"  {k}: {v}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="R002 Real-World DXF Corpus Harvester")
    ap.add_argument(
        "--archive-root",
        default=r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf",
    )
    ap.add_argument("--max-total", type=int, default=60)
    args = ap.parse_args()

    archive_root = pathlib.Path(args.archive_root)
    archive_root.mkdir(parents=True, exist_ok=True)
    (archive_root / "dxf").mkdir(parents=True, exist_ok=True)

    started_at = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    manifest_jsonl_path = archive_root / "MANIFEST.jsonl"
    existing: List[Dict[str, Any]] = []
    seen_sha: Set[str] = set()
    if manifest_jsonl_path.exists():
        for line in manifest_jsonl_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                existing.append(rec)
                seen_sha.add(rec["sha256"])

    cands = discover_github_dxf_urls()
    print(f"[DISCOVER] Found {len(cands)} candidate public DXF drawings", flush=True)

    def _dl(c: Dict[str, str]) -> Optional[Tuple[Dict[str, str], bytes, str, int, str, str]]:
        try:
            data, final_url, status = fetch_raw(c["url"], max_bytes=MAX_DXF_BYTES, timeout=18)
            meta = detect_dxf_meta(data)
            if meta is None:
                return None
            return c, data, final_url, status, meta[0], meta[1]
        except Exception:
            return None

    new_records: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(_dl, cands):
            if res is None:
                continue
            if len(existing) + len(new_records) >= args.max_total:
                break
            c, data, final_url, status, acadver, enc = res
            sha = hashlib.sha256(data).hexdigest()
            if sha in seen_sha:
                continue
            seen_sha.add(sha)
            rel = f"dxf/{acadver}_{sha[:16]}.dxf"
            (archive_root / rel).write_bytes(data)
            new_records.append({
                "sha256": sha,
                "format": "dxf",
                "acadver": acadver,
                "encoding": enc,
                "domain_category": c["domain_category"],
                "source_repo": c["repo"],
                "source_url": c["url"],
                "final_url": final_url,
                "http_status": status,
                "size_bytes": len(data),
                "archive_relpath": rel,
                "harvested_at_jst": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
            })

    all_records = existing + new_records
    completed_at = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    jsonl_text = "\n".join(json.dumps(r, ensure_ascii=False) for r in all_records) + ("\n" if all_records else "")
    manifest_jsonl_path.write_text(jsonl_text, encoding="utf-8")
    manifest_sha = hashlib.sha256(jsonl_text.encode("utf-8")).hexdigest()

    summary: Dict[str, Any] = {
        "schema_id": "yr.bandog.r002_dxf_manifest.v1",
        "started_at_jst": started_at,
        "completed_at_jst": completed_at,
        "archive_location_note": r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_r002_dxf (Outside Git)",
        "total_files": len(all_records),
        "total_bytes": sum(r["size_bytes"] for r in all_records),
        "manifest_jsonl_sha256": manifest_sha,
        "per_acadver_counts": dict(collections.Counter(r["acadver"] for r in all_records)),
        "per_encoding_counts": dict(collections.Counter(r["encoding"] for r in all_records)),
        "per_domain_counts": dict(collections.Counter(r["domain_category"] for r in all_records)),
    }
    yaml_text = dump_yaml(summary)
    (archive_root / "MANIFEST.yaml").write_text(yaml_text, encoding="utf-8")
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS_DIR / "dxf_r002_manifest.jsonl").write_text(jsonl_text, encoding="utf-8")
    (ARTIFACTS_DIR / "dxf_r002_manifest.yaml").write_text(yaml_text, encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
