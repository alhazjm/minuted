"""Interactive review of dictionary candidates. One command; it moves each term where it belongs and clears the queue.

    python scripts/review.py --client acme

For each candidate you type ONE of:
  p           promote as-is into terms
  p people    promote as-is into people   (also: p orgs)
  a Correct   this is a mis-hearing of "Correct" -> add alias candidate->Correct AND make sure Correct is in the dictionary
  d           delete (junk / not needed)
  s           skip for now (stays in the queue)
  q           quit (everything decided so far is saved)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CLIENTS, load_json, save_json, today  # noqa: E402

BUCKETS = ("people", "orgs", "terms")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    a = ap.parse_args()
    dp = CLIENTS / a.client / "dictionary.json"
    cp = CLIENTS / a.client / "dictionary-candidates.json"
    d = load_json(dp, {"client": a.client, "people": [], "orgs": [], "terms": [], "aliases": {}})
    d.setdefault("aliases", {})
    c = load_json(cp, {"client": a.client, "candidates": []})
    queue = list(c.get("candidates") or [])
    if not queue:
        print("No candidates to review.")
        return
    remaining = []
    known = {t.lower() for b in BUCKETS for t in d[b]}
    print(f"{len(queue)} candidate(s) for {a.client}. Commands: p | p people | p orgs | a <Correct> | d | s | q\n")
    for item in queue:
        term = item["term"]
        while True:
            ans = input(f"  {term!r}  (seen {item.get('first_seen','')})  > ").strip()
            if not ans:
                continue
            cmd, _, arg = ans.partition(" ")
            cmd = cmd.lower()
            if cmd == "q":
                remaining.append(item)
                remaining.extend(queue[queue.index(item) + 1:])
                _save(dp, cp, d, remaining, a.client)
                return
            if cmd == "s":
                remaining.append(item); break
            if cmd == "d":
                break
            if cmd == "p":
                bucket = arg.strip().lower() or "terms"
                if bucket not in BUCKETS:
                    print("    bucket must be people | orgs | terms"); continue
                if term.lower() not in known:
                    d[bucket].append(term); known.add(term.lower())
                print(f"    -> promoted to {bucket}")
                break
            if cmd == "a":
                correct = arg.strip()
                if not correct:
                    print("    usage: a <Correct spelling>"); continue
                d["aliases"][term] = correct
                if correct.lower() not in known:
                    b = input(f"    '{correct}' is not in the dictionary yet - add as (people/orgs/terms) [terms]: ").strip().lower() or "terms"
                    if b in BUCKETS:
                        d[b].append(correct); known.add(correct.lower())
                print(f"    -> alias {term} -> {correct}")
                break
            print("    unknown command")
    _save(dp, cp, d, remaining, a.client)


def _save(dp: Path, cp: Path, d: dict, remaining: list, client: str) -> None:
    d["updated"] = today()
    save_json(dp, d)
    save_json(cp, {"client": client, "candidates": remaining})
    print(f"\nSaved. {len(remaining)} left in queue. Commit clients/{client}/ to make it live for the next run.")


if __name__ == "__main__":
    main()
