"""Post-fit evaluation of a new Turkish source and controlled mixed-authorship documents."""

import argparse
import json
import statistics
from pathlib import Path

from train_detector import (HeldOut, clean_text, digest, general, legacy_model, long_papers,
                            news, older_abstracts, qualifying_sentences, report_scores, select_reports,
                            sentence_probabilities, summarize, write_json)
from metin_inceleme_mcp.metin import REFERENCE_HEADING
from turkish_data import extra_training, independent_sources, synthetic


def excerpt(row):
    body = REFERENCE_HEADING.split(clean_text(row.text), maxsplit=1)[0]
    result, count = [], 0
    for sentence in qualifying_sentences(body):
        # A complete prose sentence keeps its provenance when independently re-tokenized.
        if sentence.text[-1] not in ".!?" or sentence.words > 90:
            continue
        result.append(sentence.text)
        count += sentence.words
        if count >= 195:
            break
    return "\n\n".join(result)


def mixed_control(rows, lang, model, previous):
    parts = [[r for r in rows if r.label == label] for label in (0, 1)]
    for group in parts:
        group.sort(key=lambda r: digest("mix-v3:" + r.group))
    results = {"previous": [], "candidate": []}
    for idx, pair in enumerate(zip(*parts)):
        passages = [(excerpt(r), r.label) for r in pair]
        if idx % 2:
            passages.reverse()
        whole = "\n\n".join(text for text, _ in passages)
        labels, expected = [], []
        for text, label in passages:
            for sent in qualifying_sentences(text):
                labels.append(label)
                expected.append(sent.text)
        sentences = list(qualifying_sentences(whole))
        if [s.text for s in sentences] != expected:
            continue
        total = sum(s.words for s in sentences)
        ai = sum(s.words for s, label in zip(sentences, labels) if label)
        if total < 300 or not .40 <= ai / total <= .60:
            continue
        for name, version, params in (("previous", previous["active_versions"][lang], previous["languages"][lang]),
                                      ("candidate", 3, model)):
            detected = sum(s.words for s, score in sentence_probabilities(sentences, lang, version, params)
                           if score >= params.get("threshold", .5))
            results[name].append((100 * ai / total, 100 * detected / total))
        if len(results["candidate"]) == 20:
            break
    return {name: {"n": len(r), "mean_true_percent": statistics.mean(x for x, _ in r),
                   "mean_flagged_percent": statistics.mean(y for _, y in r),
                   "mean_absolute_error_points": statistics.mean(abs(x-y) for x, y in r),
                   "numeric_alerts": sum(y >= 20 for _, y in r)}
            for name, r in results.items() if r}


def main(root, out, download, initial_tr=False):
    previous = legacy_model()
    guard = HeldOut("tr")
    guard.add(general(root, "tr") + list(news(root, "tr", "train")) + list(news(root, "tr", "val"))
              + list(news(root, "tr", "test")) + older_abstracts(root, "tr", "dev"))
    if not initial_tr:
        guard.add(extra_training(root, download) + list(synthetic(root, "val", download)))
    human, _ = select_reports(older_abstracts(root, "tr", "test"), guard, 80)
    guard.add(human)
    generated, _ = select_reports(list(synthetic(root, "diagnostic", download)), guard, 20)
    audit = {}
    for lang in ("tr", "en"):
        weights = json.loads((out / (lang + "-weights.json")).read_text(encoding="utf-8"))
        if lang == "tr":
            models = {"candidate": (3, weights), "previous": (previous["active_versions"][lang], previous["languages"][lang])}
            audit["turkish_ood"] = summarize(report_scores(generated, lang, models), weights["threshold"])["all"]
            mixed = human + generated
            if not initial_tr:
                guard.add(generated)
                fresh, _ = select_reports(list(synthetic(root, "test", download))
                                          + list(independent_sources(root, download)), guard, 80)
                audit["turkish_fresh"] = summarize(report_scores(fresh, lang, models), weights["threshold"])
                mixed = [r for r in fresh if r.source in {"bilkent_essays", "bilge_stories"}]
        else:
            mixed = list(long_papers(root))
        audit["mixed_" + lang] = mixed_control(mixed, lang, weights, previous)
    write_json(out / "stress.json", audit)
    print(json.dumps(audit))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--download", action="store_true")
    cli.add_argument("--initial-tr", action="store_true")
    args = cli.parse_args()
    main(args.data, args.out, args.download, args.initial_tr)
