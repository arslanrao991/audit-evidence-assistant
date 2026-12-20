# Lesson 0: Architecture and setup

## What we are building

An assistant that answers questions over audit and tax documents (firm
methodology manuals, ISA standards, FBR tax guides) and **cites the document,
section and page** for every claim. It is a small copy of what the KPMG AI
Office builds for Tax and Audit teams.

## The two halves of every RAG system

```
 INGESTION (offline, batch)                        QUESTION TIME (online, per request)
 ─────────────────────────                         ───────────────────────────────────
 PDFs                                              User question
  │                                                 │
  ▼  Extract      (L1 local, L2 Document Intel.)    ▼  Agent decides to search      (L5)
 Elements: headings, paragraphs, tables             │
  │                                                 ▼  Hybrid search + semantic ranker (L3)
  ▼  Chunk        (L1)                               │   filtered by user's groups     (L8)
 Chunks + metadata (section, page, groups)          ▼
  │                                                Top 5 chunks
  ▼  Embed        (L2, Azure OpenAI)                 │
 Vectors                                            ▼  LLM writes answer with citations (L4)
  │                                                 │
  ▼  Index        (L3, Azure AI Search) ──────────▶ Answer + [doc, section, page]
                                                    │
                     Every step traced ─────────────▶ Application Insights (L8)
                     Every release scored ──────────▶ Golden-set evaluation (L6)
```

**Your data engineering lens:** ingestion is an ETL pipeline. Extraction is
bronze (raw, close to source), chunks are silver (cleaned, conformed, with
metadata), the search index is gold (modelled for the query pattern). Say this
in the interview: it is your strongest card.

## Why each design choice (you will be asked)

| Choice | Why | Alternative and when it wins |
|---|---|---|
| Structure-aware chunking | Audit and tax text is numbered sections and clauses; cutting mid-section mixes two rules into one chunk | Fixed-size chunks for unstructured text like emails |
| Hybrid search (keyword + vector) | Keyword finds "ISA 320" and "section 12(2)"; vectors find "how much misstatement is acceptable" | Vector-only for purely conversational content |
| Semantic ranker on top | Re-orders the top ~50 by actually reading query and chunk together; better precision | Skip when latency budget is tight |
| Page-level citations | Auditors must trace every statement to evidence | None in this domain |
| Agent with tools, not just a fixed pipeline | The model can search twice, or call a calculator for numbers | Fixed workflow when the steps are always the same (often better in audit!) |
| Managed identity, no keys | Keys leak; Entra ID is auditable and revocable | API keys only for a quick local experiment |

## Project layout

```
audit-evidence-assistant/
├── src/audit_assistant/
│   ├── models.py          # data contracts: Element, ExtractedDocument, Chunk
│   ├── tokens.py          # token counting with the embedding model's tokenizer
│   ├── extract/           # file -> ExtractedDocument (local now, Azure in L2)
│   ├── chunking.py        # ExtractedDocument -> list[Chunk]
│   └── ingest.py          # CLI: PDFs -> data/processed/*.chunks.jsonl
├── tests/                 # unit tests: everything that is not the model
├── scripts/               # helpers (sample PDF generator)
├── data/raw/              # your PDFs (git-ignored: may be copyrighted)
├── data/processed/        # pipeline output (git-ignored: regenerated)
└── docs/                  # course, lessons, later the runbook and decision log
```

## Part A: local setup (done for you)

- Python virtual environment in `.venv` (Python 3.14 is what your Mac has).
- Activate it in every new terminal: `source .venv/bin/activate`
- Run tests: `pytest`

> **Heads-up for Lesson 5:** some Azure and agent SDKs lag behind new Python
> releases. If Agent Framework will not install on 3.14, we will install
> [uv](https://docs.astral.sh/uv/) and pin Python 3.12 for the project. That is
> also a good interview point: pin your runtime like you pin model versions.

## Part B: Azure setup (your homework before Lesson 2)

Do this in the portal yourself; it is part of the learning, and account
creation and billing are yours to control. Budget: a few dollars if you delete
things when done.

1. **Azure account.** Sign up for a free account if you don't have one (it
   comes with starter credit). Then in *Cost Management → Budgets* create a
   budget of, say, $20 with an email alert. Production habit: cost guardrails first.
2. **Azure CLI.** Install it ([Microsoft Learn: install on macOS](https://learn.microsoft.com/cli/azure/install-azure-cli-macos)),
   then run `az login`. Our code uses `DefaultAzureCredential`, which picks up
   this login locally and a managed identity in the cloud, so no keys in code.
3. **Resource group.** One group for the whole project, e.g. `rg-audit-assistant`,
   in a region that offers the models you need (East US 2, Sweden Central and
   UK South usually do). One group means one click to delete everything.
4. **Microsoft Foundry project.** In the [Foundry portal](https://ai.azure.com)
   create a project. This creates a *Foundry resource* (the account) and a
   *project* inside it. Note the project endpoint for `.env`.
5. **Deploy two models** in the project:
   - a small chat model (e.g. `gpt-4.1-mini` or a newer mini model your region
     offers). Name the deployment `chat`.
   - `text-embedding-3-small` (1,536 dimensions). Name it `embed`.
   Note the deployment type (Standard / Global Standard) and the
   tokens-per-minute quota; you will be asked about both.
6. **Azure AI Search.** Create a search service in the same resource group.
   The Free tier is enough for learning (small storage, a few indexes). If the
   semantic ranker isn't available on your tier, we will still do hybrid
   search and discuss the ranker.
7. **Permissions (RBAC).** Give *your own user* these roles:
   - On the Foundry resource: **Azure AI User** (or **Cognitive Services OpenAI User**)
   - On the Search service: **Search Index Data Contributor** and **Search Service Contributor**
   This is what "no keys, least privilege" means in practice.
8. Copy `.env.example` to `.env` and fill in the endpoints. Never commit `.env`.

When done, tell me and we start Lesson 2. If anything in the portal looks
different from these steps (Microsoft renames things often), tell me what you
see and we will adjust.

## Interview questions this lesson prepares you for

1. *Draw the architecture of a RAG system on Azure.* (Use the diagram above.)
2. *Why not just put all the documents in the prompt?* Context limits, cost
   and latency scale with tokens, and the model attends worse to the middle of
   very long prompts. Retrieval sends only what matters.
3. *Why managed identity instead of API keys?* No secret to leak or rotate,
   access is tied to an identity you can audit and revoke, RBAC gives least privilege.
4. *What does a Foundry project give you over separate resources?* One place
   for model deployments, agents, evaluations, connections and tracing, with
   shared access control.
