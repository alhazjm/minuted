"""Submit an AssemblyAI transcription (diarised, dictionary keyterms), poll, write transcript.md + meta.json.

Usage (Action):  python scripts/transcribe.py --upload-url <url> --client acme --title "..." --date 2026-08-19 --speakers 3
Usage (local):   python scripts/transcribe.py --file sample.m4a --client acme --title "test"
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from common import (CALLS, ROOT, apply_aliases, call_dir, env, keyterms_list,  # noqa: E402
                    load_dictionary, load_json, save_json, today)

API = "https://api.assemblyai.com/v2"
POLL_S = 15
MAX_WAIT_S = 25 * 60

# Diarization method. "experimental" is the pricing page's "Diarization, async — experimental
# (+0.065/h, better for high speaker count or difficult audio)". No docs page names the request
# field; it is SpeakerOptions.long_file_diarization_method in the official SDKs, and the API
# accepts it (probed 30 Aug 2026 — README §Experimental diarisation has the measured result).
DIARIZATION_METHODS = ("standard", "experimental")


def aai_rate(diarization: str = "standard") -> float:
    """USD per audio hour: U-3.5 Pro 0.21 + diarization (0.02 standard / 0.065 experimental)
    + keyterms 0.05. Speaker Identification (+0.02/h) is logged by identify.py when it runs."""
    return round(0.21 + (0.065 if diarization == "experimental" else 0.02) + 0.05, 4)


def hdr() -> dict:
    return {"Authorization": env("ASSEMBLYAI_API_KEY", required=True)}  # raw key, no "Bearer"


UPLOAD_CHUNK = 5 * 1024 * 1024
UPLOAD_ATTEMPTS = 4


def _chunks(path: Path, size: int, label: str):
    """Yield the file in chunks and report progress. Streaming a large body as one object
    is what dropped a 411 MB upload with an SSL EOF after 25 minutes on 21 Aug 2026."""
    total = path.stat().st_size
    sent = 0
    last = -1
    with open(path, "rb") as f:
        while True:
            b = f.read(size)
            if not b:
                break
            sent += len(b)
            pct = sent * 100 // total
            if pct >= last + 5:
                last = pct
                print(f"  {label} {pct:3d}%  ({sent / 1e6:.0f}/{total / 1e6:.0f} MB)", flush=True)
            yield b


def upload(path: Path) -> str:
    """Upload with chunked streaming and retries. AssemblyAI accepts up to 2.2 GB here, but a
    single-shot POST of a few hundred MB is fragile on a home connection; retry the whole
    upload rather than hoping. (AssemblyAI has no resumable/multipart upload endpoint.)"""
    size_mb = path.stat().st_size / 1e6
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        try:
            print(f"Uploading {path.name} ({size_mb:.0f} MB), attempt {attempt}/{UPLOAD_ATTEMPTS}", flush=True)
            r = requests.post(
                f"{API}/upload",
                headers={**hdr(), "Content-Type": "application/octet-stream"},
                data=_chunks(path, UPLOAD_CHUNK, "upload"),
                timeout=(30, 1800),   # (connect, read) — a big body needs a long read timeout
            )
            if r.status_code >= 400:  # 422 on empty body is plain text, not JSON
                raise SystemExit(f"AssemblyAI upload failed {r.status_code}: {r.text[:300]}")
            return r.json()["upload_url"]
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError,
                requests.exceptions.Timeout, requests.exceptions.ChunkedEncodingError) as e:
            if attempt == UPLOAD_ATTEMPTS:
                raise SystemExit(
                    f"Upload failed after {UPLOAD_ATTEMPTS} attempts: {type(e).__name__}: {e}\n"
                    "The connection dropped mid-upload. Either retry on a steadier link, or shrink\n"
                    "the file first: AssemblyAI converts everything to 16 kHz mono internally, so\n"
                    f'  ffmpeg -i "{path}" -ac 1 -ar 16000 -c:a flac out.flac\n'
                    "loses nothing the model would have used and is typically 10x smaller."
                ) from e
            wait = 5 * 2 ** (attempt - 1)
            print(f"  {type(e).__name__} — retrying in {wait}s", flush=True)
            time.sleep(wait)
    raise SystemExit("unreachable")


def submit(upload_url: str, keyterms: list[str], smin: int | None, smax: int | None,
           *, language: str = "en", start_ms: int | None = None, end_ms: int | None = None,
           diarization: str = "standard") -> str:
    body = {
        "audio_url": upload_url,
        "speaker_labels": True,
        "language_code": language,   # mutually exclusive with language_detection; pinning avoids
                                     # accent-driven misdetection on accented English
        # LIST form is required (singular `speech_model` 400s). universal-3-5-pro supports keyterms_prompt.
        "speech_models": ["universal-3-5-pro"],
    }
    # max_speakers_expected is a STRICT CAP, not a hint. Set it too low and the extra people are
    # silently merged into existing labels with nothing in the response to say so. On 19 Aug 2026
    # speakers_default 3 became min 2 / max 4 in a four-voice room and merged 17 of one person's
    # turns into another's cluster. When the head-count is unknown, OMIT this: an over-split is
    # visible and repairable, a silent merge is neither.
    opts = {k: v for k, v in (("min_speakers_expected", smin), ("max_speakers_expected", smax)) if v}
    if not opts:
        print("WARNING: no speaker count supplied; speaker range omitted (AssemblyAI default applies)")
    if diarization == "experimental":
        opts["long_file_diarization_method"] = "experimental"
    if opts:
        body["speaker_options"] = opts
    if start_ms is not None:
        body["audio_start_from"] = start_ms
    if end_ms is not None:
        body["audio_end_at"] = end_ms
    if keyterms:
        body["keyterms_prompt"] = keyterms  # <=1000 phrases on U-3.5 Pro, <=6 words each; each word counts
    r = requests.post(f"{API}/transcript", json=body, headers=hdr(), timeout=60)
    if r.status_code >= 400:
        raise SystemExit(f"AssemblyAI submit failed {r.status_code}: {r.text[:500]}")
    return r.json()["id"]


def speaker_range(speakers: int | None, smin: int | None, smax: int | None,
                  cfg: dict) -> tuple[int | None, int | None]:
    """Resolve (min, max) for speaker_options: explicit --min/--max-speakers, else --speakers,
    else the client's range in clients/index.json.

    --speakers N is a head-count, and it becomes the cap exactly as given. It used to be sent as
    min=N, max=N+1, which is the padding docs/speakers.md measures as the most damaging setting
    (a junk cluster of backchannels), and it raised the floor to N as well, so the phone, which
    sends the client's speakers_max, turned a 1..2 client into 2..3. The floor now stays at the
    client's speakers_min when that is lower."""
    if smin is not None or smax is not None:
        return smin, smax
    cmin, cmax = cfg.get("speakers_min"), cfg.get("speakers_max")
    if speakers:
        return (min(cmin, speakers) if cmin else speakers), speakers
    return cmin, cmax   # deliberately NO literal fallback: a wrong guess is worse than none (see submit()).


def poll(tid: str) -> dict:
    t0 = time.time()
    while True:
        r = requests.get(f"{API}/transcript/{tid}", headers=hdr(), timeout=60)
        r.raise_for_status()
        j = r.json()
        st = j.get("status")
        if st == "completed":
            return j
        if st == "error":
            raise SystemExit(f"AssemblyAI error: {j.get('error')}")
        if time.time() - t0 > MAX_WAIT_S:
            raise SystemExit("AssemblyAI polling timed out")
        time.sleep(POLL_S)


def fmt_ts(ms: int) -> str:
    s = ms // 1000
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def render(j: dict, aliases: dict) -> str:
    lines = []
    for u in j.get("utterances") or []:
        text = apply_aliases(u["text"], aliases)
        lines.append(f"**Speaker {u['speaker']}** ({fmt_ts(u['start'])}): {text}\n")
    if not lines:  # no diarization returned; fall back to plain text
        lines.append(apply_aliases(j.get("text", ""), aliases))
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--upload-url")
    ap.add_argument("--client", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--date", default=today())
    ap.add_argument("--speakers", type=int, default=None, help="head-count for this call: max=N exactly, min=the client's speakers_min if lower")
    ap.add_argument("--min-speakers", type=int, default=None)
    ap.add_argument("--max-speakers", type=int, default=None)
    ap.add_argument("--language", default="en")
    ap.add_argument("--diarization", choices=DIARIZATION_METHODS, default=None,
                    help="standard (default) or experimental; blank = clients/index.json 'diarization' for the client")
    ap.add_argument("--audio-start-ms", type=int, default=None)
    ap.add_argument("--audio-end-ms", type=int, default=None)
    ap.add_argument("--assemblyai-id", default=None, help="Skip submit; just poll/fetch an existing id")
    a = ap.parse_args()

    merged = load_dictionary(a.client)
    keyterms, truncated = keyterms_list(merged)
    idx = load_json(CALLS.parent / "clients" / "index.json", []) or []
    cfg = next((c for c in idx if c.get("slug") == a.client), {}) or {}
    smin, smax = speaker_range(a.speakers, a.min_speakers, a.max_speakers, cfg)
    diarization = a.diarization or cfg.get("diarization") or "standard"
    if diarization not in DIARIZATION_METHODS:
        raise SystemExit(f"clients/index.json: unknown diarization '{diarization}' for '{a.client}'; "
                         f"use one of {DIARIZATION_METHODS}")

    out = call_dir(a.date, a.client, a.title)
    meta_p = out / "meta.json"
    existing = load_json(meta_p, {}) or {}

    url = existing.get("upload_url")
    url_at = existing.get("upload_url_at")
    if a.assemblyai_id:
        tid = a.assemblyai_id
        diarization = existing.get("diarization_method") or diarization   # describe the job we fetch, not today's flag
    elif existing.get("assemblyai_id") and not a.file:
        print(f"Existing run found ({existing['assemblyai_id']}); reusing.")
        tid = existing["assemblyai_id"]
        diarization = existing.get("diarization_method") or diarization
    else:
        if a.upload_url:
            url, url_at = a.upload_url, datetime.now(timezone.utc).isoformat(timespec="seconds")
        elif not url and a.file:
            url, url_at = upload(Path(a.file)), datetime.now(timezone.utc).isoformat(timespec="seconds")
        if not url:
            raise SystemExit("Nothing to transcribe: pass --file, --upload-url, or --assemblyai-id (all were empty). "
                             "In the Action this means the dispatch/workflow inputs did not carry upload_url or assemblyai_id.")
        if url and url == existing.get("upload_url") and not a.upload_url:
            print(f"Reusing stored upload_url (AssemblyAI begins deleting uploads at 24h; "
                  f"stored {existing.get('upload_url_at', 'unknown')})")
        tid = submit(url, keyterms, smin, smax, language=a.language,
                     start_ms=a.audio_start_ms, end_ms=a.audio_end_ms, diarization=diarization)
        print(f"Submitted AssemblyAI job {tid} with {len(keyterms)} keyterms (truncated={truncated}), "
              f"diarization={diarization}")

    j = poll(tid)
    # The transcript object echoes speaker_options; trust the echo over our own bookkeeping.
    echoed = (j.get("speaker_options") or {}).get("long_file_diarization_method")
    if echoed in DIARIZATION_METHODS:
        diarization = echoed
    out.mkdir(parents=True, exist_ok=True)
    (out / "transcript.md").write_text(render(j, merged["aliases"]), encoding="utf-8")
    dur_s = j.get("audio_duration") or 0
    rate = aai_rate(diarization)   # 0.28/h standard, 0.325/h experimental (verified Aug 2026; README §Costs)
    aai_cost = round((dur_s / 3600) * rate, 4)
    save_json(meta_p, {
        **existing,
        "client": a.client, "title": a.title, "date": a.date,
        "assemblyai_id": tid, "duration_s": dur_s,
        "language": j.get("language_code"),
        "speech_model_used": j.get("speech_model_used"),
        "speaker_options": {"min_speakers_expected": smin, "max_speakers_expected": smax},
        "diarization_method": diarization, "assemblyai_rate_per_h": rate,
        "speakers_expected": None,   # legacy single-integer field; speaker_options is authoritative
        "language_code": a.language,
        "audio_window_ms": [a.audio_start_ms, a.audio_end_ms],
        "upload_url": url, "upload_url_at": url_at,
        "keyterms_count": len(keyterms), "keyterms_truncated": truncated,
        "cost": {**(existing.get("cost") or {}), "assemblyai_usd": aai_cost},
    })
    print(f"Wrote {out}")
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:  # hand the call dir to later workflow steps directly; no log-scraping
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"call_dir={out.relative_to(ROOT).as_posix()}\n")


if __name__ == "__main__":
    main()
