"""Metindeki sözcük örtüşmesini ve öğrenilmiş yazım skorunu hesaplar."""

import json
import math
import re
import statistics
import unicodedata
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ACTIVE_VERSIONS = {"tr": 3, "en": 3}
TR_CASE = str.maketrans({"I": "ı", "İ": "i"})
WORD = re.compile(r"[^\W_]+(?:[’'][^\W_]+)*", re.UNICODE)
REFERENCE_HEADING = re.compile(
    r"(?im)^[ \t]*(?:#{1,6}[ \t]+)?(?:references|bibliography|works cited|kaynakça)"
    r"(?:[ \t]*\([^\n)]{1,55}\))?[ \t]*[:.]?[ \t]*$"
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


def lexical_terms(text, language):
    words = [fold(w, language) if not w.isdigit() else "<n>" for w in WORD.findall(text)]
    previous = None
    for word in words:
        yield word
        if len(word) >= 5 and word.isalpha():
            yield "~" + word[-3:]
        if previous is not None:
            yield previous + " " + word
        previous = word


@lru_cache(maxsize=1)
def legacy_model():
    current = json.loads((ROOT / "model.json").read_text(encoding="utf-8"))
    original = json.loads((ROOT / "model-v1.json").read_text(encoding="utf-8"))
    versions = {1: original, 2: current}
    previous = {"tr": 2, "en": 1}
    return {"version": current["version"], "active_versions": previous,
            "languages": {lang: versions[version]["languages"][lang] for lang, version in previous.items()}}


@lru_cache(maxsize=1)
def load_model():
    previous = legacy_model()
    languages = dict(previous["languages"])
    if 3 in ACTIVE_VERSIONS.values():
        trained = json.loads((ROOT / "detector-v3.json").read_text(encoding="utf-8"))
        for lang, version in ACTIVE_VERSIONS.items():
            if version == 3:
                languages[lang] = trained["languages"][lang]
    return {"version": max(ACTIVE_VERSIONS.values()), "active_versions": ACTIVE_VERSIONS, "languages": languages}


def fragment_probability(fragment, language, version, params):
    values = style_features(fragment, language, version)
    logit = params["intercept"] + sum(
        weight * (value - mean) / scale for value, mean, scale, weight in
        zip(values, params["mean"], params["scale"], params["coef"], strict=True)
    )
    if version >= 3:
        lexicon = params["lexicon"]
        squared = contribution = 0.0
        for term, count in Counter(lexical_terms(fragment, language)).items():
            entry = lexicon.get(term)
            if entry is not None:
                idf, weight = entry
                value = (1 + math.log(count)) * idf
                squared += value * value
                contribution += value * weight
        if squared:
            logit += contribution / math.sqrt(squared)
    return 1 / (1 + math.exp(-max(-40, min(40, logit))))


def writing_score(text, language, model=None):
    """Historical style metric, retained for reproducing the training benchmarks."""
    body = prose(text)
    n = len(WORD.findall(body))
    if not any(c.isalpha() for c in body):
        return {"score": None, "reason": "Yazım skoru için düz yazı gerekiyor.", "words": n}
    if language not in FUNCTION_WORDS:
        return {"score": None, "reason": "Metnin dili belirlenemedi. Türkçe veya İngilizce seçebilirsiniz.", "words": n}
    if n < MIN_WORDS:
        return {"score": None, "reason": f"Yazım skoru için en az {MIN_WORDS} sözcük gerekiyor.", "words": n}
    fitted = model if model is not None else legacy_model()
    params = fitted["languages"][language]
    version = fitted.get("active_versions", {}).get(language, fitted["version"])
    weighted = 0.0
    segments = 0
    for fragment, size in chunks(body):
        weighted += size * fragment_probability(fragment, language, version, params)
        segments += 1
    score = 100 * weighted / n
    return {"score": score, "class": "ai" if score >= 50 else "human", "words": n, "segments": segments,
            "model_version": version}


def word_spans(text, language):
    matches = list(WORD.finditer(text))
    return [fold(m[0], language) for m in matches], matches


# Keep offsets in the normalized submission, including PDF line breaks.
PROSE_MIN = 300
DOCUMENT_MAX = 30_000
NON_PROSE_LINE = re.compile(
    r"^(?:#{1,6}\s|[-*+•▪◦]\s|(?:\d+[.)]|[a-zA-Z]\))\s|"
    r"(?:table|figure|tablo|şekil)\s+\d+\b)",
    re.I,
)
CODE_LINE = re.compile(r"^(?:(?:def|function)\s+\w+\s*\(|class\s+\w+\s*[:({]|from\s+[\w.]+\s+import\s|import\s+[\w., ]+$)")
INLINE_OMISSION = re.compile(r"(?:https?://|www\.)\S*[^\s.,!?:;)\]]|\[\s*\d+(?:\s*[,;–—-]\s*\d+)*\s*\]|`[^`\n]+`", re.I)
SENTENCE_END = re.compile(r"""[.!?…]+[”’"')\]]*(?=\s|$)""")
ABBREVIATION = re.compile(r"(?:\b(?:mr|mrs|dr|prof|doç|fig|e\.g|i\.e|et al|örn|bkz))\.$", re.I)
AI_COLOR = "#C8EAFA"


def prose_blocks(text):
    """Skip explicit lists, tables, headings and fenced code; keep soft-wrapped prose together."""
    start = fence = None
    offset = 0
    list_indent = None
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        marker = re.match(r"^(`{3,}|~{3,})", stripped)
        is_list = bool(re.match(r"^(?:[-*+•▪◦]|\d+[.)]|[a-zA-Z]\))\s", stripped))
        indent = len(line) - len(line.lstrip())
        continuation = bool(stripped and list_indent is not None and indent > list_indent)
        if is_list:
            list_indent = indent
        elif not continuation:
            list_indent = None
        words = stripped.split()
        heading = (0 < len(words) <= 8 and not re.search(r'[.!?…]["”]?$', stripped)
                   and (stripped.endswith(":") or stripped.istitle() or stripped.isupper()))
        omit = (fence is not None or marker or not stripped or continuation or heading or
                NON_PROSE_LINE.match(stripped) or CODE_LINE.match(stripped) or stripped.count("|") >= 2 or "\t" in stripped)
        if omit:
            if start is not None:
                yield start, offset
                start = None
        elif start is None:
            start = offset
        if marker:
            key = marker[1]
            if fence is None:
                fence = key
            elif key.startswith(fence) and stripped == key:
                fence = None
        offset += len(line)
    if start is not None:
        yield start, len(text)


@dataclass
class ProseSentence:
    text: str
    words: int
    spans: list


def qualifying_sentences(text):
    for begin, end in prose_blocks(text):
        block = text[begin:end]
        omissions = list(INLINE_OMISSION.finditer(block))
        masked = INLINE_OMISSION.sub(lambda m: " " * len(m[0]), block)
        stops = [m.end() for m in SENTENCE_END.finditer(masked)
                 if not ABBREVIATION.search(masked[max(0, m.end() - 10):m.end()])]
        if not stops:
            continue
        if stops[-1] < len(block):
            stops.append(len(block))
        start = hole = 0
        for stop in stops:
            sentence = " ".join(masked[start:stop].split())
            words = WORD.findall(sentence)
            if sum(any(c.isalpha() for c in word) for word in words) >= 2:
                spans = []
                cursor = start
                while hole < len(omissions) and omissions[hole].start() < stop:
                    item = omissions[hole]
                    if item.start() > cursor:
                        spans.append((cursor, item.start()))
                    cursor = max(cursor, item.end())
                    hole += 1
                if cursor < stop:
                    spans.append((cursor, stop))
                trimmed = []
                for a, b in spans:
                    part = block[a:b]
                    if WORD.search(part):
                        trimmed.append((begin + a + len(part) - len(part.lstrip()),
                                        begin + b - len(part) + len(part.rstrip())))
                yield ProseSentence(sentence, len(words), trimmed)
            start = stop


def ai_indicator(marked_words, total_words):
    if marked_words == 0:
        return "none", "0%", 0
    if marked_words * 5 < total_words:
        return "low", "*%", None
    percent = (100 * marked_words + total_words // 2) // total_words
    return "detected", f"{percent}%", percent


def sentence_probabilities(sentences, language, version, params):
    stream = " ".join(s.text for s in sentences)
    offsets = [m.start() for m in WORD.finditer(stream)] + [len(stream)]
    total = len(offsets) - 1
    cursor = 0
    for sentence in sentences:
        if sentence.words > WINDOW:
            probability = sum(size * fragment_probability(fragment, language, version, params)
                              for fragment, size in chunks(sentence.text)) / sentence.words
        else:
            left = max(0, min(total - WINDOW, cursor + (sentence.words - WINDOW) // 2))
            fragment = stream[offsets[left]:offsets[left + WINDOW]]
            probability = fragment_probability(fragment, language, version, params)
        yield sentence, probability
        cursor += sentence.words


def ai_writing_report(text, language, document_words, model=None):
    result = {"state": "unavailable", "display": "Ölçülmedi", "percent": None, "words": None,
              "highlights": [], "model_version": None}
    if document_words > DOCUMENT_MAX:
        return {**result, "reason": "AI raporu için belge en fazla 30.000 sözcük içerebilir."}
    if language not in FUNCTION_WORDS:
        return {**result, "reason": "AI raporu için Türkçe veya İngilizce bir metin gerekir."}
    sentences = list(qualifying_sentences(text))
    total = sum(s.words for s in sentences)
    result["words"] = total
    if total < PROSE_MIN:
        return {**result, "reason": "AI raporu için cümlelerden oluşan en az 300 sözcüklük düz yazı gerekir."}
    fitted = model if model is not None else load_model()
    version = fitted.get("active_versions", {}).get(language, fitted["version"])
    params = fitted["languages"][language]
    threshold = params.get("threshold", .5)
    marked_words = 0
    ranges = []
    for sentence, probability in sentence_probabilities(sentences, language, version, params):
        if probability >= threshold:
            marked_words += sentence.words
            for start, end in sentence.spans:
                if ranges and not text[ranges[-1][1]:start].strip():
                    ranges[-1][1] = end
                else:
                    ranges.append([start, end])
    state, display, percent = ai_indicator(marked_words, total)
    result.update(state=state, display=display, percent=percent, model_version=version)
    if state == "detected":
        starts = [m.start() for m in WORD.finditer(text)]
        result["highlights"] = [{"start": a, "end": b, "document_word": bisect_left(starts, a) + 1}
                                for a, b in ranges]
    reasons = {"none": "Model değerlendirilen düz yazıda olası AI üretimi tespit etmedi.",
               "low": "Olası AI yazımı sıfırın üzerinde ve %20’nin altında. Bu aralıktaki belirsizlik yıldızla gösterilir.",
               "detected": "Yüzde, değerlendirilen düz yazıda olası AI üretimi olarak işaretlenen sözcüklerin payıdır."}
    return {**result, "reason": reasons[state]}


def ai_passages(text, highlights):
    parts, cursor = [], 0
    for span in highlights:
        start, end = span["start"], span["end"]
        if start > cursor:
            parts.append({"text": text[cursor:start], "ai": False})
        parts.append({"text": text[start:end], "ai": True, "word": span["document_word"]})
        cursor = end
    if cursor < len(text):
        parts.append({"text": text[cursor:], "ai": False})
    return parts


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
    full_text = clean_text(text)
    text = REFERENCE_HEADING.split(full_text, maxsplit=1)[0].strip()
    if not WORD.search(full_text):
        raise ValueError("Belgede incelenebilir metin bulunamadı.")
    language = select_language(text) if language == "auto" else language
    if language not in ("tr", "en", None):
        raise ValueError("Desteklenen diller Türkçe ve İngilizcedir.")
    writing = ai_writing_report(text, language, len(WORD.findall(full_text)), model)
    return {"language": language, "writing": writing,
            "ai_passages": ai_passages(text, writing["highlights"]) if writing["highlights"] else [],
            "similarity": similarity(text, sources, language)}
