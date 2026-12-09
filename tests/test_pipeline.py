"""Offline tests: dictionary merge, keyterm cap, transcript render + aliases, summarise contract, candidates, promote."""
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import common  # noqa: E402
import transcribe  # noqa: E402
import summarise  # noqa: E402
import llm  # noqa: E402
import update_dict  # noqa: E402

FIX = ROOT / "tests" / "fixtures"


def test_dictionary_merge_client_first_and_aliases():
    d = common.load_dictionary("acme")
    assert "Dana Reyes" in d["people"] and "Alex" in d["people"]
    assert d["people"].index("Dana Reyes") < d["people"].index("Alex Chen")  # client before base
    assert d["aliases"]["Fabricam"] == "Fabrikam" and d["aliases"]["zero"] == "Xero"


def test_keyterm_cap_truncates_base_last(monkeypatch):
    monkeypatch.setattr(common, "KEYTERM_WORD_CAP", 6)
    terms, truncated = common.keyterms_list({"people": ["A B", "C D"], "orgs": ["E F"], "terms": ["G H"], "aliases": {}})
    assert truncated is True and terms == ["A B", "C D", "E F"]


def test_render_applies_aliases_and_timestamps():
    j = json.loads((FIX / "assemblyai_completed.json").read_text())
    md = transcribe.render(j, common.load_dictionary("acme")["aliases"])
    assert "**Speaker A** (00:00:00):" in md
    assert "Fabrikam" in md and "Xero" in md and "Sam" in md
    assert "Fabricam" not in md and "zero invoicing" not in md


def test_summarise_end_to_end_with_mocked_claude(tmp_path, monkeypatch):
    call = tmp_path / "2026-08-19-acme-test"
    call.mkdir()
    j = json.loads((FIX / "assemblyai_completed.json").read_text())
    (call / "transcript.md").write_text(transcribe.render(j, common.load_dictionary("acme")["aliases"]), encoding="utf-8")
    common.save_json(call / "meta.json", {"client": "acme", "title": "test", "date": "2026-08-19", "cost": {"assemblyai_usd": 0.06}})
    fake = json.loads((FIX / "claude_summary.json").read_text())

    monkeypatch.setattr(llm, "complete", lambda system, user: (dict(fake), {"input_tokens": 1200, "output_tokens": 300}, 0.0033))
    data = summarise.summarise(call)
    assert (call / "summary.md").exists() and (call / "actions.json").exists()
    t = (call / "transcript.md").read_text(encoding="utf-8")
    # The lettered transcript is the audit trail and must survive untouched. This assertion used
    # to be its exact opposite, and it was green while the pipeline destroyed its own record.
    assert "**Speaker A**" in t, "summarise() must never rewrite transcript.md"
    assert "**Dana Reyes**" not in t, "summarise() must never rename a speaker"
    meta = common.load_json(call / "meta.json")
    assert meta["cost"]["llm_usd"] > 0 and meta["cost"]["total_usd"] > meta["cost"]["llm_usd"]
    assert meta["llm"]["provider"] in ("openai", "anthropic")
    assert meta["new_terms"] == ["Sweet Dash", "Green Room", "Cove"]
    assert "speaker_map" not in meta, "naming is identify.py's job, not summarise.py's"
    s = (call / "summary.md").read_text(encoding="utf-8")
    assert "## Decisions" in s and "Send the revised delivery plan" in s and "| high |" in s and "(assumed)" in s and "## Next meeting" in s


def test_summarise_retries_then_fails_loudly(tmp_path, monkeypatch):
    call = tmp_path / "c"; call.mkdir()
    (call / "transcript.md").write_text("**Speaker A** (00:00:00): hi\n", encoding="utf-8")
    common.save_json(call / "meta.json", {"client": "acme"})
    calls = {"n": 0}

    def bad(system, user):
        calls["n"] += 1
        raise ValueError("not json")

    monkeypatch.setattr(llm, "complete", bad)
    with pytest.raises(SystemExit):
        summarise.summarise(call)
    assert calls["n"] == 2  # exactly one retry


def test_update_dict_appends_only_unknown(tmp_path, monkeypatch):
    # isolate CLIENTS to a temp copy of the fixtures so tests do not mutate them
    import shutil
    tmp_clients = tmp_path / "clients"; shutil.copytree(FIX / "clients", tmp_clients)
    monkeypatch.setattr(update_dict, "CLIENTS", tmp_clients)
    monkeypatch.setattr(common, "CLIENTS", tmp_clients)
    call = tmp_path / "2026-08-19-acme-x"; call.mkdir()
    common.save_json(call / "meta.json", {"client": "acme", "date": "2026-08-19", "new_terms": ["Sweet Dash", "Green Room", "Xero", "Dana"]})
    monkeypatch.setattr(sys, "argv", ["update_dict.py", "--call", str(call)])
    update_dict.main()
    c = common.load_json(tmp_clients / "acme" / "dictionary-candidates.json")
    terms = [x["term"] for x in c["candidates"]]
    assert "Green Room" in terms and "Xero" not in terms and "Dana" not in terms
    # "Sweet Dash" is an alias key (maps to SuiteDash) but not a known VALUE-lowercased? SuiteDash is in orgs → alias value known
    assert "Sweet Dash" in terms  # alias KEYS are misspellings; the canonical term is what is known


def test_call_dir_naming():
    assert common.call_dir("2026-08-19", "acme", "Walkthrough @ Cove!").name == "2026-08-19-acme-walkthrough-cove"


def test_render_named_is_pure_and_keeps_unmapped_letters():
    src = "**Speaker A** (00:00:00): hi\n\n**Speaker C** (00:00:05): yes\n"
    out = common.render_named(src, {"A": "Sam Lee"})
    assert "**Sam Lee** (00:00:00)" in out
    assert "**Speaker C** (00:00:05)" in out      # unmapped letters are never guessed at
    assert src == "**Speaker A** (00:00:00): hi\n\n**Speaker C** (00:00:05): yes\n"  # input untouched


def test_summarise_prefers_named_transcript(tmp_path, monkeypatch):
    call = tmp_path / "c"
    call.mkdir()
    (call / "transcript.md").write_text("**Speaker A** (00:00:00): lettered\n", encoding="utf-8")
    (call / "transcript-named.md").write_text("**Sam Lee** (00:00:00): named\n", encoding="utf-8")
    common.save_json(call / "meta.json", {"client": "acme"})
    seen = {}
    fake = json.loads((FIX / "claude_summary.json").read_text())
    fake.pop("speaker_map", None)

    def cap(system, user):
        seen["user"] = user
        return dict(fake), {"input_tokens": 1, "output_tokens": 1}, 0.001

    monkeypatch.setattr(llm, "complete", cap)
    summarise.summarise(call)
    assert "named" in seen["user"] and "lettered" not in seen["user"]
    assert common.load_json(call / "meta.json")["summarised_from"] == "transcript-named.md"


def test_submit_omits_speaker_options_when_count_unknown(monkeypatch):
    seen = {}

    class R:
        status_code = 200

        def json(self):
            return {"id": "x"}

    monkeypatch.setattr(transcribe.requests, "post", lambda url, **kw: (seen.update(kw["json"]), R())[1])
    transcribe.submit("u", [], None, None)
    assert "speaker_options" not in seen        # a silent merge is worse than an over-split
    assert seen["language_code"] == "en" and "language_detection" not in seen
    transcribe.submit("u", [], 4, 5)
    assert seen["speaker_options"] == {"min_speakers_expected": 4, "max_speakers_expected": 5}


def test_snap_to_roster_strips_vendor_disambiguation_suffix():
    import identify
    roster = [{"name": "Alex Chen"}, {"name": "Sam"}]
    out = identify._snap_to_roster({"A": "Alex Chen - 1", "B": "Sam", "C": "Stranger"}, roster)
    assert out == {"A": "Alex Chen", "B": "Sam", "C": "Stranger"}   # unknown names left alone


def test_submit_experimental_diarization_sets_long_file_method(monkeypatch):
    seen = {}

    class R:
        status_code = 200

        def json(self):
            return {"id": "x"}

    monkeypatch.setattr(transcribe.requests, "post", lambda url, **kw: (seen.update(kw["json"]), R())[1])
    transcribe.submit("u", [], None, None, diarization="experimental")
    assert seen["speaker_options"] == {"long_file_diarization_method": "experimental"}   # method without a range
    seen.clear()
    transcribe.submit("u", [], 2, 4, diarization="experimental")
    assert seen["speaker_options"] == {"min_speakers_expected": 2, "max_speakers_expected": 4,
                                       "long_file_diarization_method": "experimental"}
    seen.clear()
    transcribe.submit("u", [], 2, 4)
    assert "long_file_diarization_method" not in seen["speaker_options"]   # standard sends nothing extra


def test_aai_rate_and_total_cost():
    assert transcribe.aai_rate() == 0.28
    assert transcribe.aai_rate("experimental") == 0.325
    cost = {"assemblyai_usd": 0.3758, "llm_usd": 0.0056, "speaker_id_usd": 0.0268, "total_usd": 99}
    assert common.total_usd(cost) == 0.4082   # the stale total is ignored, every *_usd line counts


def test_identify_drops_letter_as_name():
    import identify
    # A letter is not a name: the gateway once answered {"A": "A"} with status success.
    assert identify._drop_letter_names({"A": "A", "B": "Sam", "C": "Sam Lee - 1"}) == {"B": "Sam", "C": "Sam Lee - 1"}
    assert identify._drop_letter_names({"A": "A"}) == {}


def test_speakers_head_count_is_a_cap_and_never_padded():
    acme = {"speakers_min": 3, "speakers_max": 5}
    personal = {"speakers_min": 1, "speakers_max": 2}
    # The phone sends the client's speakers_max as `speakers`. That used to become min=N, max=N+1.
    assert transcribe.speaker_range(5, None, None, acme) == (3, 5)
    assert transcribe.speaker_range(2, None, None, personal) == (1, 2)   # a solo memo is not forced to 2 voices
    assert transcribe.speaker_range(4, None, None, acme) == (3, 4)       # per-call head-count below the client max
    assert transcribe.speaker_range(2, None, None, acme) == (2, 2)       # the floor never sits above the head-count
    assert transcribe.speaker_range(4, None, None, {}) == (4, 4)         # no client range: exact
    assert transcribe.speaker_range(None, None, None, acme) == (3, 5)    # nothing passed: the client range
    assert transcribe.speaker_range(None, None, None, {}) == (None, None)   # still no literal fallback
    assert transcribe.speaker_range(5, 2, 3, acme) == (2, 3)             # explicit --min/--max win
