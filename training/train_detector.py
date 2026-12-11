"""Fit one language; calibrate the production 20% alert on validation documents."""

import argparse
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from data import digest, edited_abstracts, general, long_papers, news, older_abstracts, raid, verify_inputs
from turkish_data import extra_training, synthetic
from metin_inceleme_mcp.metin import (
    DOCUMENT_MAX, PROSE_MIN, REFERENCE_HEADING, WORD, clean_text, fold, fragment_probability,
    legacy_model, lexical_terms, prose, qualifying_sentences, sentence_probabilities, style_features,
)


def normalized(text, lang):
    return [fold(w, lang) for w in WORD.findall(prose(text))]


class HeldOut:
    """Index every eighth training 16-gram, query every candidate 16-gram."""
    def __init__(self, language):
        self.lang = language
        self.groups = set()
        self.docs = set()
        self.ngrams = set()

    def grams(self, words, step):
        for i in range(0, len(words) - 15, step):
            yield hashlib.blake2b(" ".join(words[i:i + 16]).encode(), digest_size=8).digest()

    def add(self, rows):
        for row in rows:
            self.groups.add(row.group)
            words = normalized(row.text, self.lang)
            self.docs.add(digest(" ".join(words)))
            self.ngrams.update(self.grams(words, 8))

    def contains(self, row):
        if row.group in self.groups:
            return True
        words = normalized(row.text, self.lang)
        return digest(" ".join(words)) in self.docs or any(h in self.ngrams for h in self.grams(words, 1))


def selected_training(rows):
    # Use at most one variant per title and class, with equal sampling caps on the two labels.
    caps = {"general": 850, "news": 1000, "raid_abstracts": 850,
            "synthetic_tr": 850, "dergipark_pre2021": 850}
    distinct, conflicts = {}, set()
    for row in rows:
        key = digest(prose(row.text).casefold())
        if key in distinct and distinct[key].label != row.label:
            conflicts.add(key)
        distinct.setdefault(key, row)
    selected, counts, seen = [], Counter(), set()
    for key in sorted(distinct):
        row = distinct[key]
        group = (row.group, row.label)
        if key in conflicts or group in seen or counts[row.source, row.label] >= caps.get(row.source, 220):
            continue
        if len(WORD.findall(row.text)) < 50:
            continue
        seen.add(group)
        counts[row.source, row.label] += 1
        selected.append(row)
    return selected


def training_windows(text):
    body = prose(text)
    offsets = [m.start() for m in WORD.finditer(body)] + [len(body)]
    n = len(offsets) - 1
    if n < 50:
        return []
    width = min(100, n)
    parts = min(3, max(1, n // width))
    starts = {round(i * (n - width) / max(1, parts - 1)) for i in range(parts)}
    return [body[offsets[a]:offsets[a + width]] for a in sorted(starts)]


def fit(rows, lang):
    fragments, labels, sample_weights = [], [], []
    counts = Counter((r.source, r.label) for r in rows)
    for row in rows:
        windows = training_windows(row.text)
        if windows:
            fragments.extend(windows)
            labels.extend([row.label] * len(windows))
            sample_weights.extend([1 / (len(windows) * counts[row.source, row.label])] * len(windows))
    weights = np.array(sample_weights) * len(rows) / sum(sample_weights)
    vectorizer = TfidfVectorizer(analyzer=lambda t: lexical_terms(t, lang), min_df=5, max_features=12000,
                                 sublinear_tf=True, norm="l2")
    lex = vectorizer.fit_transform(fragments)
    styles = np.asarray([style_features(f, lang, 2) for f in fragments])
    scaler = StandardScaler().fit(styles, sample_weight=weights)
    matrix = hstack((csr_matrix(.22 * scaler.transform(styles)), lex * 3), format="csr")
    classifier = LogisticRegression(C=1, solver="liblinear", max_iter=300, random_state=71)
    classifier.fit(matrix, labels, sample_weight=weights)
    if classifier.n_iter_[0] >= classifier.max_iter:
        raise RuntimeError("Classifier did not converge")
    coef = classifier.coef_[0]
    n = styles.shape[1]
    model = {"mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
             "coef": (.22 * coef[:n]).tolist(), "intercept": float(classifier.intercept_[0]),
             "lexicon": {term: [round(float(vectorizer.idf_[i]), 8), round(float(3 * coef[n+i]), 8)]
                         for i, term in enumerate(vectorizer.get_feature_names_out())}}
    for i in np.linspace(0, len(fragments) - 1, 12, dtype=int):
        prediction = fragment_probability(fragments[i], lang, 3, model)
        assert abs(prediction - classifier.predict_proba(matrix[i])[0, 1]) < 1e-6
    return model, {"documents": len(rows), "windows": len(labels), "terms": len(model["lexicon"]),
                   "by_source_label": {f"{k[0]}/{k[1]}": v for k, v in sorted(counts.items())}}


def eligible(row):
    text = clean_text(row.text)
    words = len(WORD.findall(text))
    if not PROSE_MIN <= words <= DOCUMENT_MAX:
        return False
    body = REFERENCE_HEADING.split(text, maxsplit=1)[0].strip()
    return sum(s.words for s in qualifying_sentences(body)) >= PROSE_MIN


def select_reports(rows, guard, limit):
    groups = defaultdict(list)
    for row in rows:
        groups[row.group].append(row)
    selected, counted, seen = [], Counter(), set()
    reasons = Counter()
    for group in sorted(groups, key=lambda k: digest("v3-report:" + k)):
        members = sorted(groups[group], key=lambda r: digest(r.text))
        source = members[0].source
        paired = source.startswith("raid_") or source == "claude_edits"
        chosen = {}
        for row in members:
            if row.label in chosen or counted[source, row.label] >= limit or not eligible(row):
                continue
            chosen[row.label] = row
        if not chosen or paired and len(chosen) != 2:
            reasons["ineligible_or_cap_groups"] += 1
            continue
        if any(guard.contains(row) for row in chosen.values()):
            reasons["overlap_groups"] += 1
            continue
        fingerprints = {digest(prose(r.text).casefold()) for r in chosen.values()}
        if fingerprints & seen or len(fingerprints) < len(chosen):
            continue
        selected.extend(chosen.values())
        seen.update(fingerprints)
        for row in chosen.values():
            counted[row.source, row.label] += 1
    return selected, dict(reasons)


def report_scores(documents, lang, models):
    output = []
    for row in documents:
        text = REFERENCE_HEADING.split(clean_text(row.text), maxsplit=1)[0].strip()
        sentences = list(qualifying_sentences(text))
        total = sum(s.words for s in sentences)
        assert total >= PROSE_MIN
        scores = {}
        for name, (version, model) in models.items():
            ranked = sorted(((p, s.words) for s, p in sentence_probabilities(sentences, lang, version, model)),
                            reverse=True)
            # At a given threshold, a numeric alert is equivalent to reaching >=20% of words.
            length = 0
            for probability, count in ranked:
                length += count
                if length * 5 >= total:
                    break
            scores[name] = (probability, ranked[0][0])
        output.append((row.source, row.label, scores))
    return output


def metrics(rows, key, threshold):
    counts = {label: Counter() for label in ("human", "ai", "edited")}
    for _, label, results in rows:
        numeric, maximum = results[key]
        band = "numeric" if numeric >= threshold else "low" if maximum >= threshold else "zero"
        counts[("human", "ai", "edited")[label]][band] += 1
    result = {key: {b: n[b] for b in ("numeric", "low", "zero")} | {"n": sum(n.values())} for key, n in counts.items()}
    h, a = result["human"], result["ai"]
    result["fpr"] = h["numeric"] / h["n"] if h["n"] else None
    result["recall"] = a["numeric"] / a["n"] if a["n"] else None
    result["balanced_accuracy"] = ((1 - result["fpr"] + result["recall"]) / 2
                                   if h["n"] and a["n"] else None)
    return result


def calibrate(rows):
    # Choose exclusively on validation. Guard both overall FPR and substantial per-source human subsets.
    groups = {source: [r for r in rows if r[0] == source] for source in {r[0] for r in rows}}
    pool = [n / 100 for n in range(10, 100)] + [.995, .999, 1.0]
    feasible = []
    for cutoff in pool:
        m = metrics(rows, "candidate", cutoff)
        by_source = [metrics(rs, "candidate", cutoff) for rs in groups.values()]
        if m["fpr"] <= .05 and all(v["human"]["n"] < 15 or v["fpr"] <= .10 for v in by_source):
            feasible.append((m["balanced_accuracy"], m["recall"], -abs(cutoff - .5), cutoff))
    return max(feasible)[-1]


def summarize(scores, cutoff):
    sources = sorted({s for s, _, _ in scores})
    return {name: {key: metrics(subset, key, t) for key, t in (("previous", .5), ("candidate", cutoff))}
            for name, subset in [("all", scores)] + [(s, [r for r in scores if r[0] == s]) for s in sources]}


def write_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def run(root, out, lang, download=False, initial_tr=False):
    started = time.monotonic()
    old = legacy_model()
    news_train = list(news(root, lang, "train"))
    base = general(root, lang) + news_train
    extra_validation = []
    if lang == "tr" and not initial_tr:
        base.extend(extra_training(root, download))
        extra_validation = list(synthetic(root, "val", download))
    pairs = raid(root) if lang == "en" else defaultdict(list)
    train = selected_training(base + pairs["train"])
    guard = HeldOut(lang)
    # The historical baseline also saw the complete original training corpora.
    guard.add(base + pairs["train"])
    print(f"{lang}: {len(train)} training documents", flush=True)
    model, train_counts = fit(train, lang)
    out.mkdir(exist_ok=True, parents=True)
    models = {"previous": (old["active_versions"][lang], old["languages"][lang]), "candidate": (3, model)}
    validation, val_excluded = select_reports(list(news(root, lang, "val")) + pairs["val"] + extra_validation
                                               + older_abstracts(root, lang, "dev"), guard, 55)
    print(f"{lang}: calibrating on {len(validation)} eligible documents", flush=True)
    val_scores = report_scores(validation, lang, models)
    cutoff = calibrate(val_scores)
    model["threshold"] = cutoff
    write_json(out / (lang + "-weights.json"), model)
    guard.add(validation)
    tests = list(news(root, lang, "test")) + pairs["test"] + older_abstracts(root, lang, "test")
    tests.extend(long_papers(root) if lang == "en" else edited_abstracts(root))
    holdout, test_excluded = select_reports(tests, guard, 80)
    print(f"{lang}: cutoff fixed at {cutoff}; scoring {len(holdout)} held-out documents", flush=True)
    audit = {"training": train_counts, "threshold": cutoff, "validation": summarize(val_scores, cutoff),
             "test": summarize(report_scores(holdout, lang, models), cutoff),
             "excluded_groups": {"validation": val_excluded, "test": test_excluded},
             "split_sha256": {k: digest("\n".join(sorted(digest(prose(r.text)) for r in rows)))
                              for k, rows in (("training", train), ("validation", validation), ("test", holdout))}}
    write_json(out / (lang + "-evaluation.json"), audit)
    print(lang, "completed in", round(time.monotonic()-started), "seconds", audit["test"]["all"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--language", required=True, choices=["tr", "en"])
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--initial-tr", action="store_true", help="Reproduce the exploratory Turkish fit")
    args = parser.parse_args()
    verify_inputs(args.data, args.download)
    with threadpool_limits(limits=1):
        run(args.data, args.out, args.language, args.download, args.initial_tr)
