"""Shared helpers: config, dictionary merge, paths, cost log."""
from __future__ import annotations

import json
import os
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """Load ROOT/.env into os.environ for local runs (does not override vars already set).
    No-op in Actions (no .env there; secrets arrive as env). Tolerates spaces around '=' and quoted values."""
    p = ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_dotenv()
CLIENTS = ROOT / "clients"
CALLS = ROOT / "calls"
PROMPTS = ROOT / "prompts"

# AssemblyAI keyterms budget (words, not entries) — see README §Limits.
KEYTERM_WORD_CAP = 1000


def env(name: str, default: str | None = None, required: bool = False) -> str:
    v = os.environ.get(name, default)
    if required and not v:
        raise SystemExit(f"Missing required env var: {name}")
    return v or ""


def load_json(p: Path, default=None):
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def save_json(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "call"


def call_dir(day: str, client: str, title: str | None = None) -> Path:
    name = f"{day}-{client}" + (f"-{slugify(title)}" if title else "")
    return CALLS / name


def load_dictionary(client: str) -> dict:
    """Merge clients/_base + clients/<client>. Returns dict with people/orgs/terms/aliases lists."""
    base = load_json(CLIENTS / "_base" / "dictionary.json", {}) or {}
    mine = load_json(CLIENTS / client / "dictionary.json", {}) or {}
    merged = {"people": [], "orgs": [], "terms": [], "aliases": {}}
    for src in (mine, base):  # client first, base last — matters for truncation order
        for k in ("people", "orgs", "terms"):
            for t in src.get(k, []) or []:
                if t and t not in merged[k]:
                    merged[k].append(t)
        merged["aliases"].update(src.get("aliases", {}) or {})
    return merged


def keyterms_list(merged: dict) -> tuple[list[str], bool]:
    """Flatten to one list, client-first order preserved; cap by total word count.
    Returns (terms, truncated)."""
    ordered = merged["people"] + merged["orgs"] + merged["terms"]
    out, words, truncated = [], 0, False
    for t in ordered:
        w = len(t.split())
        if words + w > KEYTERM_WORD_CAP:
            truncated = True
            break
        out.append(t)
        words += w
    return out, truncated


def apply_aliases(text: str, aliases: dict) -> str:
    for wrong, right in (aliases or {}).items():
        text = re.sub(rf"\b{re.escape(wrong)}\b", right, text)
    return text


def today() -> str:
    return date.today().isoformat()


def total_usd(cost: dict) -> float:
    """Sum every *_usd line except the total itself. Shared by summarise.py and identify.py so
    whichever step runs last leaves cost.total_usd correct (identify.py is a manual step and
    often runs after the summary)."""
    return round(sum(v for k, v in (cost or {}).items() if k.endswith("_usd") and k != "total_usd"), 4)


# --- speaker naming (added 21 Aug 2026 after the 19 Aug misattribution) ---------------
_SPK_RE = re.compile(r"^\*\*Speaker ([A-Z])\*\*", re.M)


def render_named(lettered_md: str, mapping: dict) -> str:
    """Derive a named copy of a lettered transcript. PURE: never mutates, never writes.
    Unmapped letters deliberately keep 'Speaker X' rather than being guessed at."""
    return _SPK_RE.sub(lambda m: f"**{mapping.get(m.group(1)) or 'Speaker ' + m.group(1)}**", lettered_md)


def load_roster(client: str) -> list[dict]:
    """clients/<slug>/roster.json -> [{"name", "company", "description"}] for AssemblyAI
    Speaker Identification. These strings are sent to AssemblyAI and retained with the
    transcript, so keep descriptions ROLE-based, never personal."""
    return (load_json(CLIENTS / client / "roster.json", {}) or {}).get("speakers", [])


def load_context(client: str) -> str:
    """clients/<slug>/context.md -> the `prompt` field: 20-50 words of plain sentences
    describing what the audio IS. Not instructions; those are ignored."""
    p = CLIENTS / client / "context.md"
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


def load_corrections(call: Path) -> list[dict]:
    """calls/<dir>/corrections.json -> [{"at": "hh:mm:ss", "speaker": "Name", ...}].
    Human overrides applied on top of the machine mapping. They exist because naming
    cannot fix a clustering error: if one cluster holds two people, every turn in it
    gets the same name, and only a person who was in the room can split them."""
    return (load_json(call / "corrections.json", {}) or {}).get("corrections", [])


def apply_corrections(named_md: str, corrections: list[dict]) -> tuple[str, int]:
    """Override the speaker on specific timestamps. Returns (markdown, applied_count).
    A correction whose timestamp is not found is reported by the caller, never silently
    dropped — a stale correction file is a bug, not a no-op."""
    # Keyed on (timestamp, current speaker): timestamps are not unique — two people can start
    # speaking in the same second — so a bare timestamp key silently overwrites the wrong turn.
    # Requiring `was` to match makes each correction assert what it is replacing.
    by_key = {(c["at"], c.get("was")): c["speaker"] for c in corrections}
    loose = {c["at"]: c["speaker"] for c in corrections if not c.get("was")}
    applied = 0

    def sub(m):
        nonlocal applied
        cur, ts = m.group(1), m.group(2)
        new = by_key.get((ts, cur), loose.get(ts))
        if new:
            applied += 1
            return f"**{new}** ({ts}):"
        return m.group(0)

    out = re.sub(r"^\*\*(.+?)\*\* \((\d\d:\d\d:\d\d)\):", sub, named_md, flags=re.M)
    return out, applied
