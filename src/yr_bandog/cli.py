#!/usr/bin/env python3
"""
YamRail BanDog Stage 2 — Blind Verdict CLI
Outputs strict JSON verdict for a code snippet file (or stdin) using v4d + M3->M2->M1.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .engine import BanDogV4dEngine


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="YamRail BanDog Stage 2 CLI (v4d + M3->M2->M1)")
    parser.add_argument("--input", type=Path, help="Path to extracted code file (reads stdin if omitted)")
    parser.add_argument("--language", type=str, default=None, help="Optional language hint (vba/javascript/python)")
    parser.add_argument("--llama-bin", type=Path, required=True)
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument(
        "--schema-path",
        type=Path,
        default=Path(__file__).resolve().parent.parent.parent / "schemas" / "verdict_schema.json",
    )
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--skip-weight-verify", action="store_true")
    args = parser.parse_args(argv)

    raw_code = args.input.read_text(encoding="utf-8", errors="replace") if args.input else sys.stdin.read()
    engine = BanDogV4dEngine(
        llama_bin=args.llama_bin,
        model_path=args.model_path,
        schema_path=args.schema_path,
        threads=args.threads,
        verify_weights=not args.skip_weight_verify,
    )
    result = engine.classify_code(raw_code, language=args.language)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
