# Speaker attribution — read this before trusting a transcript

Everything in this page was measured on a real 80-minute, four-person, single-phone room recording, scored word-by-word against a hand-corrected transcript. Names below are anonymised; the numbers are real.

## The layers, and which file to trust

- `transcript.md` — the machine record. Speakers are **letters** (A, B, C…), and nothing ever rewrites this file.
- `transcript-named.md` — derived by `scripts/identify.py`, which asks AssemblyAI's Speaker Identification to map letters to the people in `clients/<slug>/roster.json`. The summariser reads the named file when it exists, uses the labels exactly as given, and never renames anyone. An ambiguous speaker keeps its letter — the pipeline never guesses.
- `corrections.json` — human overrides (below), applied on top and surviving re-runs.

**Naming is not part of the one-tap run.** The Action stops at letters: the transcript it commits and emails says Speaker A, B, C, and the summary is written from those letters. `identify.py` is a command you run yourself, from a checkout with your keys in `.env`, for a client that has a `roster.json` (+USD 0.02 per recorded hour). To have the summary use the names, run `python scripts/summarise.py --call calls/<dir>` again afterwards and commit the folder; that rewrites `summary.md` and `actions.json`, and sends no second email and opens no Issues. The commands are under *Human corrections* below.

`roster.json` lists only people who can actually be HEARD in the recording — a silent attendee invites a cluster to be assigned to them. Descriptions stay role-based (they are sent to the vendor and retained with the transcript):

```json
{"speakers": [
  {"name": "Dana Reyes", "company": "Acme Corp",
   "description": "Leads the engagement. Arrives partway through, at about fourteen minutes, and is NOT in the room before that."}
]}
```

An earlier version worked the other way: an LLM read the finished transcript, guessed which letter was which person, and rewrote `transcript.md` in place. Measured on the reference recording:

| | Naming accuracy | Clustering ceiling |
|---|---|---|
| LLM guessing names, rewriting the transcript | 44.4% | 95.8% |
| `identify.py` on the same transcript, no re-transcription | **95.8%** | 95.8% |

Diarisation had been 95.8% correct all along. The guessing layer swapped two entirely-pure clusters and corrupted half the transcript. Re-naming an existing transcript with `identify.py` costs ~USD 0.03 and needs no audio.

## Setting the speaker range

`speakers_min` / `speakers_max` per client in `clients/index.json`. A `speakers` number sent with a call is that call's head-count (the Shortcut sends the client's `speakers_max`; the *Run workflow* form has a box for it): it is used as the upper cap exactly as given, never padded, and the lower bound stays at the client's `speakers_min`.

- **`speakers_max` is the dangerous parameter.** Set it to the exact head-count when you know the roster. Pad the lower bound if you pad anything; never the upper. Measured: widening max from 4 to 5 on a four-person recording produced a fifth cluster filled with 77 sub-second backchannels ("Yeah", "Okay", "Mm-hmm") — 15.6% of utterances, 1.5% of words — and dropped coverage from 95.8% to 75.4%, while fixing 1 of the 17 turns it was meant to fix.
- **It is also a strict cap in the other direction.** More voices than the cap are *silently* merged into existing labels — nothing in the response says so. Pass a real head-count, or pass nothing: an over-split is visible, a silent merge is not. There is deliberately no default fallback.
- On turns of 8+ words, runs with different ranges are indistinguishable — widening doesn't damage content, it manufactures junk clusters out of interjections.

## Human corrections

Naming cannot fix a clustering error: if one cluster holds two people, every turn in it gets the same name. On the reference recording, that happened for one attendee's turns before a second attendee arrived mid-meeting — 124 of the 127 misattributed words, all in one predictable place. The fix is a person who was in the room, not a re-run (a re-run costs money, resets any hand corrections, and — measured — didn't help).

Put overrides in `calls/<dir>/corrections.json` rather than editing the transcript by hand, so they are recorded, reviewable, and survive a re-run of `identify.py`:

```json
{
  "corrections": [
    {"at": "00:02:05", "speaker": "Dana", "was": "Sam",
     "reason": "before Sam arrived at 00:14:14"}
  ]
}
```

`was` is required in practice: timestamps are **not** unique (two people can start speaking in the same second), so a bare timestamp key can overwrite the wrong turn. Matching on `(at, was)` makes each correction assert what it replaces; a correction that matches nothing is reported as stale rather than silently ignored. On the reference recording, 17 corrections took attribution from 95.8% to 100%.

Re-name an existing transcript without re-transcribing:

```
python scripts/identify.py --call calls/<dir> --effort medium   # --dry-run to check the roster first
python scripts/score_speakers.py --pred calls/<dir>/transcript-named.md --truth <corrected.md>
```

## Experimental diarisation (off by default)

AssemblyAI sells a second diarisation tier ("experimental", +0.065/h, pitched at high speaker counts / difficult audio). It is wired in — `--diarization experimental`, the workflow's `diarization` input, or `"diarization": "experimental"` on a client — and it measured **worse** on the reference recording: 95.8% of words in the right cluster vs 98.6% for standard, with the errors scattered across all four clusters instead of concentrated in one correctable place. Speaker Identification also misbehaved on its output. Standard's errors were 18 corrections; experimental's were everywhere. The default stays `standard`; the flag exists for a recording the standard tier visibly mangles — and `score_speakers.py` is how you check whether it helped before trusting it.

## Measuring speaker accuracy honestly

`scripts/score_speakers.py` reports naming accuracy, clustering ceiling and coverage together, and warns when the truth file shares segmentation with the run being scored (scoring a run against its own hand-corrected copy measures editing effort, not accuracy — the incumbent wins by construction). A nearest-timestamp matcher has a ceiling below 100% on a differently-segmented run — a known-perfect labelling scored 91.3% that way — so most of an apparent gap between two runs can be segmentation artifact. If you compare runs: weight by words or seconds (`--align text`), report purity **and** coverage, and publish the instrument's ceiling by scoring a known-perfect labelling through the same pipeline. Treat a point or two of difference as noise.

## Also baked in

- `language_code` and `language_detection` are mutually exclusive (400 if both). Language is pinned to `en`; pass `--language` for anything else.
- AssemblyAI's `speakers_expected` and `speaker_options` are mutually exclusive — the pipeline sends a min/max range.
- **Do not re-run to "improve" a transcript that has already been hand-corrected.** The corrected file is the record; any re-run must be corrected again before it can even be compared.
