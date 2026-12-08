#!/usr/bin/env python3
"""
YamRail — Independent Japanese Gov/Municipal 6-Track Corpus Harvester
Task ID: YR_TASK_AG_INDEPENDENT_GOV_HARVEST_AND_146_REPLAY_20261208
Python 3.11+ stdlib only. Non-executing, magic-byte verified, blind-logged.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from yr_quarantine.common import (
    MAX_INPUT_BYTES,
    classify_magic_bytes,
    decode_zip_member_name,
    inspect_zip_safety,
    sha256_bytes,
)

# Target quotas (total = 107)
TARGET_QUOTAS = {
    "excel_ooxml": 36,
    "excel_ole2_xls": 18,
    "word_docx": 13,
    "powerpoint_pptx": 5,
    "pdf": 16,
    "dxf_and_cp932_zip": 19,
}

# Curated official Japanese government / prefectural / municipal seed portals
SEED_PORTALS = [
    # 1. Env Ministry GHG & MLIT / METI / MIC / MHLW live form portals
    "https://ghg-santeikohyo.env.go.jp/",
    "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudouhoken/hokenryou/yoshiki.html",
    "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/koyou/koyouhoken/index_00003.html",
    "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/koyou/joseikin/kyoutsuu_shinsei.html",
    "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/koyou/joseikin/jimusakusei_yoshiki.html",
    "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudoukijun/index.html",
    "https://www.mhlw.go.jp/bunya/roudoukijun/roudoujouken01/",
    "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudoukijun/roudouzikan/070614-2.html",
    "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudoukijun/rousai/rousaihoken06/",
    "https://www.mhlw.go.jp/bunya/roudoukijun/anzeneisei36/index.html",
    "https://www.mlit.go.jp/tec/kanri/index.html",
    "https://www.mlit.go.jp/tec/it/index.html",
    "https://www.mlit.go.jp/totikensangyo/const/1_6_bt_000180.html",
    "https://www.meti.go.jp/statistics/tyo/kougyo/index.html",
    "https://www.soumu.go.jp/toukei_toukatsu/data/kokusei/index.html",
    "https://www.e-stat.go.jp/",
    "https://www.mext.go.jp/a_menu/shinkou/hojyo/boshu/1394559.htm",
    "https://www.digital.go.jp/resources/standard_guidelines",
    "https://www.digital.go.jp/policies/data_strategy_government_standard",
    "https://www.ktr.mlit.go.jp/gijyutu/gijyutu00000037.html",
    "https://www.kkr.mlit.go.jp/plan/gijutsu/index.html",
    "https://www.pref.aomori.lg.jp/soshiki/kendo/seibi/hyoujyun_sekkeizu.html",
    "https://www.pref.hiroshima.lg.jp/soshiki/98/dobokuhyoujyunsekkeizu.html",
    "https://www.pref.toyama.jp/1501/kendodukuri/gijutsu/hyoujunzu/index.html",
]

SUBLINK_KEYWORDS = (
    "yoshiki", "yousiki", "format", "form", "tool", "download", "hyojun",
    "hyoujun", "dxf", "cad", "sekkei", "doboku", "kensetsu", "template",
    "pptx", "xls", "docx", "shinsei", "様式", "標準図", "標準設計", "申請",
)

EXT_TO_TRACK_HINT = {
    ".xlsx": "excel_ooxml",
    ".xlsm": "excel_ooxml",
    ".xls": "excel_ole2_xls",
    ".docx": "word_docx",
    ".pptx": "powerpoint_pptx",
    ".pdf": "pdf",
    ".dxf": "dxf_and_cp932_zip",
    ".zip": "dxf_and_cp932_zip",
}


def is_allowlisted_gov_url(url: str) -> bool:
    try:
        p = urllib.parse.urlparse(url)
    except Exception:
        return False
    if p.scheme not in ("http", "https"):
        return False
    host = (p.hostname or "").lower()
    if not host:
        return False
    if host.endswith(".go.jp") or host.endswith(".lg.jp") or host.endswith(".ed.jp"):
        return True
    # Official Japanese prefectural/municipal .jp domains (e.g. pref.aichi.jp, city.nagoya.jp)
    if re.match(r"^(?:[a-z0-9-]+\.)?(?:pref|city)\.[a-z0-9-]+\.jp$", host):
        return True
    return False


class _HrefParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag.lower() == "a":
            for k, v in attrs:
                if k.lower() == "href" and v:
                    self.hrefs.append(v.strip())


def _safe_url(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(
        (
            p.scheme,
            p.netloc,
            urllib.parse.quote(p.path, safe="/%:@!$&'()*+,;=-._~"),
            urllib.parse.quote(p.query, safe="=&%:@!$'()*+,;/-._~"),
            "",
        )
    )


def _fetch_bytes(url: str, max_bytes: int = MAX_INPUT_BYTES + 1, timeout: int = 12) -> Tuple[Optional[bytes], str, Optional[str]]:
    if not is_allowlisted_gov_url(url):
        return None, "BLOCKED_NOT_ALLOWLISTED", None
    req = urllib.request.Request(
        _safe_url(url),
        headers={"User-Agent": "YamRail-GovCorpusAudit-v03/1.0 (non-executing research)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            if not is_allowlisted_gov_url(final_url):
                return None, "BLOCKED_REDIRECT_NOT_ALLOWLISTED", final_url
            buf = bytearray()
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                buf.extend(chunk)
                if len(buf) > max_bytes:
                    return None, "EXCEEDED_MAX_INPUT_BYTES", final_url
            return bytes(buf), f"HTTP_{resp.status}", final_url
    except urllib.error.HTTPError as e:
        return None, f"HTTP_ERROR_{e.code}", None
    except Exception as e:
        return None, f"FETCH_ERROR_{type(e).__name__}", None


def _detect_actual_track(data: bytes, magic: str) -> Optional[str]:
    if magic == "PDF":
        return "pdf"
    if magic == "DXF_ASCII":
        return "dxf_and_cp932_zip"
    if magic == "OLE2_CFB":
        return "excel_ole2_xls"
    if magic == "ZIP_CONTAINER":
        zstat = inspect_zip_safety(data)
        if not zstat["valid_zip"]:
            return None
        low = {n.lower() for n in zstat["member_names"]}
        if "[content_types].xml" in low:
            if any(n.startswith("xl/") for n in low):
                return "excel_ooxml"
            if any(n.startswith("word/") for n in low):
                return "word_docx"
            if any(n.startswith("ppt/") for n in low):
                return "powerpoint_pptx"
            return None
        # Distribution ZIP
        if zstat["cp932_zip_member_detected"] or any(n.endswith(".dxf") for n in low):
            return "dxf_and_cp932_zip"
        return "dxf_and_cp932_zip"
    return None


def harvest_gov_corpus(out_dir: Path, manifest_path: Path, extra_portals: List[str]) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 2-hop shallow discovery
    portal_queue: List[Tuple[str, int]] = [(u, 0) for u in SEED_PORTALS + extra_portals]
    visited_portals: Set[str] = set()
    candidates_by_track: Dict[str, List[str]] = {k: [] for k in TARGET_QUOTAS}
    seen_file_urls: Set[str] = set()
    portal_logs: List[Dict[str, Any]] = []

    max_portal_fetches = 85
    while portal_queue and len(visited_portals) < max_portal_fetches:
        purl, depth = portal_queue.pop(0)
        if purl in visited_portals or not is_allowlisted_gov_url(purl):
            continue
        visited_portals.add(purl)
        body, status, final_url = _fetch_bytes(purl, max_bytes=1500 * 1024, timeout=10)
        found_files = 0
        if body and status.startswith("HTTP_2"):
            parser = _HrefParser()
            try:
                parser.feed(body.decode("utf-8", errors="replace"))
            except Exception:
                pass
            base = final_url or purl
            sub_added = 0
            for href in parser.hrefs:
                abs_u = urllib.parse.urljoin(base, href).split("#")[0]
                if not is_allowlisted_gov_url(abs_u):
                    continue
                path_low = urllib.parse.urlparse(abs_u).path.lower()
                matched_ext = next((ext for ext in EXT_TO_TRACK_HINT if path_low.endswith(ext)), None)
                if matched_ext:
                    if abs_u not in seen_file_urls:
                        seen_file_urls.add(abs_u)
                        candidates_by_track[EXT_TO_TRACK_HINT[matched_ext]].append(abs_u)
                        found_files += 1
                elif depth == 0 and sub_added < 5 and (path_low.endswith(".html") or path_low.endswith(".htm") or path_low.endswith("/")):
                    low_u = abs_u.lower()
                    if any(kw in low_u for kw in SUBLINK_KEYWORDS) and abs_u not in visited_portals:
                        portal_queue.append((abs_u, 1))
                        sub_added += 1
        portal_logs.append({"portal_url": purl, "depth": depth, "status": status, "found_files": found_files})
        if found_files > 0:
            print(f"[PORTAL] d={depth} {status:12s} files={found_files:3d} {purl}", flush=True)

    print(
        "[CANDIDATES]",
        {k: len(v) for k, v in candidates_by_track.items()},
        flush=True,
    )

    collected: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    seen_sha: Set[str] = set()
    track_counts: Dict[str, int] = {k: 0 for k in TARGET_QUOTAS}

    if manifest_path.is_file():
        prev = json.loads(manifest_path.read_text(encoding="utf-8"))
        collected = list(prev.get("collected_samples", []))
        rejected = list(prev.get("rejected_or_failed_fetches", []))
        for c in collected:
            seen_sha.add(c["sha256"])
            t = c["track"]
            track_counts[t] = track_counts.get(t, 0) + 1
        print("[RESUMED_FROM_MANIFEST]", track_counts, "TOTAL:", len(collected), flush=True)

    ext_suffix = {
        "excel_ooxml": ".bin_xlsx",
        "excel_ole2_xls": ".bin_xls",
        "word_docx": ".bin_docx",
        "powerpoint_pptx": ".bin_pptx",
        "pdf": ".bin_pdf",
        "dxf_and_cp932_zip": ".bin_dxfzip",
    }

    # Fetch per track prioritizing rare tracks first (pptx, dxf/zip, xls, docx, xlsx, pdf)
    track_order = [
        "powerpoint_pptx",
        "dxf_and_cp932_zip",
        "excel_ole2_xls",
        "word_docx",
        "excel_ooxml",
        "pdf",
    ]

    for target_track in track_order:
        quota = TARGET_QUOTAS[target_track]
        urls = candidates_by_track[target_track]
        # Prefer .xlsm first for excel_ooxml
        if target_track == "excel_ooxml":
            urls = sorted(urls, key=lambda u: (0 if u.lower().endswith(".xlsm") else 1, u))

        for url in urls:
            if track_counts[target_track] >= quota:
                break
            data, status, final_url = _fetch_bytes(url, max_bytes=MAX_INPUT_BYTES, timeout=15)
            now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if data is None:
                rejected.append({"url": url, "fetched_at_utc": now_utc, "reason": status})
                continue

            magic = classify_magic_bytes(data)
            if magic in ("REJECTED_HTML_ERROR_PAGE", "EMPTY", "UNKNOWN_BINARY"):
                rejected.append({"url": url, "fetched_at_utc": now_utc, "reason": f"MAGIC_REJECTED:{magic}"})
                continue

            actual_track = _detect_actual_track(data, magic)
            if actual_track is None or track_counts.get(actual_track, 0) >= TARGET_QUOTAS.get(actual_track, 0):
                continue

            # If distribution ZIP contains DXF/Office files, also extract up to 4 unique DXFs if quota allows
            if magic == "ZIP_CONTAINER" and actual_track == "dxf_and_cp932_zip":
                # First save the ZIP itself
                dig = sha256_bytes(data)
                if dig not in seen_sha and track_counts["dxf_and_cp932_zip"] < TARGET_QUOTAS["dxf_and_cp932_zip"]:
                    seen_sha.add(dig)
                    idx = len(collected) + 1
                    sid = f"GOV_{idx:03d}_{dig[:10]}"
                    fname = sid + ".bin_zip"
                    (out_dir / fname).write_bytes(data)
                    track_counts["dxf_and_cp932_zip"] += 1
                    dom = (urllib.parse.urlparse(final_url or url).hostname or "").lower()
                    collected.append(
                        {
                            "sample_id": sid,
                            "local_filename": fname,
                            "track": "dxf_and_cp932_zip",
                            "source_url": final_url or url,
                            "domain": dom,
                            "fetched_at_utc": now_utc,
                            "size_bytes": len(data),
                            "sha256": dig,
                            "magic_type": magic,
                        }
                    )
                    print(f"[SAVED] {idx:03d} {sid} dxf_zip(ZIP) {len(data):8d}B {dom}", flush=True)

                # Extract up to 4 inner unique DXF/XLS/XLSX/DOCX/PPTX members safely (in-memory)
                try:
                    zstat = inspect_zip_safety(data)
                    if zstat["valid_zip"] and not zstat["zip_bomb_triggered"] and not zstat["path_traversal_detected"]:
                        extracted_here = 0
                        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
                            for zi in zf.infolist():
                                if zi.is_dir() or zi.file_size > MAX_INPUT_BYTES or extracted_here >= 4:
                                    continue
                                inner = zf.read(zi)
                                im = classify_magic_bytes(inner)
                                itrack = _detect_actual_track(inner, im)
                                if itrack and track_counts[itrack] < TARGET_QUOTAS[itrack]:
                                    idig = sha256_bytes(inner)
                                    if idig in seen_sha:
                                        continue
                                    seen_sha.add(idig)
                                    idx = len(collected) + 1
                                    sid = f"GOV_{idx:03d}_{idig[:10]}"
                                    fname = sid + (".bin_dxf" if im == "DXF_ASCII" else ext_suffix[itrack])
                                    (out_dir / fname).write_bytes(inner)
                                    track_counts[itrack] += 1
                                    extracted_here += 1
                                    dom = (urllib.parse.urlparse(final_url or url).hostname or "").lower()
                                    collected.append(
                                        {
                                            "sample_id": sid,
                                            "local_filename": fname,
                                            "track": itrack,
                                            "source_url": final_url or url,
                                            "extracted_from_zip": True,
                                            "domain": dom,
                                            "fetched_at_utc": now_utc,
                                            "size_bytes": len(inner),
                                            "sha256": idig,
                                            "magic_type": im,
                                        }
                                    )
                                    print(f"[SAVED] {idx:03d} {sid} {itrack:17s} {len(inner):8d}B (from ZIP) {dom}", flush=True)
                except Exception:
                    pass
                continue

            dig = sha256_bytes(data)
            if dig in seen_sha:
                continue
            seen_sha.add(dig)
            idx = len(collected) + 1
            sid = f"GOV_{idx:03d}_{dig[:10]}"
            fname = sid + (".bin_dxf" if magic == "DXF_ASCII" else ext_suffix[actual_track])
            (out_dir / fname).write_bytes(data)
            track_counts[actual_track] += 1
            dom = (urllib.parse.urlparse(final_url or url).hostname or "").lower()
            collected.append(
                {
                    "sample_id": sid,
                    "local_filename": fname,
                    "track": actual_track,
                    "source_url": final_url or url,
                    "domain": dom,
                    "fetched_at_utc": now_utc,
                    "size_bytes": len(data),
                    "sha256": dig,
                    "magic_type": magic,
                }
            )
            print(f"[SAVED] {idx:03d} {sid} {actual_track:17s} {len(data):8d}B {dom}", flush=True)

    manifest = {
        "document": "gov_corpus_independent_manifest",
        "task_id": "YR_TASK_AG_INDEPENDENT_GOV_HARVEST_AND_146_REPLAY_20261208",
        "date": "2026-12-08",
        "target_quotas": TARGET_QUOTAS,
        "collected_by_track": track_counts,
        "collected_total": len(collected),
        "rejected_or_failed_count": len(rejected),
        "portal_visit_count": len(portal_logs),
        "collected_samples": collected,
        "rejected_or_failed_fetches": rejected,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[HARVEST_DONE]", track_counts, "TOTAL:", len(collected), flush=True)
    return manifest


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=ROOT / "corpus_gov_independent")
    parser.add_argument("--manifest", type=Path, default=ROOT / "artifacts" / "gov_corpus_independent_manifest.json")
    parser.add_argument("--extra-portal", action="append", default=[])
    args = parser.parse_args(argv)
    harvest_gov_corpus(args.out_dir, args.manifest, args.extra_portal)
    return 0


if __name__ == "__main__":
    sys.exit(main())
