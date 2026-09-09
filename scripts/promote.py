"""Promote reviewed candidates into the curated dictionary.
Usage: python scripts/promote.py --client acme --terms "Dana Reyes" "Success Profile" [--as people|orgs|terms]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CLIENTS, load_json, save_json, today  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    ap.add_argument("--terms", nargs="+", required=True)
    ap.add_argument("--as", dest="bucket", default="terms", choices=["people", "orgs", "terms"])
    a = ap.parse_args()
    dp = CLIENTS / a.client / "dictionary.json"
    d = load_json(dp, {"client": a.client, "people": [], "orgs": [], "terms": [], "aliases": {}})
    for t in a.terms:
        if t not in d[a.bucket]:
            d[a.bucket].append(t)
    d["updated"] = today()
    save_json(dp, d)
    cp = CLIENTS / a.client / "dictionary-candidates.json"
    c = load_json(cp, {"client": a.client, "candidates": []})
    lower = {t.lower() for t in a.terms}
    c["candidates"] = [x for x in c["candidates"] if x["term"].lower() not in lower]
    save_json(cp, c)
    print(f"Promoted {len(a.terms)} term(s) into {a.client}/{a.bucket}")


if __name__ == "__main__":
    main()
