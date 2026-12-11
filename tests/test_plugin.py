import asyncio
import math
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import pymupdf
from docx import Document
from mcp import ClientSession, StdioServerParameters, stdio_client

from metin_inceleme_mcp.evidence import compare
from metin_inceleme_mcp.metin import fragment_probability, legacy_model, load_model
from metin_inceleme_mcp.server import read_document


WORDS = [f"sözcük{i}" for i in range(80)]
BODY = " ".join(WORDS)
SOURCE = " ".join(WORDS[24:56])


class EvidenceTests(unittest.TestCase):
    def test_trained_windows_use_the_packaged_weights(self):
        model = load_model()
        self.assertEqual(model["active_versions"], {"tr": 3, "en": 3})
        self.assertEqual(legacy_model()["active_versions"], {"tr": 2, "en": 1})
        for lang, params in model["languages"].items():
            self.assertEqual(len(params["lexicon"]), 12000)
            self.assertTrue(0 < params["threshold"] < 1)
            token = next(term for term, (_, weight) in params["lexicon"].items()
                         if term.isalpha() and abs(weight) > 1)
            entry = params["lexicon"][token]
            isolated = {**params, "intercept": 0, "coef": [0] * len(params["coef"]), "lexicon": {token: entry}}
            fragment = " ".join([token] * 100)
            self.assertAlmostEqual(fragment_probability(fragment, lang, 3, isolated), 1 / (1 + math.exp(-entry[1])))

    def test_adding_sources_changes_only_coverage(self):
        empty = compare(BODY, [], "tr")
        unrelated = compare(BODY, [("başka", "bu kaynakta geçen sekiz ayrı kelime örneğe hiç uymuyor")], "tr")
        matching = compare(BODY, [("kaynak", SOURCE), ("aynı kaynak", SOURCE)], "tr", True)
        self.assertIsNone(empty["similarity"]["percent"])
        self.assertEqual(unrelated["similarity"]["percent"], 0)
        s = matching["similarity"]
        self.assertEqual((s["matched"], s["words"], s["percent"]), (32, 80, 40.0))
        self.assertEqual(empty["writing"], matching["writing"])
        self.assertEqual(unrelated["writing"], matching["writing"])
        example = s["sources"][0]["exact_examples"][0]
        self.assertEqual((example["document_word"], example["source_word"], example["length_words"]), (25, 1, 32))
        self.assertEqual(example["document_excerpt"], example["source_excerpt"])

    def test_modified_passage_is_for_review(self):
        a = "Araştırma ekibi göl kıyısındaki sazlık alanda bahar boyunca kuşların sayısını her sabah düzenli olarak kaydetti."
        b = "Araştırma ekibi göl kenarındaki sazlık alanda bahar süresince kuşların sayısını her gün düzenli biçimde kaydetti."
        result = compare(a, [("saha notu", b)], "tr", True)["similarity"]
        self.assertEqual(result["percent"], 0)
        candidate, = result["sources"][0]["review_candidates"]
        self.assertEqual((candidate["document_word"], candidate["source_word"]), (1, 1))
        self.assertIn("kıyısındaki", candidate["document_excerpt"])
        self.assertIn("kenarındaki", candidate["source_excerpt"])
        self.assertGreaterEqual(candidate["term_jaccard"], .45)
        unchanged = compare(a, [("aynı", a)], "tr", True)["similarity"]
        self.assertEqual(unchanged["sources"][0]["review_candidates"], [])
        self.assertEqual(compare("Dört kelimelik kısa örnek.", [], "tr")["writing"]["state"], "unavailable")

    def test_ai_indicator_disclosure_and_source_independence(self):
        sentence = " ".join(["bu metin"] * 10) + "."
        body = "\n\n".join([sentence] * 20)
        for hits, label in ((0, "0%"), (1, "*%"), (4, "20%")):
            pattern = [.99] * hits + [.01] * (20 - hits)
            with patch("metin_inceleme_mcp.metin.fragment_probability", side_effect=pattern):
                w = compare(body, [], "tr")["writing"]
            with patch("metin_inceleme_mcp.metin.fragment_probability", side_effect=pattern):
                supplied = compare(body, [("tam metin", body)], "tr")
            self.assertEqual(w, supplied["writing"])
            self.assertEqual(supplied["similarity"]["percent"], 100)
            self.assertEqual(w["display"], label)
            self.assertNotIn("score", w)
            if hits == 1:
                self.assertIsNone(w["percent"])
                self.assertEqual(w["highlights"], [])
            if hits == 4:
                self.assertEqual(w["highlights"][0]["document_word"], 1)
                self.assertIn("bu metin", w["highlights"][0]["excerpt"])

    def test_file_limits_and_domain(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "belgeler"
            root.mkdir()
            outside = root.parent / "disarida.txt"
            outside.write_text("dış dosya", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_document(root, "../disarida.txt")
            with self.assertRaises(ValueError):
                read_document(root, "dosya.exe")
            with self.assertRaises(ValueError):
                read_document(root, "https://example.com/test.pdf")
            broken = root / "bozuk.pdf"
            broken.write_bytes(b"not a PDF")
            with self.assertRaises(ValueError):
                read_document(root, broken.name)
            oversized = root / "buyuk.txt"
            with oversized.open("wb") as f:
                f.truncate(8 * 1024 * 1024 + 1)
            with self.assertRaises(ValueError):
                read_document(root, oversized.name)

    def test_stdio_tools_and_document_formats(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            doc = Document()
            doc.add_paragraph(BODY)
            doc.save(root / "belge.docx")
            (root / "kaynak.md").write_text(SOURCE, encoding="utf-8")
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                page.insert_text((40, 60), "One two three four five six seven eight nine ten.")
                pdf.save(root / "kontrol.pdf")
            asyncio.run(self.check_session(root))

    async def check_session(self, root):
        params = StdioServerParameters(command=sys.executable,
                                       args=["-m", "metin_inceleme_mcp.server", "--root", str(root)], cwd=root)
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            self.assertEqual({t.name for t in tools}, {"compare_texts", "compare_files"})
            self.assertTrue(all(t.annotations.read_only_hint for t in tools))
            result = await session.call_tool("compare_files", {"document": "belge.docx", "sources": ["kaynak.md"],
                                                               "language": "tr"})
            self.assertFalse(result.is_error, result.content)
            direct = await session.call_tool("compare_texts", {"document": BODY, "sources": [
                {"name": "kaynak.md", "text": SOURCE}], "language": "tr"})
            self.assertEqual(result.structured_content, direct.structured_content)
            self.assertEqual(result.structured_content["similarity"]["percent"], 40.0)
            self.assertEqual(result.structured_content["writing"]["state"], "unavailable")
            pdf = await session.call_tool("compare_files", {"document": "kontrol.pdf", "sources": ["kontrol.pdf"]})
            self.assertEqual(pdf.structured_content["similarity"]["percent"], 100.0)
            invalid = await session.call_tool("compare_files", {"document": "../disarida.txt", "sources": []})
            self.assertTrue(invalid.is_error)
            self.assertIn("--root", invalid.content[0].text)


if __name__ == "__main__":
    unittest.main()
