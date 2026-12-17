# Invoice LLM Analyzer

Extract supplier invoices with Gemini, check them automatically, and let a human review only what looks wrong.

**[Live demo](https://invoice-llm-analyzer.vercel.app/)** (protected by a demo passphrase) · [Architecture](docs/architecture.md) · [Deployment guide](docs/deploy.md)

![Invoice list](docs/images/invoice-llm-hero.jpg)

## What it does

1. **Upload** a supplier invoice (PDF, PNG or JPG, in French or English).
2. **Extract.** One Gemini call returns structured fields: supplier (name, VAT number, SIRET), invoice number, dates, currency, totals and every line item.
3. **Check.** Deterministic Python rules catch what the model can get wrong:
   - line sum vs. subtotal, and subtotal + VAT vs. total
   - valid dates (due date after issue date), known currency
   - VAT number and SIRET format (including the Luhn checksum)
   - possible duplicates (same supplier and invoice number)
4. **Match.** pgvector links the supplier to a known one and puts each line in an accounting category.
5. **Review.** Invoices that pass every check wait for approval. The others go to **"To review"** with the reason. When a total is unreadable (a stain, a torn corner), the reviewer gets a suggested value to apply with one click.
6. **Export** approved invoices as CSV or JSON.

| Invoice detail | Human review |
| --- | --- |
| ![Invoice detail](docs/images/invoice-llm-detail-view.jpg) | ![Human review](docs/images/invoice-llm-validation.jpg) |

## Results

Measured on synthetic invoices with known ground truth (`gemini-3.5-flash-lite`, prompt v1). Full reports are in [`evals/baselines/`](evals/baselines).

**Extraction accuracy, hard set** (24 invoices: 12 FR, 12 EN, 12 degraded scans, multi-page invoices and reading traps)

| Fields | Clean | Scans | Multi-page | Reading traps |
| --- | --- | --- | --- | --- |
| Supplier | 100 % | 97 % | 100 % | 100 % |
| Invoice number and date | 100 % | 100 % | 100 % | 100 % |
| Totals and currency | 100 % | 100 % | 100 % | 100 % |
| Line items | 100 % | 99 % | 99 % | 100 % |

**"To review" detection:** 100 % precision and 100 % recall on trap invoices (wrong totals, missing fields, hidden values).

**Supplier and category matching (recall@1)**

| Method | Suppliers | Categories |
| --- | --- | --- |
| Full-text only | 88 % | 71 % |
| Vectors only | 100 % | 97 % |
| Hybrid (RRF) | 100 % | 94 % |

**Agent vs. pipeline.** A tool-calling agent (v2) was compared with the single-call pipeline (v1) using paired bootstrap confidence intervals. It was not better on any field group and used 5.5× more input tokens, so **v1 stays in production**. Details: [`week3_v1_v2.md`](evals/baselines/week3_v1_v2.md).

> These numbers describe a synthetic dataset, not real-world quality. Testing on anonymized real invoices is the next step.

## Architecture

```
Next.js (Vercel) ──> FastAPI (Railway) ──> Gemini (extraction, embeddings)
  upload, review       jobs, checks,   └──> Supabase: Postgres + pgvector
                       matching

Evals: synthetic invoices ──> harness ──> local Postgres + pgvector (Docker)
```

- The browser never sees a secret. Next.js talks only to FastAPI, and only FastAPI holds the Gemini and Supabase keys.
- No orchestration framework: the `google-genai` SDK is used directly.
- Evals run on a local database, never on production.

| Layer | Stack |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS |
| API | Python 3.12, FastAPI, Pydantic, psycopg 3 |
| AI | Gemini (`gemini-3.5-flash-lite`), `gemini-embedding-2` (768 dimensions) |
| Data | PostgreSQL + pgvector (HNSW), hybrid search with Reciprocal Rank Fusion |
| Infra | Docker, Railway, Vercel, Supabase, uv workspace |

## Repository layout

| Path | Contents |
| --- | --- |
| [`web/`](web) | Next.js review screen: list, upload, review, export |
| [`api/`](api) | FastAPI app, extraction pipeline, checks, matching, agent (v2) |
| [`evals/`](evals) | Synthetic invoice generator, eval harness, run comparison, baselines |
| [`supabase/migrations/`](supabase/migrations) | SQL schema, shared by local and production |
| [`docs/`](docs) | Architecture and deployment guide |

## Run it locally

**Requirements:** Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 20+, Docker, a [Gemini API key](https://aistudio.google.com/apikey).

> On the Gemini free tier, send **synthetic invoices only**: Google may use free-tier inputs to improve its products.

**1. Database and API**

```bash
cp .env.example .env              # fill in GEMINI_API_KEY and API_TOKEN
uv sync
docker compose up -d db           # Postgres + pgvector on port 54329
uv run python -m invoice_api.migrate
uv run python -m invoice_api.seed # accounting categories
uv run uvicorn invoice_api.app:app --env-file .env   # http://localhost:8000
```

**2. Frontend**

```bash
cd web
cp .env.example .env.local        # same API_TOKEN as the API, plus DEMO_PASSPHRASE
npm install
npm run dev                       # http://localhost:3000
```

**3. Tests**

```bash
uv run pytest                     # unit tests, no API calls
uv run pytest -m live             # also calls the real Gemini API (uses quota)
```

## Run the evals

```bash
uv run python -m invoice_evals.run --data evals/data/week3                  # pipeline v1
uv run python -m invoice_evals.run --data evals/data/week3 --pipeline v2    # agent
uv run python -m invoice_evals.compare --data evals/data/week3 --a <run A> --b <run B>
uv run python -m invoice_evals.retrieval_eval --data evals/data/week2       # matching recall@k
```

`compare` reports each run's accuracy with a 95 % Wilson interval and says "B is better" only when the whole paired bootstrap interval is above zero.

## Roadmap

- [ ] Final test on about 20 anonymized real invoices
- [ ] MCP server so an MCP client (Claude Desktop) can list and open invoices
- [ ] Regression evals in CI that block a pull request when a score drops
- [ ] Supabase Storage for uploaded files in production
