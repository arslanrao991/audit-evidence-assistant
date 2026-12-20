# Course roadmap: building the Audit Evidence Assistant

One project, built in ten lessons. Each lesson adds one working layer, has a
lesson note in `docs/lessons/`, and ends with interview questions you should
now be able to answer. Lessons map to Days 1–14 of the prep plan.

| # | Lesson | What you build | Azure needed? | Prep-plan day |
|---|--------|----------------|---------------|---------------|
| 0 | Architecture and setup | Repo, the big picture, Azure resources | Set up only | Day 2 |
| 1 | Extraction and chunking | PDF → structured elements → chunks with metadata, unit tests | No | Day 4 |
| 2 | Document Intelligence and embeddings | Layout-aware extraction (tables!), first calls to Azure OpenAI | Yes | Days 2, 4 |
| 3 | Azure AI Search | Index schema, upload chunks, keyword vs vector vs hybrid vs semantic ranker | Yes | Day 3 |
| 4 | RAG answer with citations | Retrieve → prompt → grounded answer with page citations | Yes | Day 5 |
| 5 | The agent | Microsoft Agent Framework agent with `search_documents` and `calculate` tools | Yes | Day 5 |
| 6 | Evaluation | Golden set of 30 questions, recall@k, MRR, groundedness | Yes | Day 6 |
| 7 | API, Docker, CI | FastAPI service, Dockerfile, GitHub Actions running tests + eval | Partly | Day 7 |
| 8 | Production | Tracing to Application Insights, tokens/latency/cost per request, security trimming, content filters | Yes | Days 8, 9 |
| 9 | Audit-ready docs | README, architecture diagram, decision log, runbook, cost per 1,000 questions | No | Day 14 |

## How each lesson works

1. Read the lesson note: the *why* comes before the code.
2. Read the code it points to; every module starts with a docstring explaining its job.
3. Run it, then run the tests.
4. Do the exercises (small changes that make you touch the code).
5. Answer the interview questions out loud in under 60 seconds each.

## Status

- [x] Lesson 0 – architecture and setup (Azure part is your homework)
- [x] Lesson 1 – extraction and chunking
- [ ] Lesson 2 – Document Intelligence and embeddings
- [ ] Lesson 3 – Azure AI Search
- [ ] Lesson 4 – RAG answer with citations
- [ ] Lesson 5 – the agent
- [ ] Lesson 6 – evaluation
- [ ] Lesson 7 – API, Docker, CI
- [ ] Lesson 8 – production
- [ ] Lesson 9 – audit-ready docs
