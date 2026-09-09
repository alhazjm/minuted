"""LLM summary (OpenAI default, Anthropic optional; see llm.py) -> summary.md, actions.json.

Reads transcript-named.md when identify.py has produced it, else the lettered transcript.md.
It NEVER renames a speaker and NEVER writes to a transcript: on 19 Aug 2026 that behaviour
swapped two speakers wholesale and destroyed the lettered original, taking a transcript whose
diarisation was 95.8 percent correct down to 44.4 percent. Naming lives in identify.py, where
it is done by the vendor against the audio clusters and recorded with an explicit mapping.

Usage: python scripts/summarise.py --call calls/2026-08-19-acme-walkthrough
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import llm  # noqa: E402
from common import PROMPTS, load_dictionary, load_json, save_json, total_usd  # noqa: E402

REQUIRED = {"format", "tl_dr", "actions", "new_terms"}


def normalise(d: dict) -> dict:
    """Speaker naming is no longer this script's job; drop any stray field the model emits."""
    d.pop("speaker_map", None)
    return d


def summarise(call: Path) -> dict:
    meta = load_json(call / "meta.json", {}) or {}
    client_slug = meta.get("client", "personal")
    named = call / "transcript-named.md"
    src = named if named.exists() else (call / "transcript.md")
    transcript = src.read_text(encoding="utf-8")
    dictionary = load_dictionary(client_slug)
    system = (PROMPTS / "summarise.md").read_text(encoding="utf-8")
    user = (
        f"CLIENT: {client_slug}\nMEETING: {meta.get('title') or ''} ({meta.get('date') or ''})\n\n"
        f"DICTIONARY:\n{json.dumps(dictionary, ensure_ascii=False)}\n\nTRANSCRIPT:\n{transcript}"
    )
    data = None
    for attempt in range(2):
        try:
            retry = "" if attempt == 0 else "\n\nRespond only with valid JSON matching the schema exactly."
            data, usage, llm_cost = llm.complete(system, user + retry)
            data = normalise(data)
            if REQUIRED.issubset(data):
                break
            data = None
        except (json.JSONDecodeError, ValueError, TypeError):
            data = None
    if data is None:
        raise SystemExit("LLM returned malformed JSON twice; failing loudly.")

    save_json(call / "actions.json", data.get("actions") or [])
    (call / "summary.md").write_text(render_summary(meta, data), encoding="utf-8")

    meta.setdefault("cost", {})["llm_usd"] = llm_cost
    meta["llm"] = {"provider": llm.provider(), "model": llm.model()}
    meta["cost"]["total_usd"] = total_usd(meta["cost"])
    meta.pop("speaker_map", None)   # legacy: naming lived here before identify.py existed
    meta["summarised_from"] = src.name
    meta["new_terms"] = data.get("new_terms") or []
    meta["format"] = data.get("format")
    meta["next_meeting"] = data.get("next_meeting") or ""
    meta["llm_usage"] = usage
    save_json(call / "meta.json", meta)
    return data


def render_summary(meta: dict, d: dict) -> str:
    """Format-aware: full -> all sections; light -> summary + actions (+ non-empty extras); notes -> summary + key points."""
    fmt = d.get("format") or "full"
    L = [f"# {meta.get('title') or 'Meeting'} - {meta.get('client', '')} - {meta.get('date', '')}", ""]
    if d.get("speaker_map"):
        L += ["**Speakers:** " + ", ".join(f"{k} = {v}" for k, v in d["speaker_map"].items()), ""]
    L += ["## Summary", d.get("tl_dr", ""), ""]

    def section(title, items):
        if items:
            L.extend([f"## {title}"] + [f"- {x}" for x in items] + [""])

    if fmt == "notes":
        section("Key points", d.get("key_points"))
    if fmt == "full":
        section("Decisions", d.get("decisions") or ["(none recorded)"])
    else:
        section("Decisions", d.get("decisions"))
    section("Pending confirmation", d.get("pending"))
    section("Risks", d.get("risks"))

    acts = d.get("actions") or []
    L.append("## Actions")
    if acts:
        L.append("| Owner | Action | Due | Priority |")
        L.append("|---|---|---|---|")
        for a in acts:
            due = a.get("due") or ""
            if a.get("due_assumed"):
                due += " (assumed)"
            pr = "high" if a.get("priority") == "high" else "normal"
            L.append(f"| {a.get('owner', 'Unassigned')} | {a.get('task', '')} | {due} | {pr} |")
    else:
        L.append("- (none)")
    L.append("")
    section("Open questions", d.get("open_questions"))
    if d.get("next_meeting"):
        L += ["## Next meeting", d["next_meeting"], ""]
    if d.get("new_terms"):
        L += ["## New terms (dictionary candidates)", ", ".join(d["new_terms"]), ""]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--call", required=True)
    a = ap.parse_args()
    summarise(Path(a.call))
    print("Summarised", a.call)
