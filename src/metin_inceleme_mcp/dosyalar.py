"""Metin, Word ve PDF belgelerini yerelde açar."""

import io
import re
import zipfile
from pathlib import Path

import pymupdf
from docx import Document
from docx.oxml.ns import qn


MAX_BYTES = 8 * 1024 * 1024
MAX_CHARS = 600_000
BODY_LABEL = re.compile(
    r"(?im)^\s*(?:Page\s+\d+\s+of\s+\d+|Sayfa\s+\d+\s*/\s*\d+)\s*[-–]\s*"
    r"(?:(?:AI Writing|Similarity|Grading|Integrity)\s+Submission|Submission|Gönderi(?:\s+Metni)?)\s*$"
)


def pdf_text(data):
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if not doc.is_pdf or doc.needs_pass or not 0 < len(doc) <= 400:
            raise ValueError("PDF açık ve en fazla 400 sayfalık olmalı.")
        first = doc[0].get_text()
        wrapped = "trn:oid:" in first and ("Cover Page" in first or "Kapak Sayfası" in first)
        if not wrapped and ("trn:oid:" in first or
                            ("Turnitin Originality Report" in first and "Overall Similarity Index" in first)):
            raise ValueError("Bu rapor düzeninde gönderi metni kesin olarak ayrılamadı. Özgün belgeyi kullanın.")
        pages = []
        size = 0
        for page in doc:
            blocks = page.get_text("blocks", sort=True)
            if wrapped:
                edge = [b for b in blocks if b[3] <= page.rect.height * 0.11 or b[1] >= page.rect.height * 0.89]
                if not any(BODY_LABEL.search(b[4]) for b in edge):
                    continue
                blocks = [b for b in blocks if not (b in edge and
                          (BODY_LABEL.search(b[4]) or "Submission ID" in b[4] or "trn:oid:" in b[4]))]
            body = "\n".join(b[4].strip() for b in blocks if b[6] == 0)
            size += len(body)
            if size > MAX_CHARS:
                raise ValueError("Belge 600.000 karakter sınırını aşıyor.")
            pages.append(body)
        text = "\n\n".join(pages).strip()
        if wrapped and not text:
            raise ValueError("Bu Turnitin çıktısında gönderi sayfaları ayrılamadı. Özgün belgeyi kullanın.")
        note = f"{len(doc)} PDF sayfasının {len(pages)} gönderi sayfası okundu." if wrapped else f"{len(doc)} PDF sayfası okundu."
        return text, note


def word_paragraph(paragraph):
    """Keep structural cues that are visible in Word but absent from paragraph.text."""
    value = paragraph.text
    numbered = paragraph._p.find("./" + qn("w:pPr") + "/" + qn("w:numPr")) is not None
    style = paragraph.style
    seen = set()
    while style is not None and style.style_id not in seen:
        seen.add(style.style_id)
        name = (style.style_id or "").lower()
        if name.startswith(("heading", "başlık")) or name in {"title", "subtitle"}:
            return "# " + value
        if name.startswith(("listbullet", "listnumber")) or style.element.find(".//" + qn("w:numPr")) is not None:
            numbered = True
        style = style.base_style
    return "- " + value.replace("\n", "\n  ") if numbered else value


def extract(name, data):
    if len(data) > MAX_BYTES:
        raise ValueError("Her dosya en fazla 8 MB olabilir.")
    suffix = Path(name).suffix.lower()
    try:
        if suffix == ".pdf":
            text, note = pdf_text(data)
        elif suffix == ".docx":
            with zipfile.ZipFile(io.BytesIO(data)) as package:
                if sum(entry.file_size for entry in package.infolist()) > 50 * 1024 * 1024:
                    raise ValueError("Word belgesinin açılmış boyutu çok büyük.")
            doc = Document(io.BytesIO(data))
            text = "\n\n".join(word_paragraph(p) for p in doc.paragraphs)
            note = "Word belgesinin paragrafları okundu."
        elif suffix in {".txt", ".md"}:
            text = data.decode("utf-8-sig")
            note = "UTF-8 metin okundu."
        else:
            raise ValueError("TXT, Markdown, DOCX veya metin içeren PDF yükleyin.")
    except UnicodeDecodeError as exc:
        raise ValueError("Metin dosyasını UTF-8 olarak kaydedin.") from exc
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Dosya seçilen biçimde açılamadı.") from exc
    if not text.strip():
        raise ValueError("Okunabilir metin bulunamadı. Taranmış PDF için metin veya OCR çıktısı kullanın.")
    if len(text) > MAX_CHARS:
        raise ValueError("Belge 600.000 karakter sınırını aşıyor.")
    return text, note
