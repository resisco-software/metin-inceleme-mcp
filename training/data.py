"""Pinned public corpora. Only text is supplied to the classifiers."""

import hashlib
import json
import os
import re
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

import duckdb
import requests
from docx import Document
from openpyxl import load_workbook

from metin_inceleme_mcp.dosyalar import word_paragraph
from metin_inceleme_mcp.metin import WORD, clean_text, fold, prose


HF = "https://huggingface.co"
BOOK = HF + "/datasets/aycabostancioglu/Arabic-English-Turkish-AI-Human-Text/resolve/55ad8ab14b1bc2e2510a3d66903be95da1eae4b6/"
NEWS = HF + "/api/datasets/tum-nlp/neural-news-benchmark/parquet/default/"
DERGI = HF + "/datasets/musapeker/dergipark-tr-en-abstracts/resolve/99db31b5de3f6230f1131dc4ff0afdf7b3dc32b7/"
FILES = {
    "data-tr.xlsx": (BOOK + "data-tr.xlsx", "bf7186907620da974ebfbe73f9aead61b893b9183b52da91e508a4d952d1f478"),
    "data-eng.xlsx": (BOOK + "data-eng.xlsx", "ac1d4d7743d0cb69821ecdb944f354eb774bc1d7737619ed3082d19f4cf37079"),
    "neural-news-train.parquet": (NEWS + "train/0.parquet", "ef27ff7192f1266c3ceefefdb101fe5ced301ae5fb57ea490c01289febcae895"),
    "neural-news-val.parquet": (NEWS + "validation/0.parquet", "fa8a4871a79f67db3540644b78991e158d3b4bb3dbf7da374c456ba5d296efcb"),
    "neural-news-test.parquet": (NEWS + "test/0.parquet", "16349c86dc409a5dc0bf045963f99fbc0e69c983d747a1e7d512a99cf3d8aac7"),
    "raid-pairs.parquet": (HF + "/datasets/danielfein/raid-balanced-paired/resolve/d9383ef5fdb27ea954e69d73eb5ce2bb11b0dd6f/pairs/train-00000-of-00001.parquet", "cc483123ce3de2cc888b7953479c1ee1fcc7e6f082774999b7d3d7bad8a8f436"),
    "dergipark-dev.parquet": (DERGI + "dev.parquet", "d639c63fa373c6cc023e91c3306be66abff4a9e0b0451ab2e3856047f31f176e"),
    "dergipark-test.parquet": (DERGI + "test.parquet", "4b748da0184fd8f2ff9f7f5e70235bc2b019ea7003368a75cea9ea3051ee3448"),
    "dergipark-claude.json": ("https://raw.githubusercontent.com/Simya00/dergipark-llm-izi/abeef4ed505facea707c8cf862f0dee85aa9768b/deney/kayit/deney_ornekleri_2026-12-04_claude_K1.json", "2a921c2847b5731f03fde0f1e47ad010ea93c601b1954923d7a903aee713d9e5"),
}
HERE = Path(__file__).resolve().parent


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fetch(path, url, checksum, download, params=None):
    if not path.is_file() and download:
        path.parent.mkdir(exist_ok=True, parents=True)
        with requests.get(url, params=params, stream=True, timeout=(15, 90)) as response:
            response.raise_for_status()
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
                temp = Path(out.name)
            try:
                with temp.open("wb") as out:
                    for block in response.iter_content(1024 * 1024):
                        out.write(block)
                with temp.open("rb") as inp:
                    if hashlib.file_digest(inp, "sha256").hexdigest() != checksum:
                        raise ValueError(f"Checksum mismatch: {path.name}")
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
    with path.open("rb") as inp:
        if hashlib.file_digest(inp, "sha256").hexdigest() != checksum:
            raise ValueError(f"Checksum mismatch: {path.name}")


def verify_inputs(root, download):
    for name, (url, checksum) in FILES.items():
        fetch(root / name, url, checksum, download)
    for row in json.loads((HERE / "external-sources.json").read_text(encoding="utf-8")):
        view = os.environ.get("OSF_VIEW_ONLY")
        params = {"view_only": view} if row["source"] == "vub" and view else None
        fetch(root / "external-long-v3" / row["file"], row["url"], row["sha256"], download, params)


@dataclass
class Sample:
    group: str
    source: str
    label: int
    text: str


def news(root, lang, split):
    rows = duckdb.sql("select label, prompt, body, \"soft-processed\" from read_parquet(?) where language=?",
                      params=[str(root / f"neural-news-{split}.parquet"), lang]).fetchall()
    for label, prompt, raw, body in rows:
        if label not in ("real", "neural") or not body:
            continue
        if prompt:
            title = re.split(r"(?:headline|başlık)\s*:\s*", prompt, flags=re.I)[-1]
            title = re.split(r"\b(?:article|metin|makale)\s*:", title, maxsplit=1, flags=re.I)[0]
        else:
            title = next((line for line in (raw or "").splitlines() if line.strip()), "")
        key = " ".join(fold(w, lang) for w in WORD.findall(title)[:10]) or digest(body)
        yield Sample("news:" + key, "news", int(label == "neural"), body)


def general(root, lang):
    book = load_workbook(root / ("data-tr.xlsx" if lang == "tr" else "data-eng.xlsx"), read_only=True, data_only=True)
    try:
        distinct, conflicts = {}, set()
        for text, label in book.active.iter_rows(min_row=2, values_only=True):
            if not isinstance(text, str) or label not in (0, 1, "0.0", "1.0"):
                continue
            key = digest(prose(text).casefold())
            value = int(float(label))
            if key in distinct and distinct[key].label != value:
                conflicts.add(key)
            distinct[key] = Sample("general:" + key, "general", value, text)
        return [row for k, row in distinct.items() if k not in conflicts]
    finally:
        book.close()


def raid(root):
    rows = duckdb.sql("select human_id, domain, human_text, gpt4_text from read_parquet(?) where attack='none'",
                      params=[str(root / "raid-pairs.parquet")]).fetchall()
    splits = defaultdict(list)
    for parent, domain, human, machine in rows:
        if domain not in {"abstracts", "news", "wiki", "books", "reviews"}:
            continue
        group = "raid:" + parent
        bucket = int(digest("v3:" + group)[:8], 16) % 100
        part = "train" if bucket < 72 else "val" if bucket < 85 else "test"
        splits[part].extend([Sample(group, "raid_" + domain, y, t) for y, t in enumerate((human, machine))])
    return splits


def older_abstracts(root, lang, split):
    field = {"tr": "abstract_tr", "en": "abstract_en"}[lang]
    rows = duckdb.sql(f"select id, {field} from read_parquet(?) where year between 1990 and 2020",
                      params=[str(root / f"dergipark-{split}.parquet")]).fetchall()
    return [Sample("dergi:" + identifier.rsplit("/", 1)[-1], "dergipark_pre2021", 0, body)
            for identifier, body in rows if body]


def edited_abstracts(root):
    rows = json.loads((root / "dergipark-claude.json").read_text(encoding="utf-8"))["ornekler"]
    samples = []
    for row in rows:
        body = row["cevaplar"].get("claude")
        if body:
            # Label 2 denotes an AI revision of human prose, not a fully AI-written document.
            group = "dergi:" + row["oai_id"].rsplit("/", 1)[-1]
            samples.extend([Sample(group, "claude_edits", 0, row["ozet_tr"]), Sample(group, "claude_edits", 2, body)])
    return samples


def plos_text(path):
    paper = ET.parse(path)
    body = paper.find(".//body")
    if body is None:
        raise ValueError(f"No article body in {path.name}")
    # Captions, figures, tables and back matter are not narrative body paragraphs.
    def paragraphs(node):
        for child in node:
            if child.tag == "sec":
                yield from paragraphs(child)
            elif child.tag == "p":
                yield " ".join("".join(child.itertext()).split())
    return "\n\n".join(paragraphs(body))


def long_papers(root):
    rows = json.loads((HERE / "external-sources.json").read_text(encoding="utf-8"))
    for row in rows:
        path = root / "external-long-v3" / row["file"]
        ai = row["source"] == "vub"
        body = "\n\n".join(word_paragraph(p) for p in Document(path).paragraphs) if ai else plos_text(path)
        yield Sample(row["source"] + ":" + row["id"], "long_vub_plos", int(ai), clean_text(body))
