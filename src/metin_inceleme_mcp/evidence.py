"""Kaynak örneklerini ve sözcük örtüşmesine dayalı inceleme adaylarını hazırlar."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from .metin import FUNCTION_WORDS, REFERENCE_HEADING, WORD, analyze, clean_text, fold


@dataclass
class Passage:
    start: int
    words: tuple[str, ...]
    terms: frozenset[str]
    text: str


def excerpt(text):
    text = " ".join(text.split())
    return text if len(text) <= 440 else text[:439] + "…"


def passages(text, language):
    marks = list(WORD.finditer(text))
    stop = set(FUNCTION_WORDS.get(language, FUNCTION_WORDS["tr"] + FUNCTION_WORDS["en"]))
    result, start = [], 0
    for i, mark in enumerate(marks):
        count = i - start + 1
        following = text[mark.end():marks[i + 1].start()] if i + 1 < len(marks) else "\n"
        if count < 8 or (count < 48 and not any(ch in following for ch in ".!?\n")):
            continue
        words = tuple(fold(m[0], language) for m in marks[start:i + 1])
        terms = frozenset(w for w in words if len(w) >= 3 and w not in stop and any(c.isalpha() for c in w))
        if len(terms) >= 4:
            result.append(Passage(start + 1, words, terms, excerpt(text[marks[start].start():mark.end()])))
        start = i + 1
    return result


def review_pairs(document_units, reference, language):
    refs = passages(reference, language)
    postings = defaultdict(list)
    for i, unit in enumerate(refs):
        for term in unit.terms:
            postings[term].append(i)
    ranked = []
    for unit in document_units:
        rare = sorted((len(postings[w]), w) for w in unit.terms if 0 < len(postings.get(w, ())) <= 64)
        votes = Counter(i for _, w in rare[:6] for i in postings[w])
        best = None
        for i in sorted(votes, key=lambda n: (-votes[n], n))[:12]:
            other = refs[i]
            if unit.words == other.words:
                continue
            shared = unit.terms & other.terms
            if len(shared) < 4:
                continue
            overlap = len(shared) / len(unit.terms | other.terms)
            if overlap >= .45 and (best is None or overlap > best[0]):
                best = overlap, i, sorted(shared)
        if best:
            ranked.append((best[0], unit, refs[best[1]], best[2]))
    chosen, seen = [], set()
    for overlap, a, b, shared in sorted(ranked, key=lambda v: (-v[0], v[1].start, v[2].start)):
        if b.start in seen:
            continue
        chosen.append({"document_word": a.start, "source_word": b.start, "document_excerpt": a.text,
                       "source_excerpt": b.text, "term_jaccard": round(overlap, 3),
                       "shared_terms": [w[:64] for w in shared[:12]]})
        seen.add(b.start)
        if len(chosen) == 3:
            break
    return chosen


def compare(document, sources, language="auto", include_candidates=False):
    result = analyze(document, language, sources)
    sim, lang = result["similarity"], result["language"]
    totals = {k: sim[k] for k in ("words", "matched", "percent", "usable")}
    documents = []
    if include_candidates and sources:
        body = REFERENCE_HEADING.split(clean_text(document), maxsplit=1)[0].strip()
        documents = passages(body, lang)
    rows = []
    for source, (_, raw) in zip(sim["sources"], sources, strict=True):
        row = {k: source[k] for k in ("id", "name", "matched", "percent", "usable")}
        text = clean_text(raw)
        positions = list(WORD.finditer(text)) if source["examples"] else []
        examples = []
        for example in source["examples"]:
            start = example["source_word"] - 1
            end = start + min(40, example["length"]) - 1
            examples.append({"document_word": example["word"], "source_word": start + 1,
                             "length_words": example["length"], "document_excerpt": excerpt(example["text"]),
                             "source_excerpt": excerpt(text[positions[start].start():positions[end].end()])})
        row["exact_examples"] = examples
        if include_candidates:
            row["review_candidates"] = review_pairs(documents, text, lang) if documents and source["usable"] else []
        rows.append(row)
    writing = result["writing"]
    if writing["highlights"]:
        flagged = (part for part in result["ai_passages"] if part["ai"])
        writing["highlights"] = [
            {**span, "excerpt": excerpt(part["text"])} if i < 12 else span
            for i, (span, part) in enumerate(zip(writing["highlights"], flagged, strict=True))
        ]
    return {"language": lang, "writing": writing, "similarity": {**totals, "sources": rows}}
