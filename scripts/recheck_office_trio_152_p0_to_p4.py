#!/usr/bin/env python3
"""Re-evaluate all 152 real Office Trio files (38 JP + 114 Intl) through upgraded P0-P3 gates."""

from __future__ import annotations

import collections
import json
import pathlib
import sys

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE / "src"))

from yr_quarantine.language_gate import get_language_policy
from yr_quarantine.router import route_file


def main() -> int:
    corpora = [
        ("jp_38", pathlib.Path(r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio")),
        ("intl_114", pathlib.Path(r"G:\マイドライブ\BanDog_Corpus_Archive\corpus_multilingual_r002_office_trio_intl")),
    ]
    pol_strict = get_language_policy("strict_en_ja")
    pol_mhlw = get_language_policy("mhlw_14")

    summary = {}
    for cname, root in corpora:
        mpath = root / "MANIFEST.jsonl"
        c_default: collections.Counter[str] = collections.Counter()
        c_strict: collections.Counter[str] = collections.Counter()
        c_mhlw: collections.Counter[str] = collections.Counter()
        flags_mhlw: collections.Counter[str] = collections.Counter()
        m3_fp = 0
        camo_fp = 0
        dark_benign_files = 0
        zawgyi_caught = []
        total = 0

        for line in mpath.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            rel = (
                rec.get("archive_relpath")
                or rec.get("stored_filename")
                or rec.get("stored_relpath")
                or rec.get("relpath")
                or rec.get("local_relpath")
                or rec.get("saved_relpath")
            )
            fp = (root / rel) if rel else None
            if fp is None or not fp.exists():
                fp = (root / rec["format"] / rel) if rel else None
            if fp is None or not fp.exists():
                matches = list(root.rglob(f"*{rec['sha256'][:12]}*"))
                fp = matches[0] if matches else None
            if fp is None or not fp.exists():
                continue

            total += 1
            r0 = route_file(fp)
            rs = route_file(fp, language_policy=pol_strict)
            rm = route_file(fp, language_policy=pol_mhlw)
            c_default[str(r0["exit_code"])] += 1
            c_strict[str(rs["exit_code"])] += 1
            c_mhlw[str(rm["exit_code"])] += 1
            for f in rm["flags"]:
                flags_mhlw[f] += 1
            if any("M3_INJECTION" in f for f in r0["flags"]):
                m3_fp += 1
            if "OOXML_CAMOUFLAGE_LOW_CONTRAST_COMPOSITE" in r0["flags"]:
                camo_fp += 1
            if r0.get("counts", {}).get("ooxml_dark_bg_white_text_benign_hits", 0) > 0:
                dark_benign_files += 1
            if "ENC_ZAWGYI_SUSPECTED" in rm["flags"]:
                zawgyi_caught.append(rec["sha256"][:16])

        summary[cname] = {
            "total_files": total,
            "default_router_exits": dict(c_default),
            "strict_en_ja_exits": dict(c_strict),
            "mhlw_14_exits": dict(c_mhlw),
            "m3_fp_count": m3_fp,
            "camouflage_composite_fp_count": camo_fp,
            "dark_bg_white_text_benign_files": dark_benign_files,
            "zawgyi_caught_sha_prefixes": zawgyi_caught,
            "top_mhlw_flags": dict(flags_mhlw.most_common(12)),
        }

    out = WORKSPACE / "artifacts" / "office_trio_p0_to_p4_recheck_152.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
