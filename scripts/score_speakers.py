"""Score a machine transcript's speaker labels against a human-corrected one.

Reports two separate numbers, because they have different causes and different fixes:

  NAMING accuracy   - are the labels the right people? Fixed in identify.py / the roster.
  CLUSTERING ceiling - best possible score if every cluster were renamed optimally.
                       Fixed only by re-transcribing with a better speaker_options range.

Both files are '**Name** (hh:mm:ss): text' blocks. Two alignment modes:

  --align index (default)  same transcript, same segmentation: utterance i vs utterance i.
                           Refuses to score different utterance counts.
  --align text             different runs of the SAME AUDIO (a re-transcription): words are
                           aligned by text with difflib, and every score is word-weighted.
                           Segmentation-independent, so a re-run can be scored against a truth
                           file that was hand-corrected from a different run. Unmatched words
                           (transcription differences) are reported and excluded.

Usage:
    python scripts/score_speakers.py --pred calls/<dir>/transcript.md --truth <corrected.md>
    python scripts/score_speakers.py --pred ... --truth ... --alias "Sam Lee=Sam"
    python scripts/score_speakers.py --pred <re-run>/transcript.md --truth <corrected.md> --align text
"""
from __future__ import annotations

import argparse
import difflib
import re
from collections import Counter, defaultdict
from pathlib import Path

LINE = re.compile(r"^\*\*(.+?)\*\* \((\d\d:\d\d:\d\d)\): (.*)$", re.M)


def parse(p: Path) -> list[tuple[str, str, str]]:
    return [(m.group(1).strip(), m.group(2), m.group(3).strip()) for m in LINE.finditer(p.read_text(encoding="utf-8"))]


def norm(name: str, aliases: dict) -> str:
    n = re.sub(r"\s*\(.*?\)\s*$", "", name).strip()   # drop trailing "(probable; ...)" notes
    return aliases.get(n, n)


_WORD = re.compile(r"[a-z0-9']+")


def _words(utts: list[tuple[str, str, str]], aliases: dict) -> list[tuple[str, str]]:
    """(normalised word, label) for every word, in order."""
    out = []
    for name, _, text in utts:
        lab = norm(name, aliases)
        out.extend((w, lab) for w in _WORD.findall(text.lower()))
    return out


def align_text(P, T, aliases: dict) -> tuple[list[tuple[str, str]], int, int]:
    """Word-level (pred_label, truth_label) pairs for words that match by text, via difflib.
    Returns (pairs, n_pred_words, n_truth_words)."""
    pw, tw = _words(P, aliases), _words(T, aliases)
    sm = difflib.SequenceMatcher(a=[w for w, _ in pw], b=[w for w, _ in tw], autojunk=False)
    pairs = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            pairs.extend((pw[i1 + k][1], tw[j1 + k][1]) for k in range(i2 - i1))
    return pairs, len(pw), len(tw)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--alias", action="append", default=[], help='e.g. --alias "Sam Lee=Sam" (repeatable)')
    ap.add_argument("--align", choices=["index", "text"], default="index",
                    help="index: same segmentation (default). text: a re-run of the same audio, word-weighted")
    a = ap.parse_args()
    aliases = dict(x.split("=", 1) for x in a.alias)

    P, T = parse(Path(a.pred)), parse(Path(a.truth))
    print(f"pred  {a.pred}: {len(P)} utterances")
    print(f"truth {a.truth}: {len(T)} utterances")

    if a.align == "text":
        pairs, npw, ntw = align_text(P, T, aliases)
        unit = "words"
        print(f"aligned by text: {len(pairs)} of {ntw} truth words matched ({len(pairs) / max(ntw, 1) * 100:.1f}%); "
              f"pred has {npw} words. Unmatched words are transcription differences and are excluded.")
        drift = 0
    else:
        if len(P) != len(T):
            print("\n!! different utterance counts — these are not the same transcript. Aborting."
                  "\n   (a re-run of the same audio can be scored with --align text)")
            raise SystemExit(2)
        drift = sum(1 for (_, _, tp), (_, _, tt) in zip(P, T) if tp[:60] != tt[:60])
        if drift:
            print(f"!! {drift} utterances differ in text; alignment may be wrong. Check before trusting the score.")
        pairs = [(norm(sp, aliases), norm(st, aliases)) for (sp, _, _), (st, _, _) in zip(P, T)]
        unit = "utterances"

    n = len(pairs)
    correct = sum(1 for sp, st in pairs if sp == st)
    print(f"\nNAMING accuracy      {correct}/{n} = {correct / n * 100:.1f}%   ({unit})")

    by_cluster: dict[str, Counter] = defaultdict(Counter)
    for sp, st in pairs:
        by_cluster[sp][st] += 1
    pure = sum(c.most_common(1)[0][1] for c in by_cluster.values())
    print(f"CLUSTERING ceiling   {pure}/{n} = {pure / n * 100:.1f}%   (if every label were renamed optimally)")

    # Coverage (inverse purity): purity alone is monotonically rewarded by over-splitting, so a run
    # that invents a spare cluster can score well on purity while being useless to name. Coverage
    # catches that: for each TRUE speaker, the largest share of them sitting in any one label.
    by_truth: dict[str, Counter] = defaultdict(Counter)
    for sp, st in pairs:
        by_truth[st][sp] += 1
    cov = sum(c.most_common(1)[0][1] for c in by_truth.values())
    print(f"COVERAGE             {cov}/{n} = {cov / n * 100:.1f}%   (how concentrated each real person is)")
    if len(by_cluster) > len(by_truth):
        print(f"  !! {len(by_cluster)} labels for {len(by_truth)} people — one label cannot be named correctly.")

    if a.align == "index" and drift == 0 and len(P) == len(T):
        print(
            "\n  NOTE: identical segmentation and text. If this truth file was made by hand-editing"
            "\n  THIS run's labels, the score measures editing effort, not accuracy, and cannot be"
            "\n  compared against a different run. Score a re-run only against an independent truth."
        )

    print("\nper label:")
    for label in sorted(by_cluster, key=lambda k: -sum(by_cluster[k].values())):
        c = by_cluster[label]
        best, n = c.most_common(1)[0]
        tot = sum(c.values())
        extra = ", ".join(f"{k} {v}" for k, v in c.most_common()[1:])
        print(f"  {label:<28} -> {best:<20} {n}/{tot} ({n / tot * 100:.1f}% pure)" + (f"   also: {extra}" if extra else ""))


if __name__ == "__main__":
    main()
