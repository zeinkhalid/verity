# *ve*rity — Evidence-First Editorial Study & Writing Workspace

**verity** is a local-first, full-stack student study and writing workspace built around a single engineering principle: **every AI-generated study answer, practice quiz, flashcard, and exam sheet must be traceable to the exact character span in your uploaded course materials — and must flag when two readings disagree.**

---

## 1. The Problem (Case Study Context)

Students increasingly rely on general-purpose AI tools (ChatGPT, NotebookLM, generic PDF summarizers) to cram for exams and polish essays. Those tools fail students in four repeatable ways:

1. **Silent Source Blending:** When lecture slides and a textbook contradict each other (e.g., *"20-minute naps restore recall"* vs. *"naps under 30 minutes showed no recovery after full sleep deprivation"*), standard RAG smoothly merges both without warning.
2. **Dropped Scope Qualifiers:** Summarizers turn restricted claims (*"in mild fatigue"*, *"in Q1 2025 EMEA"*, *"for adults aged 18–25"*) into sweeping generalizations that cause wrong exam answers.
3. **Unverifiable Quizzes & Flashcards:** Generic AI quiz generators invent plausible-sounding trivia instead of locking questions to what the professor actually taught.
4. **Black-Box "AI Detectors" & Sloppy Humanizers:** Commercial "AI detectors" falsely accuse students with opaque probability scores instead of showing measurable writing patterns (sentence rhythm, lexical variety, clichés).

---

## 2. What **verity** Delivers

Designed with a calm, minimalist **editorial light aesthetic** (`#FAF9F6` Warm Off-White, `#F3F1EC` Soft Linen, `#1E221A` Deep Forest-Charcoal, `#4A5D4E` Editorial Sage) and clean sans-serif reading ergonomics, **verity** unifies five student workflows over one verifiable local backend:

- **Multimodal Course Ingestion:** Upload **PowerPoint (`.pptx`, including speaker notes)**, **PDF (`.pdf`)**, **Word (`.docx`)**, **Markdown/Text/CSV**, **lecture audio/video (`.mp3`, `.wav`, `.m4a`, `.mp4`, `.mov`, `.webm`)**, **whiteboard/slide photos (`.png`, `.jpg`, `.webp`)**, **YouTube lecture URLs** (instant captions + Gemini video fallback), and **web articles**.
- **Ask Notes (Multi-Turn Verified Tutor):** Ask unlimited follow-ups across your full readings (with 1-click exam chips like *Most likely on exam* and *Find reading conflicts*). Powered by **Gemini 4 Hydrogen** via the official `google-genai` **Interactions API** with automatic circuit-breaker failover to **Gemini 3.5 Flash-Lite**. Every sentence carries a clickable verification badge (`Verified`, `Sources Disagree`, `Missing Context`, `Contradicts Source`, `Not in Sources`) linked to exact character offsets in the Source Reader.
- **Practice Exam + Weak-Spot Drill + Feynman "Explain-It-Back" Mode:**
  - **Multiple Choice Exam Mode:** Choose **5 / 10 / 15** Bloom's-taxonomy conceptual questions with realistic exam traps, keyboard shortcuts (`1–4` / `Enter`), Exam Readiness score (`%`), missed-question source links, and 1-click **`Drill Missed Only`** weak-spot loop.
  - **Feynman Explain-It-Back Grader:** Teach a concept *from memory* without peeking — **verity** scores your recall (`0–100`), highlights what you nailed, flags missed exam thresholds/exceptions, corrects inaccuracies with exact source citations, and reveals an A+ source-grounded model answer.
- **3D Spaced-Repetition Flashcards (SM-2) + Anki Export:** Active-recall flashcards with 3D flip (`Space`), **Shuffle**, **SM-2 Spaced Repetition (`Again / Hard / Good / Easy`, keys `1–4`)**, **All / Due / Learning** filters, exact source links, and **1-click Export Anki `.csv`**.
- **Full-Document Exam Study Sheet + PDF/Markdown Export:** Evenly samples the entire length of every reading to produce a verified exam reviewer, with **Export `.md`** and **Print / Save PDF**.
- **Writing Studio (Honest Stylometric Checker & Diagnostic Polisher):** Transparent `0–100` Naturalness Score measuring sentence-length burstiness, Guiraud lexical diversity, passive voice rate, repetitive openers, and exact-offset AI clichés — feeding exact diagnostics into a **Natural / Academic / Concise** voice polisher with Before → After scoring.
- **Private Accounts & Dual Storage (SQLite Local + Neon PostgreSQL Cloud):** Built-in salted `scrypt` + HS256 JWT auth and **Google OAuth**, responsive **mobile 3-pane switcher**, and automatic **PostgreSQL (`VERITY_DATABASE_URL`)** persistence for cloud deployments (with zero-config SQLite locally).
- **60-Second Apple-Style Motion Studio (`/promo`):** Built-in 8-act interactive motion ad at `/promo` with Web Audio soundtrack and 1080p `16:9` / `9:16` MP4 export pipeline (`scripts/render_promo_mp4.py`).

---

## 3. System Architecture

```mermaid
flowchart TD
    subgraph UI["Frontend — Next.js 15 + React 19 + TypeScript + Tailwind"]
        Auth["Email / Password & Google OAuth"]
        Sidebar["Classes, Multimodal Uploader (+ File / + Link / + Paste) & Saved Notes"]
        Tabs["5 Study Modes: Ask Notes · Practice Quiz · 3D Flashcards · Study Sheet · Writing Studio"]
        Reader["Source Reader (Exact-Offset Highlight & Conflict Callouts)"]
        Export["1-Click Exports (Print/PDF · Markdown · Anki CSV)"]
    end

    subgraph API["Backend — Python FastAPI"]
        Ingest["Multimodal Ingestion (PyMuPDF · python-pptx · python-docx · YouTube Captions · Gemini 4 Hydrogen Media Transcription)"]
        Hybrid["Hybrid Retriever (SQLite FTS5 BM25 + bge-small Dense RRF + Per-Doc Diversity Cap)"]
        Verify["Verification Pipeline (Claim Decomposer → Dual Support/Counter Search → Deterministic Gates → Local ONNX DeBERTa NLI → 5-State Policy Engine)"]
        Study["Source-Locked Quiz & Flashcard Generator"]
        Write["Stylometric Writing Analyzer & Natural Voice Polisher"]
    end

    subgraph Storage["Zero-Ops Local Persistence"]
        SQLite["SQLite WAL (Users, Workspaces, Canonical Docs, Exact-Offset Chunks, FTS5 Index, Float32 Embeddings, Audit Runs, Quizzes, Flashcards, Notes)"]
    end

    Auth --> API
    Sidebar --> Ingest
    Ingest --> SQLite
    Tabs --> Verify
    Tabs --> Study
    Tabs --> Write
    Verify --> Hybrid
    Study --> Hybrid
    Hybrid --> SQLite
    Verify --> Reader
    Study --> Reader
    Tabs --> Export
```

---

## 4. Five Hard Verification Invariants (Enforced in Code)

1. **Exact Offset Provenance:** Every stored chunk and cited span must satisfy `canonical_text[start_char:end_char] == verbatim_quote`. Fabricated or paraphrased quotes are programmatically rejected before scoring.
2. **Non-Override Policy:** Optional bounded ambiguity escalation is **blocked in Python policy code** from overriding hard deterministic failures (missing span, numeric/unit mismatch, negation clash, or dropped scope qualifier).
3. **Cross-Document Diversity & Counter-Evidence:** Per-document span caps (`max_per_doc`) paired with a counter-evidence query prevent a long supporting document from drowning out a short contradicting reading.
4. **Simultaneous Conflict Detection (`DISPUTED`):** When Source A entails a claim and Source B contradicts it, **verity** forces `DISPUTED` and presents both verbatim passages side-by-side.
5. **Strict Abstention Guard:** When >50% of claims in a run are `UNSUPPORTED` or `CONTRADICTED`, `abstention_triggered = true` flags the response explicitly.

---

## 5. Reproducible Local Neural Ablation Benchmark

Evaluated over **45 hand-labeled adversarial claims** (`eval/datasets/adversarial_benchmark.json`) using real local CPU ONNX models (`BAAI/bge-small-en-v1.5` dense embeddings + `Xenova/nli-deberta-v3-small` INT8 NLI cross-encoder, running at \$0 inference cost):

```powershell
python eval/run_ablation.py
```

| Pipeline Variant | Accuracy | Macro-F1 | Conflict Recall | Scope Drift Recall | Hallucination Leak | Offset Provenance |
|---|---:|---:|---:|---:|---:|---:|
| **Naive RAG Baseline** | 68.9% | 63.4% | 88.9% | 0.0% | 0.0% | 100.0% |
| **NLI-Only (No Counter / No Det Gates)** | 68.9% | 63.4% | 88.9% | 0.0% | 0.0% | 100.0% |
| **verity (Full Local Neural Engine)** | **82.2%** | **82.5%** | **88.9%** | **66.7%** | **0.0%** | **100.0%** |

- **+19.1 pts Macro-F1** over Naive RAG with **0.0% hallucination leak** and **100.0% exact character-offset provenance**.
- Full per-class precision/recall/F1 metrics and unfiltered error cases are saved in `eval/results/latest_report.json`.

---

## 6. Local Quickstart

### Prerequisites
- Python 3.11+ (tested on Python 3.13)
- Node.js 20+ (tested on Node 24)
- Optional `.env` in the repo root:
  - `GEMINI_API_KEY=...` (for Gemini study generation, writing polish, and audio/video/image transcription)
  - `VERITY_GOOGLE_CLIENT_ID=...` (optional free Google Sign-In OAuth Client ID for `http://localhost:3000`)

### Terminal 1 — Backend (FastAPI + SQLite + Local ONNX Models)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[ml,dev]"
pytest -v
uvicorn app.main:app --reload
```
Backend runs on `http://localhost:8000`.

### Terminal 2 — Frontend (Next.js 15 Editorial Workspace)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`, create an account (or sign in with Google), and start uploading lecture PDFs, PowerPoint decks, audio/video recordings, or YouTube links.

### Cloud Deployment & Persistent Database (Vercel + Render + Free Neon Postgres)
- **Live Demo:** `https://verity-alpha-wheat.vercel.app` (and 60s Motion Ad Studio at `/promo`)
- **Same-Origin Proxy:** Next.js rewrites `/backend/*` → `NEXT_PUBLIC_API_URL/*` so browsers with strict tracker shields (Brave, Safari) never block cross-origin API calls.
- **Permanent Cloud Storage (3-Minute Neon Setup):**
  1. Create a free PostgreSQL database at [neon.tech](https://neon.tech) and copy the connection string (`postgresql://user:pass@host/neondb?sslmode=require`).
  2. In Render → `verity-api` → **Environment**, add `VERITY_DATABASE_URL` with that URI and save.
  3. On boot, **verity** automatically switches from ephemeral SQLite to `PostgresStore` (native `tsvector` + GIN full-text search + NumPy dense cosine retrieval) and reports `"storage": "postgres"` at `/health`.

### 90-Second Portfolio Live Demo Script
1. **0:00–0:20 (Hook):** Sign in with Google → load *BIO 201 · Sleep & Memory* (or upload a real `.pptx`). Show how **verity** keeps all sources inspectable on the right.
2. **0:20–0:45 (Core Differentiator):** In **Ask Notes**, click *Find reading conflicts*. Click a highlighted `Sources Disagree` badge — the Source Reader snaps side-by-side to *Lecture 04* vs. *Chen & Patel Study* with exact character-offset highlighting.
3. **0:45–1:10 (Exam Weapons):** Switch to **Practice Quiz → Explain Back (Feynman)**, type a short explanation from memory, and hit **Grade My Recall** to show the `0–100` score + missed exam details linked to exact quotes. Then flash **SM-2 Flashcards** (`Again / Hard / Good / Easy`) + Anki export.
4. **1:10–1:30 (Writing Studio & Benchmarks):** Paste a robotic AI paragraph into **Writing** → show transparent burstiness & cliché flags → click **Polish** to show the live Naturalness jump (`14 → 73`, `0` clichés).

---

## 7. Honest Engineering Limitations

- **Scanned / Image-Only PDFs:** Rejected with HTTP `422` (`ScannedPDFError`) rather than running noisy OCR that breaks exact character-offset guarantees (students can upload slide/whiteboard images as `.png`/`.jpg` instead).
- **Stylometric Writing Checker:** Measures transparent, reproducible linguistic features (burstiness, lexical variety, clichés, passive voice) rather than claiming scientifically unreliable "AI authorship proof."
- **Multi-Hop Synthesis (3+ Sentences):** Sentence-level NLI scoring is strongest on 1–2 sentence provenance; complex multi-hop reasoning across distant paragraphs can still require manual inspection in the Source Reader.

---

## 8. Repository Layout

- `backend/app/` — FastAPI server, scrypt/JWT/Google auth, multimodal ingestion (`normalizer.py`, `multimodal.py`, `chunker.py`), atomic SQLite FTS5 + vector store, hybrid dual retriever, deterministic gates, ONNX DeBERTa NLI scorer, verdict engine, quiz/flashcard generator, and stylometric writing studio.
- `backend/tests/` — **36 automated tests** covering exact offsets, multimodal PPTX/DOCX/CSV/audio/video/YouTube ingestion, SSRF guards, deterministic gates, verification invariants, auth isolation, quizzes, flashcards, and writing analysis.
- `frontend/src/` — Next.js 15 + React 19 + TypeScript editorial workspace (`page.tsx`, `AuthScreen.tsx`, `PracticeQuizPane.tsx`, `FlashcardsPane.tsx`, `SourceReaderPane.tsx`, `WritingStudioPane.tsx`, `VerityWordmark.tsx`, and 1-click export utilities).
- `demo_packs/` — Relatable academic (`BIO 201 · Sleep & Memory`) and adversarial multi-document packs.
- `eval/` — 45-claim adversarial dataset, reproducible CLI ablation script, and benchmark results.
