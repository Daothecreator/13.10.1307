#!/usr/bin/env python3
"""
cern_cms_lumi.py — CERN CMS Open Data Golden JSON (Record 1002 / Cert_190456-208686)
luminosity-section parser, interval counter, membership validator, and fixity checker.
"""

import argparse
import hashlib
import json
from pathlib import Path


def analyze_golden_json(data: dict[str, list[list[int]]]) -> dict:
    runs = sorted(int(r) for r in data.keys())
    total_intervals = 0
    total_lumi_sections = 0
    for r_str, intervals in data.items():
        for lo, hi in intervals:
            if hi < lo:
                raise ValueError(f"Invalid interval [{lo}, {hi}] in run {r_str}")
            total_intervals += 1
            total_lumi_sections += (hi - lo + 1)
    return {
        "certified_runs": len(runs),
        "min_run": runs[0] if runs else None,
        "max_run": runs[-1] if runs else None,
        "total_intervals": total_intervals,
        "total_lumi_sections": total_lumi_sections,
    }


def is_certified(data: dict[str, list[list[int]]], run: int, lumi_section: int) -> bool:
    intervals = data.get(str(run), [])
    return any(lo <= lumi_section <= hi for lo, hi in intervals)


def main():
    p = argparse.ArgumentParser(description="CERN CMS Golden JSON Luminosity Validator")
    p.add_argument("json_file", help="Path to CMS Golden JSON file")
    p.add_argument("--check-run", type=int, help="Run number to check")
    p.add_argument("--check-ls", type=int, help="Lumi section to check")
    args = p.parse_args()

    raw = Path(args.json_file).read_bytes()
    data = json.loads(raw.decode("utf-8"))
    summary = analyze_golden_json(data)
    summary["bytes"] = len(raw)
    summary["sha256"] = hashlib.sha256(raw).hexdigest()
    if args.check_run is not None and args.check_ls is not None:
        summary["query"] = {
            "run": args.check_run,
            "lumi_section": args.check_ls,
            "certified": is_certified(data, args.check_run, args.check_ls),
        }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
