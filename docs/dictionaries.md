# Dictionaries — the per-client vocabulary loop

This is the feature no hosted tool offered when this pipeline was built: vocabulary scoped **per client**, improved through a **human-reviewed queue**. Two files per client, two different jobs:

- `clients/<slug>/dictionary.json` — the **curated truth**.
  - `people` / `orgs` / `terms` are sent to AssemblyAI as keyterms BEFORE transcription. They bias recognition toward these spellings (probabilistic).
  - `aliases` are applied AFTER transcription: `"MIA": "Mia"` rewrites every whole-word `MIA` to `Mia` (deterministic).
  - For a name that matters, do both: the correct form in `people`, every observed mis-hearing in `aliases`.
- `clients/<slug>/dictionary-candidates.json` — the **review queue**. Every run appends terms the model saw that are not in the dictionary. Transcription never reads it; it exists only for you to review. Deleting entries or emptying it is always safe.

## Review = one command; it edits both files for you

```
python scripts/review.py --client <slug>
```

It walks the queue one term at a time. For each, type:

| Key | Meaning |
|---|---|
| `p` | promote as a term |
| `p people` / `p orgs` | promote into that section |
| `a Mia` | this was a mis-hearing of "Mia": adds the alias and ensures "Mia" is in `people` |
| `d` | delete — junk |
| `s` | skip — keep in queue |
| `q` | quit, saving decisions so far |

Then commit and push `clients/` — the next run reads the dictionary at submit time, so it takes effect immediately.

## Merge rules

Client dictionary first, `_base` last; flattened into AssemblyAI's `keyterms_prompt`; capped by total word count (`KEYTERM_WORD_CAP` in `scripts/common.py`, default 1,000 words — client terms survive truncation, base terms drop first; truncation is flagged as `keyterms_truncated: true` in `meta.json`).

**Never auto-promote.** A wrong keyterm actively degrades transcription — it biases the recogniser toward a spelling that shouldn't exist. That is why the queue exists and why a human presses `p`. `scripts/promote.py` remains for scripted bulk promotion when you know what you're doing.

## API limits baked in

AssemblyAI `keyterms_prompt`: ≤ 1,000 phrases, ≤ 6 words each.
