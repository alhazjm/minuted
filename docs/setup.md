# Setup (once, ≈30 minutes)

Placeholders used throughout: `<OWNER>` = your GitHub username, `<REPO>` = the name you give your private copy, `<PAT>` = the fine-grained token you create in step 4.

## 1. Create your repo — PRIVATE

Make a **private copy, not a fork**. A fork of a public repository is public, and GitHub will not let you change that, so a fork's first run would publish your meeting. Two ways to get a private copy, named whatever you like:

- If the repo page shows a green **Use this template** button: tap it → *Create a new repository* → Visibility **Private**.
- Otherwise, create an empty private repo `<REPO>` on GitHub and push a clone into it:

```
git clone https://github.com/alhazjm/minuted.git <REPO> && cd <REPO>
git remote set-url origin https://github.com/<OWNER>/<REPO>.git
git push -u origin main
```

`calls/` will hold real names and real conversations; this is non-negotiable. As a backstop the workflow stops before transcribing when it sees that the repository is public. Enable Actions (Settings → Actions → Allow all actions).

## 2. AssemblyAI account

Create one, copy the API key, and in the dashboard **turn off use-for-training under Data Controls** — the default is opt-in (after PII redaction), and these are private conversations. Note: async transcripts auto-delete from AssemblyAI after 30 days; your repo is the durable record. New accounts get USD 50 free credit (~178 recorded hours at this pipeline's rate).

## 3. Repo secrets

Settings → Secrets and variables → Actions → **Secrets**:

| Secret | Value |
|---|---|
| `ASSEMBLYAI_API_KEY` | from step 2 |
| `OPENAI_API_KEY` | default LLM provider |
| `ANTHROPIC_API_KEY` | only if you switch providers |
| `RESEND_API_KEY` | from step 5 |
| `NOTIFY_TO` | your inbox |
| `NOTIFY_FROM` | a sender on a domain verified in Resend; until then `onboarding@resend.dev` (which can only send to your own Resend account email) |

## 4. Fine-grained PAT for the phone

Settings → Developer settings → Fine-grained tokens:

- Repository access: **only `<REPO>`**
- Permissions: **Contents: Read and write** (required for `repository_dispatch`) + Metadata: Read
- Expiry: 90 days — put the rotation date in your calendar

This token lives inside the Shortcut on your phone, which is exactly why it must be scoped to this single repo. If the phone is lost: rotate this PAT and the AssemblyAI key, and the Shortcut simply stops working. Nothing else is exposed.

## 5. Resend

Free tier (3,000 emails/month, 100/day) is far more than enough. Verify your sending domain (add the DNS records Resend gives you) so `NOTIFY_FROM` can be `calls@yourdomain`.

## 6. Repo variables (optional)

Settings → Secrets and variables → Actions → **Variables**:

| Variable | Purpose |
|---|---|
| `CALL_TZ` | IANA zone used to date calls whose payload has no `date` (default `UTC` — set yours). Runners are UTC; without this, a 3 am local recording files under yesterday. |
| `LLM_PROVIDER` / `LLM_MODEL` | see *LLM provider* below |
| `MY_NAMES` | Comma-separated names that count as "you" in action items (e.g. `Alex,Alex Chen`). One GitHub Issue is created per action owned by these names; other people's actions need `--all`. Unset = no issues. |

## 7. Clients

`clients/index.json` is the list your phone fetches. One entry per client:

```json
[
  { "slug": "acme", "name": "Acme Corp", "speakers_min": 3, "speakers_max": 5 },
  { "slug": "personal", "name": "Personal / misc", "speakers_min": 1, "speakers_max": 2 }
]
```

A fully worked example client (dictionary with aliases, roster) lives in `tests/fixtures/clients/acme/` — copy it as a starting point. Per client, create `clients/<slug>/dictionary.json` (see [dictionaries.md](dictionaries.md)) and optionally `clients/<slug>/roster.json` (the people who attend that client's meetings — used for speaker naming, see [speakers.md](speakers.md)). `clients/_base/dictionary.json` holds vocabulary shared across all clients.

**Set `speakers_max` to the real head-count of a typical meeting.** It is the most dangerous parameter in the pipeline — see [speakers.md](speakers.md) for the measurements behind that sentence.

## 8. LLM provider

Default is OpenAI (`LLM_PROVIDER=openai`) on a cost-tier model — a summary costs well under a cent per call. Switch with `LLM_PROVIDER=anthropic` or pin a specific model with `LLM_MODEL=...` (repo *variables*, not secrets). Both providers are asked for strict JSON against the same schema and fall back to prompt-only JSON if the schema is rejected. `meta.json` records provider, model, and cost per run. `python scripts/llm.py --list` prints the model ids your key can see.

## 9. Local dev

```
cp .env.example .env      # fill keys; no quotes, no spaces around =
pip install requests openai anthropic resend pytest
pytest -q                 # offline, network mocked
```

CLI mode mirrors the Action step for step:

```
python scripts/transcribe.py --file sample.m4a --client acme
python scripts/summarise.py --call calls/<dir>
```

## 10. Manual / re-run

Actions → process-call → **Run workflow** re-runs with an existing `assemblyai_id` (re-summarise without paying for re-transcription) or a fresh `upload_url`. The `diarization` box (`standard` | `experimental`) overrides the client default for one run.

## Acceptance checklist

1. Share a 10-minute test memo → within ~10 min: a commit under `calls/`, an email, ≥1 Issue.
2. Add a fake term to a client dictionary, say it in a test recording → transcribed correctly.
3. Say a term absent from all dictionaries → it appears in that client's `dictionary-candidates.json`.
4. `meta.json` shows `cost.total_usd`.

## Failure behaviour

Any step failure sends an error email linking to the run (fail loudly — no silent drops). Duplicate dispatches are concurrency-guarded by client+date, and a call dir that already has an `assemblyai_id` in `meta.json` is reused rather than re-submitted. Malformed JSON from the LLM: one retry, then hard fail.

## Data & retention

- **Tell people you are recording.** Say so before you start, say where it goes (next line), and get their agreement. Whether a given meeting may be recorded at all is yours to check: the law where you are, your employer's policy, the client's contract or NDA.
- Where a meeting travels: the audio goes to AssemblyAI; the full transcript goes to your LLM provider to be summarised, and is attached to the summary email, which passes through Resend on its way to `NOTIFY_TO`. The repo is the only place it is kept on purpose.
- The repo stays private, always. Prune `calls/` older than 12 months unless flagged keep.
- Audio never enters git (`.gitignore` blocks it; the design never brings it near the repo anyway).
- AssemblyAI: opt out of training (step 2); async transcripts delete after 30 days on their side.
- Client-facing artifacts (minutes) are **exported** into a client's own repo by copying `summary.md`; the raw transcript is never part of what a client receives.
