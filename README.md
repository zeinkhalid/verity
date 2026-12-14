# VERITY — Evidence-First Claim Verification & Contradiction Auditing Engine

**VERITY** is a local-first, evidence-enforced AI verification engine over closed document corpora.

Standard RAG and research tools like NotebookLM optimize for fluency — which means they routinely blend conflicting documents without warning, drop critical scope qualifiers (*"in Q1 2025 in EMEA"* → *"globally in 2025"*), swap numeric thresholds, or cite chunks that do not actually entail the claim.

VERITY treats **verification as an enforceable systems problem rather than an LLM prompt**: it decomposes answers — or **any pasted NotebookLM / ChatGPT draft** — into atomic claims, runs cross-document support + counter-evidence retrieval, applies hard deterministic checks (exact character offsets, normalized numbers/units, negation polarity, scope/qualifier drift), scores spans with an independent local NLI cross-encoder, and classifies every claim into a calibrated **5-state verdict taxonomy**:

- **`SUPPORTED`** — Verified verbatim evidence entails the claim with intact numbers and qualifiers.
- **`SCOPE_DRIFT`** — Core fact appears in the corpus, but restricting qualifiers (region, timeframe, severity, cohort, exception) were dropped or broadened.
- **`DISPUTED`** — One source document supports the claim while a *different* source document contradicts it (corpus-level conflict, not a single-doc hallucination).
- **`CONTRADICTED`** — Direct refutation, polarity inversion, or numeric/unit clash against the corpus.
- **`UNSUPPORTED`** — Insufficient evidence in the corpus to establish or refute the claim.

---

## Architecture

```mermaid
flowchart TD
    subgraph UI["Frontend (Next.js + React + TypeScript)"]
        QA["Corpus Q&A Mode"]
        Audit["Audit Any AI Draft Mode"]
        Inspector["Dual-Pane Evidence & Exact-Offset Inspector"]
        Scorecard["Ablation Benchmark Scorecard"]
        Replay["$0 Static Interactive Replay Mode"]
    end

    subgraph API["Backend (Python FastAPI — Single Container)"]
        Ingest["Zero-LLM Ingestion (MD / TXT / Clean PDF)"]
        Decomp["Qualifier-Preserving Atomic Claim Decomposer"]
        Dual["Dual Retriever (BM25 + Dense + Counter-Query)"]
        Det["Deterministic Gates (Offsets, Numbers/Units, Negation, Scope)"]
        NLI["Independent Local NLI Cross-Encoder"]
        Esc["Bounded Ambiguity Escalator (Non-Override)"]
        Policy["5-State Verdict & Abstention Engine"]
    end

    subgraph Storage["Embedded Local Storage (Zero External DBs)"]
        SQLite["SQLite (Canonical Text, Exact Offsets, FTS5 BM25, Float32 Vectors, Audit Runs)"]
    end

    QA --> Decomp
    Audit --> Decomp
    Ingest --> SQLite
    Decomp --> Dual
    Dual --> SQLite
    Dual --> Det
    Dual --> NLI
    Det --> Policy
    NLI --> Esc
    Esc --> Policy
    Policy --> Inspector
    Policy --> Replay
```

---

## Five Hard Verification Invariants (Enforced in Code)

1. **Exact Offset Provenance Invariant:** Every citation must satisfy `canonical_text[start_char:end_char] == verbatim_quote`. Fabricated or paraphrased quotes are programmatically rejected before scoring.
2. **Non-Override Invariant:** When the bounded middle-band LLM adjudicator runs on an ambiguous claim, Python policy code **blocks it from overriding** hard deterministic failures (missing verbatim span, numeric/unit mismatch, negation clash, or dropped qualifier).
3. **Cross-Document Diversity & Counter-Evidence Invariant:** Per-document span caps (`max_per_doc`) paired with a dedicated opposing/exception counter-query prevent a verbose supporting document from crowding out a short contradicting addendum.
4. **Simultaneous Conflict Invariant (`DISPUTED`):** When Doc A entails a claim and Doc B contradicts it, VERITY forces the verdict to **`DISPUTED`** and surfaces both spans side-by-side instead of silently picking one.
5. **Strict Abstention Invariant:** Whenever >50% of claims in a run are `UNSUPPORTED` or `CONTRADICTED`, VERITY triggers `abstention_triggered = true` and displays an explicit unverified-output warning.

---

## Reproducible CLI Ablation Benchmark

Run the full 3-way ablation over 45 hand-labeled adversarial claims across the 3 built-in demo packs (Conflicting Policy Revisions, Disputed ML Pruning Research, Conflicting Technical RFCs):

```powershell
python eval/run_ablation.py
```

Measured results using real local ONNX neural models (`BAAI/bge-small-en-v1.5` dense embeddings + `Xenova/nli-deberta-v3-small` INT8 NLI cross-encoder, running 100% locally on CPU at \$0 API cost):

| Pipeline Variant | Accuracy | Macro-F1 | Conflict Recall | Scope Drift Recall | Hallucination Leak | Offset Provenance |
|---|---:|---:|---:|---:|---:|---:|
| **Naive RAG Baseline** | 68.9% | 63.4% | 88.9% | 0.0% | 0.0% | 100.0% |
| **NLI-Only (No Counter / No Det Gates)** | 68.9% | 63.4% | 88.9% | 0.0% | 0.0% | 100.0% |
| **VERITY (Full Local Neural Engine)** | **82.2%** | **82.5%** | **88.9%** | **66.7%** | **0.0%** | **100.0%** |

Full per-class precision/recall/F1 metrics and unfiltered failure cases are written to `eval/results/latest_report.json` and rendered inside the **Benchmark Scorecard** tab.

---

## Quickstart

### 1. Local Development (Python + Node)

```powershell
# Backend (FastAPI + SQLite FTS5 + Verification Engine)
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -v
uvicorn app.main:app --reload
```

In a second terminal:

```powershell
# Frontend (Next.js Dual-Pane Evidence Inspector)
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` — the UI automatically detects the local backend (`Live Engine`) and lets you load any of the 3 adversarial packs in one click, edit AI drafts, run Corpus Q&A, or upload your own `.md`, `.txt`, and text-extractable `.pdf` files.

### 2. Full-Stack Docker Compose

```powershell
cp .env.example .env
# Add GEMINI_API_KEY in .env (or use `--profile ollama` for 100% offline LLM fallback)
docker compose up --build
```

### 3. \$0 Static Interactive Replay Deployment (Vercel / GitHub Pages)

To share a live interactive showcase without hosting a backend:

```powershell
python eval/run_ablation.py
cd frontend
set NEXT_PUBLIC_REPLAY_MODE=true
npm run build
# Deploy frontend/out/ directly to Vercel, Netlify, or GitHub Pages
```

---

## Honest Known Limitations

- **Scanned / Image-Only PDFs:** Intentionally rejected with HTTP 422 (`ScannedPDFError`) rather than running noisy OCR that corrupts exact character offsets.
- **Multi-Hop Synthesis (3+ Sentences):** Single-span NLI scoring is strongest on 1–2 sentence provenance; complex cross-document multi-hop chains rely on bounded escalation or can be missed when intermediate bridge facts are not co-retrieved.
- **Heuristic vs. Neural NLI Backends:** The zero-download heuristic NLI fallback enables fast offline CI and instant local runs, while full neural NLI (`DeBERTa-v3`) is recommended for paraphrased scientific or legal prose.
- **Subtle Hedging & Implicit Tone:** Deterministic qualifier gates catch explicit temporal, regional, severity, and conditional drops (`Q1`, `EMEA`, `P0`, `unless`, `in vitro`), but subtle epistemic hedging (*"suggests"* vs. *"demonstrates"*) remains an active area for Phase 2.

---

## Project Structure

- `backend/` — FastAPI app, deterministic normalizer & offset chunker, atomic SQLite FTS5 + float32 vector store, OpenAI-compatible LLM adapter (Gemini default + Ollama fallback), dual counter-evidence retriever, deterministic gates, NLI scorer, 5-state verdict engine, and 26 automated tests.
- `frontend/` — Next.js + React + TypeScript Dual-Pane Evidence Inspector, Benchmark Scorecard, and Static Interactive Replay Mode.
- `demo_packs/` — 3 preloaded adversarial multi-document corpora + flawed NotebookLM-style drafts.
- `eval/` — 45-claim labeled adversarial dataset, reproducible CLI ablation harness, benchmark report, and exported replay bundles.
