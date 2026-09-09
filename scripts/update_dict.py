"""Append new_terms (from meta.json, set by summarise.py) to clients/<client>/dictionary-candidates.json.
Never auto-promotes. Usage: python scripts/update_dict.py --call calls/<dir>
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CLIENTS, load_dictionary, load_json, save_json, today  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--call", required=True)
    a = ap.parse_args()
    call = Path(a.call)
    meta = load_json(call / "meta.json", {}) or {}
    client = meta.get("client")
    if not client:
        raise SystemExit("meta.json has no client")
    known = set()
    d = load_dictionary(client)
    for k in ("people", "orgs", "terms"):
        known.update(x.lower() for x in d[k])
    known.update(x.lower() for x in d["aliases"].values())
    p = CLIENTS / client / "dictionary-candidates.json"
    cand = load_json(p, {"client": client, "candidates": []}) or {"client": client, "candidates": []}
    have = {c["term"].lower() for c in cand["candidates"]}
    added = 0
    for t in meta.get("new_terms") or []:
        t = (t or "").strip()
        if not t or t.lower() in known or t.lower() in have:
            continue
        cand["candidates"].append({"term": t, "first_seen": meta.get("date") or today(), "call": call.name})
        have.add(t.lower()); added += 1
    save_json(p, cand)
    print(f"{added} candidate term(s) added for {client}")


if __name__ == "__main__":
    main()
