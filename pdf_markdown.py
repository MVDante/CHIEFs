"""Convert PDF manuals to Markdown, keeping page numbers, headings and tables."""

import re
from collections import Counter
from pathlib import Path

import pdfplumber

PAGE_MARKER = re.compile(r"^<!-- page (\d+) -->$", re.MULTILINE)
HEADING_SCALE = 1.1  # text this much larger than the body text is a heading


def markdown_path(pdf: Path) -> Path:
    """pump.pdf is saved as pump.pdf.md, so it can't clash with a pump.md of yours."""
    return pdf.with_name(pdf.name + ".md")


def convert(pdf_path: Path) -> str:
    """Return the whole PDF as Markdown, with a marker before each page."""
    with pdfplumber.open(pdf_path) as pdf:
        pages = []
        sizes: Counter = Counter()
        for page in pdf.pages:
            pages.append(read_page(page))
            sizes.update(round(char["size"], 1) for char in page.chars)
            page.close()  # frees memory, which matters for manuals of 1000+ pages
    body_size = sizes.most_common(1)[0][0] if sizes else 0
    return "\n".join(
        f"<!-- page {number} -->\n\n{render(blocks, body_size)}\n"
        for number, blocks in enumerate(pages, start=1)
    )


def split_pages(markdown: str) -> list[tuple[int, str]]:
    """Return (page number, text) pairs from converted Markdown."""
    parts = PAGE_MARKER.split(markdown)
    return [(int(n), text.strip()) for n, text in zip(parts[1::2], parts[2::2])]


def read_page(page) -> list[tuple[float, float | None, str]]:
    """Return (top, font size, text) blocks in reading order; tables have no size."""
    blocks: list[tuple[float, float | None, str]] = []
    rest = page
    for table in page.find_tables():
        # Characters straddling the table's edge stay with the surrounding text.
        inside = page.within_bbox(table.bbox, strict=False)
        table.page = inside
        rows = [row for row in table.extract() if any(row)]
        # Drawings can look like tables. Only accept one if every character is in a cell.
        in_cells = "".join(cell or "" for row in rows for cell in row)
        if len(rows) < 2 or len(rows[0]) < 2 or squash(in_cells) != squash(
            "".join(char["text"] for char in inside.chars)
        ):
            continue
        blocks.append((table.bbox[1], None, table_markdown(rows)))
        taken = {position(char) for char in inside.chars}
        rest = rest.filter(lambda obj, taken=taken: position(obj) not in taken)
    for line in rest.extract_text_lines():
        size = max(char["size"] for char in line["chars"])
        blocks.append((line["top"], size, line["text"].strip()))
    return sorted(blocks, key=lambda block: block[0])


def position(obj: dict) -> tuple:
    return obj.get("text"), obj["x0"], obj["top"]


def squash(text: str) -> list[str]:
    return sorted("".join(text.split()))


def table_markdown(rows: list[list[str | None]]) -> str:
    lines = [
        "| " + " | ".join(" ".join((c or "").split()).replace("|", "\\|") for c in row) + " |"
        for row in rows
    ]
    lines.insert(1, "|" + " --- |" * len(rows[0]))
    return "\n".join(lines)


def render(blocks: list[tuple[float, float | None, str]], body_size: float) -> str:
    output: list[str] = []
    for _, size, text in blocks:
        if size is None:
            output.append(f"\n{text}\n")
        elif size >= body_size * HEADING_SCALE and len(text) <= 120 and re.search(r"\w{2}", text):
            output.append(f"\n## {text}\n")
        else:
            output.append(re.sub(r"^[•●▪◦]\s*", "- ", text))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(output)).strip()
