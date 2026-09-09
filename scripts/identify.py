"""Name the speakers in an existing AssemblyAI transcript, from voices the model already
clustered, using a per-client roster. Writes transcript-named.md; never touches transcript.md.

This replaces the LLM name-guessing that used to live in summarise.py. On 19 Aug 2026 that
guess swapped two speakers wholesale: diarisation was 95.8 percent correct and the shipped
transcript scored 44.4 percent, because the naming layer renamed two perfectly pure clusters.

Usage:
    python scripts/identify.py --call calls/2026-08-19-acme-19-08-2026-f2f
    python scripts/identify.py --call <dir> --effort medium
    python scripts/identify.py --call <dir> --dry-run
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from common import (apply_corrections, env, load_corrections, load_json,  # noqa: E402
                    load_roster, render_named, save_json, total_usd)

SPEAKER_ID_USD_PER_H = 0.02   # "Speaker Identification | +$0.02/hr" (pricing page, Aug 2026); flat, no effort premium listed

GATEWAY = "https://llm-gateway.assemblyai.com/v1/understanding"
TIMEOUT_S = 300


def build_request(roster: list[dict], effort: str) -> dict:
    speakers = []
    for s in roster:
        e = {"name": s["name"]}
        if s.get("company"):
            e["company"] = s["company"]
        if s.get("description"):
            e["description"] = s["description"]
        speakers.append(e)
    si = {"speaker_type": "name", "speakers": speakers}
    if effort and effort != "low":
        si["effort"] = effort
    return {"speech_understanding": {"request": {"speaker_identification": si}}}



def _snap_to_roster(mapping: dict, roster: list[dict]) -> dict:
    """AssemblyAI sometimes returns a disambiguated variant of a roster name (e.g.
    'Alex Chen - 1'). Snap each value back to the exact roster spelling so the
    transcript, the minutes and any scoring all use one form. Unrecognised values
    are left exactly as returned rather than guessed at."""
    names = [s["name"] for s in roster]
    out = {}
    for letter, val in mapping.items():
        hit = next((n for n in names if val == n), None)
        if hit is None:
            base = re.sub(r"\s*[-–]\s*\d+\s*$", "", str(val)).strip()
            hit = next((n for n in names if base == n), None)
        out[letter] = hit or val
    return out


def _drop_letter_names(mapping: dict) -> dict:
    """On 30 Aug 2026 the gateway answered {"A": "A"} with status success for a transcript it
    could not name (an experimental-diarisation run). A bare letter is not a name; keeping it
    would render '**A**' as if it were a person. Drop such entries so the letters stay letters
    and an all-junk answer fails loudly below."""
    return {k: v for k, v in mapping.items() if not re.fullmatch(r"[A-Z]", str(v).strip())}


def identify(call: Path, effort: str, dry_run: bool) -> dict:
    meta = load_json(call / "meta.json", {}) or {}
    tid = meta.get("assemblyai_id")
    if not tid:
        raise SystemExit(f"No assemblyai_id in {call}/meta.json")
    client = meta.get("client", "personal")
    roster = load_roster(client)
    if not roster:
        raise SystemExit(
            f"No roster for client '{client}'. Create clients/{client}/roster.json with a "
            f"'speakers' list. AssemblyAI cannot synthesize names from nothing."
        )

    body = {"transcript_id": tid, **build_request(roster, effort)}
    print(f"transcript {tid} | client {client} | {len(roster)} speakers | effort {effort}")
    for s in roster:
        print(f"  - {s['name']} ({s.get('company', '')})")
    if dry_run:
        print("\n--dry-run: request body below, nothing sent.\n")
        print(json.dumps(body, indent=2, ensure_ascii=False))
        return {}

    t0 = time.time()
    r = requests.post(GATEWAY, json=body, timeout=TIMEOUT_S,
                      headers={"Authorization": env("ASSEMBLYAI_API_KEY", required=True),
                               "Content-Type": "application/json"})
    if r.status_code >= 400:
        raise SystemExit(f"Speaker identification failed {r.status_code}: {r.text[:800]}")
    data = r.json()

    su = (data.get("speech_understanding") or {}).get("response") or {}
    si = su.get("speaker_identification") or {}
    mapping = _drop_letter_names(_snap_to_roster(si.get("mapping") or {}, roster))
    status = si.get("status", "unknown")
    if not mapping:
        raise SystemExit(f"No usable mapping returned (status={status}). Raw: {json.dumps(si)[:600]}")

    lettered = (call / "transcript.md").read_text(encoding="utf-8")
    named = render_named(lettered, mapping)
    corrections = load_corrections(call)
    n_corr = 0
    if corrections:
        named, n_corr = apply_corrections(named, corrections)
        if n_corr != len(corrections):
            print(f"  WARNING: {len(corrections) - n_corr} correction(s) matched no timestamp — stale file?")
        print(f"  applied {n_corr} human correction(s) from corrections.json")
    (call / "transcript-named.md").write_text(named, encoding="utf-8")

    unmapped = sorted(set(_letters(lettered)) - set(mapping))
    cost = meta.setdefault("cost", {})
    cost["speaker_id_usd"] = round((meta.get("duration_s") or 0) / 3600 * SPEAKER_ID_USD_PER_H, 4)
    cost["total_usd"] = total_usd(cost)
    meta["speaker_identification"] = {
        "mapping": mapping, "status": status, "effort": effort,
        "roster": [s["name"] for s in roster], "unmapped_letters": unmapped,
        "human_corrections": n_corr,
        "elapsed_s": round(time.time() - t0, 1),
    }
    save_json(call / "meta.json", meta)

    print(f"\nstatus: {status}  ({round(time.time() - t0, 1)}s)")
    for k in sorted(mapping):
        print(f"  {k} -> {mapping[k]}")
    if unmapped:
        print(f"  UNMAPPED (kept as letters): {', '.join(unmapped)}")
    print(f"\nwrote {call / 'transcript-named.md'} (transcript.md untouched)")
    return mapping


def _letters(md: str) -> list[str]:
    import re
    return re.findall(r"^\*\*Speaker ([A-Z])\*\*", md, re.M)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--call", required=True)
    ap.add_argument("--effort", default="medium", choices=["low", "medium"],
                    help="medium is documented for meetings in a conference room; costs more")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    identify(Path(a.call), a.effort, a.dry_run)


if __name__ == "__main__":
    main()
