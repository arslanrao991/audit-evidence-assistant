# Audit Evidence Assistant

Ask questions over audit and tax documents and get answers that cite the
document, section and page for every claim. Built on Microsoft Foundry, Azure
OpenAI, Azure AI Search and Microsoft Agent Framework.

> Work in progress: built lesson by lesson. See [docs/COURSE.md](docs/COURSE.md).

## Status

| Layer | State |
|---|---|
| Extraction (local pypdf) | ✅ |
| Structure-aware chunking with metadata | ✅ 15 unit tests |
| Document Intelligence extraction | ⏳ Lesson 2 |
| Embeddings + Azure AI Search (hybrid + semantic ranker) | ⏳ Lesson 3 |
| Grounded answers with citations | ⏳ Lesson 4 |
| Agent (Agent Framework) | ⏳ Lesson 5 |
| Evaluation (golden set) | ⏳ Lesson 6 |
| API, Docker, CI | ⏳ Lesson 7 |
| Tracing, cost, security trimming | ⏳ Lesson 8 |

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python scripts/make_sample_pdf.py
python -m audit_assistant.ingest data/samples/sample_audit_manual.pdf
pytest
```

## Design decisions

Recorded in the lesson notes for now and collected into a decision log in Lesson 9.

- Extraction and chunking are separated by a typed contract (`ExtractedDocument`) so the extractor is swappable.
- Chunks never cross a heading; tables stay whole; overlap only within a section.
- Each chunk embeds a `title > section` header but stores raw `content` for citations.
- Deterministic chunk IDs make re-ingestion idempotent.
