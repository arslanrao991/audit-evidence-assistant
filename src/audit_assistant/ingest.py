"""Ingestion CLI: PDF(s) -> chunks as JSON Lines.

    python -m audit_assistant.ingest data/samples/sample_audit_manual.pdf
    python -m audit_assistant.ingest data/raw/            # every PDF in a folder

Writes data/processed/<doc_id>.chunks.jsonl, one Chunk per line, and prints a
summary. JSONL is the hand-off format to the indexing step in Lesson 3, the
same way a bronze/silver layer hands off to gold in a medallion pipeline.
"""

from __future__ import annotations

import argparse
import os
import statistics
from pathlib import Path

from audit_assistant.chunking import chunk_document
from audit_assistant.extract import extract_pdf

OUT_DIR = Path("data/processed")


def ingest_file(pdf: Path, max_tokens: int, overlap: int) -> Path:
    doc = extract_pdf(pdf)
    chunks = chunk_document(doc, max_tokens=max_tokens, overlap_tokens=overlap)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{doc.doc_id}.chunks.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(chunk.model_dump_json() + "\n")

    sizes = [c.token_count for c in chunks] or [0]
    headings = sum(1 for e in doc.elements if e.kind == "heading")
    print(f"\n{pdf.name}  ({doc.page_count} pages, extractor={doc.extractor})")
    print(f"  elements : {len(doc.elements)} ({headings} headings)")
    print(f"  chunks   : {len(chunks)}  tokens min/median/max = {min(sizes)}/{int(statistics.median(sizes))}/{max(sizes)}")
    print(f"  output   : {out}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path, help="A PDF file or a folder of PDFs")
    parser.add_argument("--max-tokens", type=int, default=int(os.getenv("CHUNK_MAX_TOKENS", 500)))
    parser.add_argument("--overlap", type=int, default=int(os.getenv("CHUNK_OVERLAP_TOKENS", 60)))
    args = parser.parse_args()

    pdfs = sorted(args.path.glob("*.pdf")) if args.path.is_dir() else [args.path]
    if not pdfs:
        raise SystemExit(f"No PDFs found at {args.path}")
    for pdf in pdfs:
        ingest_file(pdf, args.max_tokens, args.overlap)


if __name__ == "__main__":
    main()
