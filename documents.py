"""Load equipment manuals and find the pages most relevant to a question."""

import math
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pdf_markdown import convert, markdown_path, split_pages

SECTION_CHARS = 3000  # target size when splitting text files, which have no pages
STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how i if in is it its my of on or "
    "should that the then there this to was we what when where which why will with you".split()
)


@dataclass(frozen=True)
class Passage:
    title: str  # e.g. "pump.pdf, page 12"; this is what citations show
    text: str


def load_folder(folder: Path) -> tuple[list[Passage], list[str]]:
    """Read every supported file in folder. Returns (passages, warnings)."""
    passages: list[Passage] = []
    warnings: list[str] = []
    for path in sorted(folder.rglob("*")):
        suffix = path.suffix.lower()
        if not path.is_file() or suffix not in {".pdf", ".txt", ".md"}:
            continue
        if suffix == ".md" and path.with_suffix("").suffix.lower() == ".pdf":
            if path.with_suffix("").exists():
                continue  # the converted copy of a PDF, read along with that PDF
        name = path.relative_to(folder).as_posix()
        try:
            if suffix == ".pdf":
                texts = [text for _, text in split_pages(pdf_as_markdown(path, warnings))]
                unit = "page"
            else:
                texts = split_text(path.read_text(encoding="utf-8", errors="replace"))
                unit = "section"
        except Exception as error:  # one damaged file must not block the other manuals
            warnings.append(f"{name}: could not be read ({error})")
            continue

        blank = sum(not text.strip() for text in texts)
        if blank or not texts:
            warnings.append(
                f"{name}: {blank} of {len(texts)} {unit}s have no readable text and "
                "won't be searched (scanned pages need OCR first)"
            )
        passages += [
            Passage(f"{name}, {unit} {number}", text)
            for number, text in enumerate(texts, start=1)
            if text.strip()
        ]
    return passages, warnings


def pdf_as_markdown(pdf: Path, warnings: list[str]) -> str:
    """Return a PDF as Markdown, converting it only if it is new or has changed."""
    saved = markdown_path(pdf)
    if saved.exists() and saved.stat().st_mtime >= pdf.stat().st_mtime:
        return saved.read_text(encoding="utf-8")
    print(f"Converting {pdf.name} to Markdown ...", file=sys.stderr, flush=True)
    markdown = convert(pdf)
    try:
        saved.write_text(markdown, encoding="utf-8")
    except OSError as error:
        warnings.append(f"{saved.name}: could not be saved ({error})")
    return markdown


def split_text(text: str) -> list[str]:
    """Group paragraphs into sections of roughly SECTION_CHARS."""
    sections: list[str] = []
    current = ""
    for paragraph in re.split(r"\n\s*\n", text):
        if current and len(current) + len(paragraph) > SECTION_CHARS:
            sections.append(current)
            current = ""
        current = f"{current}\n\n{paragraph}" if current else paragraph
    return sections + [current] if current.strip() else sections


def tokenize(text: str) -> list[str]:
    """Split into search terms. Codes such as "E-47" match whole and in parts."""
    tokens: list[str] = []
    for word in re.findall(r"[a-z0-9]+(?:[-./][a-z0-9]+)*", text.lower()):
        parts = re.split(r"[-./]", word)
        for term in [word, *parts] if len(parts) > 1 else parts:
            if term in STOPWORDS:
                continue
            # Treat simple plurals alike: "filters" and "filter".
            if len(term) > 3 and term.endswith("s") and not term.endswith("ss"):
                term = term[:-1]
            tokens.append(term)
    return tokens


class SearchIndex:
    """Keyword search using the standard BM25 ranking formula."""

    K1 = 1.5
    B = 0.75

    def __init__(self, passages: list[Passage]):
        self.passages = passages
        # Titles are searchable too, so naming a machine favours its manual.
        self.counts = [Counter(tokenize(f"{p.title}\n{p.text}")) for p in passages]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average = sum(self.lengths) / len(self.lengths) if passages else 0
        self.found_in = Counter(term for c in self.counts for term in c)

    def search(self, query: str, limit: int) -> list[Passage]:
        terms = set(tokenize(query))
        scored = []
        for i, counts in enumerate(self.counts):
            score = 0.0
            for term in terms & counts.keys():
                n = self.found_in[term]
                rarity = math.log(1 + (len(self.passages) - n + 0.5) / (n + 0.5))
                length = 1 - self.B + self.B * self.lengths[i] / self.average
                tf = counts[term]
                score += rarity * tf * (self.K1 + 1) / (tf + self.K1 * length)
            if score:
                scored.append((-score, i))
        return [self.passages[i] for _, i in sorted(scored)[:limit]]
