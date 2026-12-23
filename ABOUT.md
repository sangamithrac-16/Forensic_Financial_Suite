# Forensic Financial Intelligence Suite 🕵️‍♂️📈
**Advanced Longitudinal RAG Engine for SEC Filings**

---

## 📖 The Vision
The **Forensic Financial Intelligence Suite** is a highly specialized AI application designed to act as an autonomous corporate auditor. Modern language models struggle with long-term financial math and trend hallucination. To solve this, our suite ingests a decade of SEC footnotes and letters, separates narrative promises from hard mathematical realities, and uses a multi-engine architecture to run high-fidelity benchmarks, anomaly detection, and "Promise vs. Reality" cross-references.

## 🏗️ End-to-End Architecture Flow

1. **Ingestion & Parallel Deduplication:** Users upload 10-K PDFs. Celery workers immediately hash them (SHA-256) to prevent duplication. The pages are parsed gracefully to strip header/footer noise.
2. **Dual-Lane Routing:** A custom splitting algorithm detects whether a chunk of text is narrative (paragraphs) or tabular (financial numbers). They are embedded using OpenAI's `text-embedding-3-large` and routed to completely isolated vector collections in Qdrant.
3. **Intent Detection:** When the user types a query (e.g., *"What is Apple's revenue trend from 2018 to 2022?"*), a lightning-fast `gpt-4o-mini` gatekeeper classifies the intent. It knows instantly if it should boot up the `TemporalEngine`, `PeerEngine` (for comparisons), or `PivotEngine` (for strategic shifts).
4. **Domain-Aware Peer Inference:** If the user asks for a comparison but doesn't specify a competitor, the backend utilizes an intelligent PostgreSQL-backed domain dictionary to automatically pair the company with an active index rival (e.g., Puma and Nike).
5. **Reranking & Context Assembly:** The Top 50 vector-matching chunks are pulled and run through the **Cohere Reranker** AI model. The reranker algorithmically discards weak chunks and only permits the Top 15 most accurate paragraphs through.
6. **AI Synthesis & Visualization:** `gpt-4o` generates the final text. During generation, the backend intercepts numerical time-series or peer data dynamically and streams a custom Server-Sent Events (SSE) `chart_data` packet, commanding the React frontend to build inline Recharts (bar/line charts) beneath the answer.

---

## 🛠️ Tech Stack

### 🧠 AI & Core Engines
- **OpenAI (`gpt-4o`, `gpt-4o-mini`):** Heavy synthesis, anomaly reasoning, and low-latency intent classification.
- **Cohere Rerank API:** Semantic re-scoring to eliminate context dilution and hallucinations.
- **OpenAI Embeddings (`text-embedding-3-large`):** Generating vectors for semantic similarity.

### 💾 Storage & Data Layer
- **Qdrant:** Highly optimized Vector Database for RAG searching. (Runs on Docker).
- **PostgreSQL:** Relational database recording document states, auditing sessions, and telemetry log data. 
- **Redis:** Used as the message broker for Celery, and acts as a strict 7-day memory cache for explicit KPI data to guarantee numbers never jump between runs.

### ⚙️ Backend (Python)
- **FastAPI:** Lightning fast, fully asynchronous web server parsing SSE streaming.
- **Celery:** Offloading PDF parsing to separate CPU cores so the web UI stays responsive.
- **pdfplumber:** Structural table-aware PDF extraction.

### 🖥️ Frontend (React & TypeScript)
- **React (Vite):** Blazing fast Single Page Application (SPA).
- **TailwindCSS:** Driving the premium, glassmorphism-inspired dark mode UI.
- **Recharts:** Used perfectly for rendering financial temporal line charts and benchmarking bar datasets seamlessly inside AI chat streams.

---

## 📂 File Structure

```text
longitudinal-rag/
│
├── api/
│   ├── main.py                     # FastAPI entry point
│   └── routes/                     # Endpoints for SSE query streaming, forensics, and DB metadata
│
├── engine/
│   ├── intent_classifier.py        # OpenAI lightweight NLP gatekeeper
│   ├── reranker.py                 # Cohere context refinement
│   ├── synthesizer.py              # Final prompt assembly and SSE chart generator
│   └── peer/temporal/pivot_.py     # Specialized engines targeting specific vector clusters
│
├── frontend/                       # React / Vite Application
│   ├── src/
│   │   ├── pages/
│   │   │   ├── QueryEngine.tsx     # SSE chat interface with Recharts injection
│   │   │   ├── ForensicAuditor.tsx # Promise vs Reality dashboard with live AI flags
│   │   │   ├── FinancialDashboard.tsx # Historical metrics view and Redis-cached KPIs
│   │   │   └── Upload.tsx          # Drag-and-drop document interface
│   │   ├── components/             # Reusable UI (Sliders, Citations, Comboboxes)
│   │   └── store/                  # Client-side state
│   ├── tailwind.config.js          # Custom brand tokens and animations
│   └── package.json
│
├── ingestion/
│   ├── chunker.py                  # Chunking mathematics (Recursive/Sentence boundaries)
│   ├── deduplicator.py             # SHA-256 hash checking against Postgres
│   ├── embedder.py                 # Pushing data mathematically into Qdrant
│   └── pdf_extractor.py            # Splitting Narrative vs Tables
│
├── store/
│   ├── postgres_store.py           # SQL Alchemy schema for Telemetry & Context
│   ├── qdrant_store.py             # Vector connection logic
│   └── redis_cache.py              # Mathematical caching engine for KPIs
│
├── workers/
│   ├── celery_app.py               # Celery configuration
│   └── tasks.py                    # The async PDF worker logic
│
├── docker-compose.yml              # Spins up Qdrant, Postgres & Redis
├── requirements.txt                # Python dependencies
├── bulk_ingest.py                  # CLI mass ingestion tool
└── README.md                       # Startup & execution instructions
```
