"""One GitHub Issue per action item (owners in MY_NAMES by default; --all for everyone).

Usage: python scripts/create_issues.py --call calls/<dir> [--all]
Env: GITHUB_TOKEN (Actions default token is fine with issues: write), GITHUB_REPOSITORY, MY_NAMES (comma-separated names that count as "me").
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from common import env, load_json  # noqa: E402

ME = {s.strip().lower() for s in env("MY_NAMES", "").split(",") if s.strip()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--call", required=True)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    call = Path(a.call)
    meta = load_json(call / "meta.json", {}) or {}
    actions = load_json(call / "actions.json", []) or []
    repo = env("GITHUB_REPOSITORY", required=True)
    tok = env("GITHUB_TOKEN", required=True)
    h = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    ref = env("GITHUB_SHA", "main")
    link = f"https://github.com/{repo}/blob/{ref}/{call.as_posix()}/summary.md"
    made = 0
    for act in actions:
        owner = (act.get("owner") or "Unassigned").strip()
        if not a.all and owner.lower() not in ME:
            continue
        labels = [f"client:{meta.get('client', 'unknown')}", "call-action"]
        if act.get("priority") == "high":
            labels.append("priority:high")
        body = f"**Owner:** {owner}\n**Due:** {act.get('due') or 'unspecified'}\n**From:** {meta.get('title')} ({meta.get('date')})\n\nSummary: {link}"
        r = requests.post(f"https://api.github.com/repos/{repo}/issues", headers=h,
                          json={"title": act.get("task", "Action"), "body": body, "labels": labels}, timeout=30)
        if r.status_code >= 300:
            print(f"Issue create failed {r.status_code}: {r.text[:200]}")
        else:
            made += 1
    print(f"Created {made} issue(s)")


if __name__ == "__main__":
    main()
