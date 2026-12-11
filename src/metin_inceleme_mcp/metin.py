"""Metindeki sözcük örtüşmesini ve öğrenilmiş yazım skorunu hesaplar."""

import json
import math
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ACTIVE_VERSIONS = {"tr": 2, "en": 1}
TR_CASE = str.maketrans({"I": "ı", "İ": "i"})
WORD = re.compile(r"[^\W_]+(?:[’'][^\W_]+)*", re.UNICODE)
REFERENCE_HEADING = re.compile(
    r"(?im)^\s*(?:references|bibliography|works cited|kaynakça)"
    r"(?:\s*\([^\n)]{1,55}\))?\s*[:.]?\s*$"
)
FUNCTION_WORDS = {
    "tr": "ve bir bu için ile da de ama ancak böyle çok daha gibi kadar olarak sonra önce her bazı diğer olan olur ise çünkü veya ya hem bile tüm hangi ne nasıl neden aslında göre üzere rağmen bunlar onun ayrıca aynı başka özellikle arasında içinde boyunca sadece yalnız kendi böylece fakat artık yine kadar mi mı mu mü değil şu o".split(),
    "en": "a an the and or but nor so if as at by for from in into of on to with without than that which who whom where when while this these those it its their they them we our you your he she was were is are be been has have had will would can could may might should do does did not no also however although because moreover thus therefore both either each other such some most more less through across under".split(),
}
FUNCTION_WORDS = {lang: tuple(dict.fromkeys(items)) for lang, items in FUNCTION_WORDS.items()}
MIN_WORDS = 50
WINDOW = 100
SHINGLE = 8
SOURCE_COLORS = ("#F8DB93", "#ABE0D6", "#D2C6EF", "#F6C0B4", "#B5D6F1",
                 "#D4E3A6", "#EFC7DF", "#C3DAD7", "#E8CCB0", "#C2CFF1")


def source_color(number):
    return SOURCE_COLORS[(number - 1) % len(SOURCE_COLORS)]


def clean_text(text):
    text = unicodedata.normalize("NFKC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00ad", "").replace("\u200b", "")
    return re.sub(r"(?<=[^\W\d_])-\s*\n\s*(?=[^\W\d_])", "", text)


def fold(word, language):
    if language == "tr":
        word = word.translate(TR_CASE)
    return word.casefold().replace("’", "'")


def select_language(text):
    words = WORD.findall(text[:30000])
    if not words:
        return None
    hits = {}
    for lang, inventory in FUNCTION_WORDS.items():
        counts = Counter(fold(word, lang) for word in words)
        hits[lang] = sum(counts[w] for w in inventory)
    first, second = sorted(hits, key=hits.get, reverse=True)
    if hits[first] < max(3, 0.025 * len(words)) or hits[first] <= 1.4 * hits[second]:
        return None
    return first


def prose(text):
    text = REFERENCE_HEADING.split(clean_text(text), maxsplit=1)[0]
    text = re.sub(r"https?://\S+|www\.\S+", " ", text, flags=re.I)
    text = re.sub(r"\[\s*\d+(?:\s*[,;–—-]\s*\d+)*\s*\]", " ", text)
    return " ".join(text.split())


def chunks(text):
    spans = list(WORD.finditer(text))
    count = len(spans)
    if count < MIN_WORDS:
        return
    parts = math.ceil(count / WINDOW)
    for i in range(parts):
        first, stop = i * count // parts, (i + 1) * count // parts
        begin = spans[first].start() if first else 0
        end = spans[stop].start() if stop < count else len(text)
        yield text[begin:end], stop - first


def style_features(text, language, version=1):
    words = [fold(w, language) for w in WORD.findall(text)]
    counts = Counter(words)
    n = len(words)
    lengths = [len(w) for w in words]
    sentences = [len(WORD.findall(s)) for s in re.split(r"[.!?]+", text)]
    sentences = [length for length in sentences if length] or [n]
    diversity = [len(set(words[i:i + 40])) / 40 for i in range(0, n - 39, 10)]
    features = [
        statistics.fmean(lengths), statistics.pstdev(lengths), statistics.fmean(diversity),
        sum(v < 4 for v in lengths) / n, sum(v >= 9 for v in lengths) / n,
        sum(w[0].isdigit() for w in words) / n, statistics.fmean(sentences),
        statistics.pstdev(sentences), len(set(zip(words, words[1:]))) / (n - 1),
    ]
    for marks in (",", ";", ":", "!?", "()[]", "’'\"“”", "-–—"):
        features.append(sum(text.count(c) for c in marks) / n)
    features.extend(counts[w] / n for w in FUNCTION_WORDS[language])
    if version >= 2:
        starters = [fold(m[0], language) for s in re.split(r"[.!?]+", text) if (m := WORD.search(s))]
        frequent = sorted(counts.values(), reverse=True)
        features.extend([
            sum(v == 1 for v in counts.values()) / n, sum(frequent[:3]) / n,
            max(sentences) / n, len(set(starters)) / max(1, len(starters)),
            sum(v >= 20 for v in sentences) / len(sentences),
            sum(w.isupper() and len(w) > 1 for w in WORD.findall(text)) / n,
        ])
    return features


@lru_cache(maxsize=1)
def load_model():
    current = json.loads((ROOT / "model.json").read_text(encoding="utf-8"))
    original = json.loads((ROOT / "model-v1.json").read_text(encoding="utf-8"))
    versions = {1: original, 2: current}
    return {"version": current["version"], "active_versions": ACTIVE_VERSIONS,
            "languages": {lang: versions[version]["languages"][lang] for lang, version in ACTIVE_VERSIONS.items()}}


def writing_score(text, language, model=None):
    body = prose(text)
    n = len(WORD.findall(body))
    if not any(c.isalpha() for c in body):
        return {"score": None, "reason": "Yazım skoru için düz yazı gerekiyor.", "words": n}
    if language not in FUNCTION_WORDS:
        return {"score": None, "reason": "Metnin dili belirlenemedi. Türkçe veya İngilizce seçebilirsiniz.", "words": n}
    if n < MIN_WORDS:
        return {"score": None, "reason": f"Yazım skoru için en az {MIN_WORDS} sözcük gerekiyor.", "words": n}
    fitted = model if model is not None else load_model()
    params = fitted["languages"][language]
    version = fitted.get("active_versions", {}).get(language, fitted["version"])
    weighted = 0.0
    segments = 0
    for fragment, size in chunks(body):
        values = style_features(fragment, language, version)
        logit = params["intercept"] + sum(
            weight * (value - mean) / scale for value, mean, scale, weight in
            zip(values, params["mean"], params["scale"], params["coef"], strict=True)
        )
        weighted += size / (1 + math.exp(-max(-40, min(40, logit))))
        segments += 1
    score = 100 * weighted / n
    return {"score": score, "class": "ai" if score >= 50 else "human", "words": n, "segments": segments,
            "model_version": version}


def word_spans(text, language):
    matches = list(WORD.finditer(text))
    return [fold(m[0], language) for m in matches], matches


def intervals(ranges):
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def marked_passages(text, positions, events):
    passages = []
    active = set()
    previous = cursor = 0
    for word in sorted(events):
        if active and previous < word:
            start, end = positions[previous].start(), positions[word - 1].end()
            if cursor < start:
                passages.append({"text": text[cursor:start], "ids": []})
            passages.append({"text": text[start:end], "ids": sorted(active), "word": previous + 1})
            cursor = end
        for number, entering in events[word]:
            if entering:
                active.add(number)
            else:
                active.remove(number)
        previous = word
    if cursor < len(text):
        passages.append({"text": text[cursor:], "ids": []})
    return passages


def similarity(text, sources, language):
    text = clean_text(text)
    tokens, positions = word_spans(text, language)
    grams = [tuple(tokens[i:i + SHINGLE]) for i in range(len(tokens) - SHINGLE + 1)]
    total_ranges, per_source = [], []
    events = defaultdict(list)
    for number, (name, original) in enumerate(sources, 1):
        ref = [fold(w, language) for w in WORD.findall(clean_text(original))]
        if len(ref) < SHINGLE:
            per_source.append({"id": number, "name": name, "usable": False, "matched": 0, "examples": [],
                               "percent": None, "first_word": None})
            continue
        index = {}
        for i in range(len(ref) - SHINGLE + 1):
            index.setdefault(tuple(ref[i:i + SHINGLE]), i)
        hits = [i for i, gram in enumerate(grams) if gram in index]
        ranges = intervals((i, i + SHINGLE) for i in hits)
        total_ranges.extend(ranges)
        for left, right in ranges:
            events[left].append((number, True))
            events[right].append((number, False))
        examples = []
        for start, _ in ranges[:3]:
            source_start = index[grams[start]]
            size = SHINGLE
            while start + size < len(tokens) and source_start + size < len(ref) and tokens[start + size] == ref[source_start + size]:
                size += 1
            excerpt = text[positions[start].start():positions[start + min(size, 40) - 1].end()]
            examples.append({"text": excerpt + ("…" if size > 40 else ""), "word": start + 1,
                             "source_word": source_start + 1, "length": size})
        matched = sum(b - a for a, b in ranges)
        per_source.append({"id": number, "name": name, "usable": True, "matched": matched, "examples": examples,
                           "percent": 100 * matched / len(tokens) if len(tokens) >= SHINGLE else None,
                           "first_word": ranges[0][0] + 1 if ranges else None})
    count = sum(end - start for start, end in intervals(total_ranges))
    usable = sum(row["usable"] for row in per_source)
    rate = 100 * count / len(tokens) if usable and len(tokens) >= SHINGLE else None
    return {"percent": rate, "matched": count, "words": len(tokens), "usable": usable, "sources": per_source,
            "passages": marked_passages(text, positions, events)}


def analyze(text, language="auto", sources=(), model=None):
    text = REFERENCE_HEADING.split(clean_text(text), maxsplit=1)[0].strip()
    if not WORD.search(text):
        raise ValueError("Belgede incelenebilir metin bulunamadı.")
    language = select_language(text) if language == "auto" else language
    if language not in ("tr", "en", None):
        raise ValueError("Desteklenen diller Türkçe ve İngilizcedir.")
    return {"language": language, "writing": writing_score(text, language, model),
            "similarity": similarity(text, sources, language)}
