"""Ingestion CLI: PDF(s) -> chunks as JSON Lines.

    python -m audit_assistant.ingest data/samples/sample_audit_manual.pdf
    python -m audit_assistant.ingest data/raw/            # every PDF in a folder

Writes data/processed/<doc_id>.chunks.jsonl, one Chunk per line, and prints a
summary. JSONL is the hand-off format to the indexing step in Lesson 3, the
same way a bronze/silver layer hands off to gold in a medallion pipeline.
"""

from __future__ import annotations

import argparse  # standard library: parses command-line flags like --max-tokens 300
import os
import statistics
from pathlib import Path

from audit_assistant.chunking import chunk_document
from audit_assistant.extract import extract_pdf

# Relative path: resolved from the folder you run the command in, so run
# commands from the project root.
OUT_DIR = Path("data/processed")


def ingest_file(pdf: Path, max_tokens: int, overlap: int) -> Path:
    """Extract -> chunk -> write one PDF. Returns the path of the output file."""
    doc = extract_pdf(pdf)
    chunks = chunk_document(doc, max_tokens=max_tokens, overlap_tokens=overlap)

    OUT_DIR.mkdir(parents=True, exist_ok=True)  # create the folder if missing; no error if it exists
    out = OUT_DIR / f"{doc.doc_id}.chunks.jsonl"  # Path's "/" operator joins path parts

    # JSON Lines = one JSON object per line. Why not one big JSON array?
    #  - you can stream it line by line without loading the whole file
    #  - you can append to it, `head` it, `wc -l` it, and diff it in git
    # Mode "w" overwrites: re-running ingest replaces the file (idempotent).
    with out.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            # model_dump_json() is Pydantic's "serialise to a JSON string".
            f.write(chunk.model_dump_json() + "\n")

    # A quick profile of the output, like row counts after a pipeline step.
    # `or [0]` avoids crashing min()/max() on a document that produced no chunks.
    sizes = [c.token_count for c in chunks] or [0]
    headings = sum(1 for e in doc.elements if e.kind == "heading")
    print(f"\n{pdf.name}  ({doc.page_count} pages, extractor={doc.extractor})")
    print(f"  elements : {len(doc.elements)} ({headings} headings)")
    print(f"  chunks   : {len(chunks)}  tokens min/median/max = {min(sizes)}/{int(statistics.median(sizes))}/{max(sizes)}")
    print(f"  output   : {out}")
    return out


def main() -> None:
    # The module docstring above doubles as the --help text.
    # RawDescriptionHelpFormatter keeps its line breaks instead of re-wrapping them.
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path, help="A PDF file or a folder of PDFs")
    # Defaults come from environment variables if present, otherwise 500/60.
    # Order of precedence: command-line flag > env var > default.
    # Note: nothing loads .env automatically yet; Lesson 2 adds python-dotenv for
    # that. Until then these only pick up variables exported in your shell.
    parser.add_argument("--max-tokens", type=int, default=int(os.getenv("CHUNK_MAX_TOKENS", 500)))
    parser.add_argument("--overlap", type=int, default=int(os.getenv("CHUNK_OVERLAP_TOKENS", 60)))
    args = parser.parse_args()  # argparse turns --max-tokens into args.max_tokens

    # Accept either one file or a folder. sorted() gives a stable, repeatable order.
    pdfs = sorted(args.path.glob("*.pdf")) if args.path.is_dir() else [args.path]
    if not pdfs:
        raise SystemExit(f"No PDFs found at {args.path}")  # exits with an error code and message
    for pdf in pdfs:
        ingest_file(pdf, args.max_tokens, args.overlap)


# This block runs only when the file is executed directly
# (`python -m audit_assistant.ingest ...`), not when another module imports it.
if __name__ == "__main__":
    main()
