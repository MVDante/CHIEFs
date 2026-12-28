# CHIEFs
CHIEFs  is a chat bot made to help engineers operate and troubleshoot machinery in the field. It works by referencing the manuals of the equipment when it is asked questions. 


## Setup

Requires Python 3.10 or newer.

```bash
pip install -r requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Put your manuals (`.pdf`, `.txt` or `.md`) in the `manuals/` folder.

## Usage

```bash
python chiefs.py                                # interactive chat
python chiefs.py "What does alarm E-47 mean?"   # one question
python chiefs.py --docs /path/to/other/manuals  # use a different folder
```

## How it works

1. `documents.py` reads the manuals and splits them into pages.
2. A keyword search on your computer picks the pages that best match the question.
3. `chiefs.py` sends those pages and the question to Claude, which answers from them and cites the pages it used.

The selected pages are sent to the Claude API; the rest of the manuals stay on your computer.

Only text is read. Scanned pages need OCR first (you get a warning), and information that appears only in a drawing or photo is not seen. Always check safety-critical values against the cited page.

Run the tests with `python -m unittest`.
