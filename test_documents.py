import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from documents import Passage, SearchIndex, load_folder, split_text, tokenize


class DocumentsTest(unittest.TestCase):
    def test_finds_alarm_code(self):
        index = SearchIndex([
            Passage("pump.pdf, page 1", "General safety information for the pump."),
            Passage("pump.pdf, page 2", "Alarm E-47: low lube oil pressure. Check the filter."),
            Passage("crane.pdf, page 1", "Alarm E-12: slew brake fault."),
        ])
        self.assertEqual(index.search("what does E-47 mean", 1)[0].title, "pump.pdf, page 2")
        self.assertEqual(index.search("oil filters", 1)[0].title, "pump.pdf, page 2")
        self.assertEqual(index.search("crane alarm", 1)[0].title, "crane.pdf, page 1")
        self.assertEqual(index.search("zebra", 5), [])

    def test_codes_match_whole_and_in_parts(self):
        self.assertEqual(tokenize("The E-47"), ["e-47", "e", "47"])

    def test_split_keeps_all_text(self):
        paragraphs = [f"{i} " + "x" * 1000 for i in range(10)]
        sections = split_text("\n\n".join(paragraphs))
        self.assertGreater(len(sections), 1)
        self.assertEqual("\n\n".join(sections), "\n\n".join(paragraphs))

    def test_damaged_file_does_not_block_others(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "bad.pdf").write_bytes(b"not a pdf")
            (folder / "good.txt").write_text("Torque to 45 Nm.")
            passages, warnings = load_folder(folder)
        self.assertEqual([p.title for p in passages], ["good.txt, section 1"])
        self.assertEqual(len(warnings), 1)
        self.assertIn("bad.pdf", warnings[0])

    def test_pdf_is_converted_once_and_edits_are_used(self):
        with tempfile.TemporaryDirectory() as name:
            pdf = Path(name) / "pump.pdf"
            pdf.write_bytes(b"")
            markdown = "<!-- page 1 -->\n\n<!-- page 2 -->\n\nCheck the Plter.\n"
            with patch("documents.convert", return_value=markdown) as convert:
                passages, warnings = load_folder(Path(name))
                self.assertEqual([p.title for p in passages], ["pump.pdf, page 2"])
                self.assertIn("1 of 2 pages", warnings[0])

                saved = Path(name) / "pump.pdf.md"
                saved.write_text(markdown.replace("Plter", "filter"))
                self.assertIn("filter", load_folder(Path(name))[0][0].text)
                self.assertEqual(convert.call_count, 1)

                newer = saved.stat().st_mtime + 10
                os.utime(pdf, (newer, newer))
                load_folder(Path(name))
                self.assertEqual(convert.call_count, 2)


if __name__ == "__main__":
    unittest.main()
