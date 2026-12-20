# Lesson 1: Extraction and chunking

> Most RAG failures are retrieval failures, and most retrieval failures start
> here. If the right text never makes it into a clean chunk, no model or prompt
> can fix it. This is your data engineering home ground.

## 1. Run it first

```bash
source .venv/bin/activate
python scripts/make_sample_pdf.py                          # invented 4-page audit manual
python -m audit_assistant.ingest data/samples/sample_audit_manual.pdf
pytest                                                     # 15 tests
```

Output: `data/processed/sample-audit-manual.chunks.jsonl`, one chunk per line.
Open it and read three chunks before going on.

## 2. The pipeline in three shapes

```
PDF ──extract_pdf()──▶ ExtractedDocument ──chunk_document()──▶ list[Chunk] ──▶ .jsonl
                        (ordered Elements:                      (content + metadata,
                         heading/paragraph/table)                ready to embed)
```

Open `src/audit_assistant/models.py`. These Pydantic models are **contracts**
between stages, like table schemas between pipeline layers. Because the
extractor only has to return an `ExtractedDocument`, we can replace the local
extractor with Azure Document Intelligence in Lesson 2 and the chunker will not
notice. Interview phrase: *"I separated extraction from chunking behind a
typed contract so the extractor is swappable."*

## 3. Extraction: rebuilding structure from a PDF

A PDF is not a document; it is instructions for where to draw characters on a
page. There are no "paragraphs" or "headings" inside it. `pypdf` gives us text
lines per page and we rebuild structure with heuristics
(`src/audit_assistant/extract/pdf_local.py`):

| Step | How | Why it matters for retrieval |
|---|---|---|
| Drop headers/footers | A line that appears on ≥50% of pages is boilerplate | Otherwise "Internal Use Only" appears in every chunk and pollutes similarity |
| Drop page numbers | Regex `Page 3`, `3 of 10` | Noise tokens |
| Detect headings | Regex patterns for `PART III`, `3`, `3.2`, `3.2.1` | Headings drive section boundaries and the breadcrumb |
| Rebuild paragraphs | Join wrapped lines; a short line ending in `.` ends a paragraph | Keeps sentences intact |

**What it cannot do**, and you saw it: the materiality table comes out as a
flat run of words. Scanned PDFs give nothing at all. Two-column layouts get
interleaved. These are the three reasons Document Intelligence exists, and they
are your answer to *"why not just use a PDF library?"*

## 4. Chunking: the five rules

Open `src/audit_assistant/chunking.py`; the docstring lists the rules. Here is
the reasoning behind each:

1. **A heading always closes the chunk.** Section 3.2 (performance
   materiality, 50–75%) and 3.3 (clearly trivial, 5%) are different rules. A
   chunk that contains both will be retrieved for either question and the
   model may mix the numbers up. Structure-aware beats fixed-size for any
   numbered document: tax law, ISAs, contracts.
2. **Tables stay whole.** Half a table has no header row; the numbers lose
   their meaning. Big tables are split by rows with the header repeated
   (`split_table`). Tables also get a larger budget (2× `max_tokens`).
3. **A token budget** (`max_tokens=500` by default). Too big: the chunk covers
   several topics, its embedding becomes an average of all of them, and you
   waste prompt tokens. Too small: a chunk lacks the context to answer
   anything. 300–800 tokens is the usual starting range; the *right* number
   comes from the golden-set evaluation in Lesson 6, not from gut feel.
4. **Overlap only inside a section** (`overlap_tokens=60`). When a long section
   must be cut, the next chunk repeats the tail of the previous one so a
   sentence like "This threshold must not exceed 10%" still has its subject
   nearby. No overlap across headings: a new section is a clean break.
5. **Carry context.** `content` is the raw text (what we show and quote).
   `embed_text` is `title > section > sub-section` + content (what we embed).
   A chunk that only says *"normally set between 50% and 75%"* is now findable
   by *"performance materiality"* because the heading is part of its vector.
   This is sometimes called a *contextual chunk header*.

### Metadata: why each field exists

| Field | Used for |
|---|---|
| `id` = `{doc_id}-{ordinal}` | Deterministic key. Re-ingesting the same file overwrites, never duplicates. (If a paragraph is inserted, ordinals shift, so in Lesson 3 we replace a document's chunks as a unit: delete by `doc_id`, then upload.) |
| `section_path` | Breadcrumb in citations, and a filter ("only search Part 3") |
| `page_start`, `page_end` | Page-level citations, the thing auditors check |
| `content_type` | Treat tables differently in prompts and in evaluation |
| `token_count` | Cost estimates, monitoring chunk-size drift |
| `access_groups` | Security trimming in Lesson 8: filter at query time, never trust the prompt |

## 5. Testing: unit-test everything that is not the model

`tests/test_chunking.py` builds documents by hand and pins one rule per test.
No PDFs, no network, runs in seconds. This is the pattern for the whole
project: the LLM is the only non-deterministic part, so everything around it
(chunker, parsers, tool functions, schema validation) gets normal unit tests.

Notice `test_no_overlap_only_chunk_at_section_end`: it caught a real bug while
I wrote the chunker. When a long section ended right after a split, the
leftover overlap was emitted as a chunk of its own: a pure duplicate of
the previous chunk's tail. Duplicates waste a top-k slot at retrieval time.

## 6. Exercises (do these before Lesson 2)

1. Run ingest with `--max-tokens 80 --overlap 20`. How many chunks now? Find a
   pair with overlap and check the repeated text.
2. Add a heading pattern for ISA-style paragraph numbers like `A12.` or for
   `Section 12.` and write a test for it in `tests/test_extract_local.py`.
3. Drop a real public PDF into `data/raw/` (for example an FBR tax guide or an
   ISA standard you downloaded yourself) and run
   `python -m audit_assistant.ingest data/raw/`. Look at the chunks: where do
   the heuristics fail? Write the failures down; we will compare against
   Document Intelligence on the same file in Lesson 2.
4. In `models.py`, `access_groups` defaults to `["all-staff"]`. Add a CLI flag
   `--groups` to `ingest.py` that sets it per file (e.g. `--groups tax-team`).

## 7. Interview questions you can now answer

1. *How do you choose a chunking strategy?* Start from document structure;
   split on headings, keep tables whole, budget in tokens, overlap only within
   sections; then tune size against a labelled question set.
2. *How do you choose chunk size?* Test 2–3 sizes against a golden set and
   measure recall@k and answer quality. Typical start 300–800 tokens.
3. *What metadata do you store per chunk and why?* Source, section path, pages
   for citations; content type; token count; access groups for security trimming.
4. *Why count tokens instead of characters?* Model limits, cost and latency
   are in tokens; and use the embedding model's tokenizer (`cl100k_base` for
   text-embedding-3).
5. *How do you handle tables in PDFs?* Layout-aware extraction to Markdown,
   keep each table as its own chunk, split huge ones by rows with the header
   repeated, optionally add a one-line text summary for retrieval.
6. *How do you make re-ingestion safe?* Deterministic chunk IDs and replacing a
   document's chunks as a unit, so a re-run never creates duplicates.
   (Same as idempotent loads in a data pipeline.)
