# Forensic Financial Intelligence Suite 🕵️‍♂️📈

A longitudinal RAG engine that acts as an AI Forensic Auditor. It digests 10+ years of dense SEC filings (10-Ks, letters, footnotes) using a dual-lane temporal embedding engine to perform cross-entity benchmarking, anomaly detection, and promise-vs-reality forensic tracking.

## 🔄 Scenario A: Resuming on your Current Laptop
*Because you have already ingested PDFs into Qdrant/Postgres locally via Docker volumes, your data is completely saved. You only need to wake the system back up.*

### 1. Wake up the Databases
Open Docker Desktop to ensure the Docker Engine is running, then run:
```bash
docker compose up -d
```
*(This instantly restores Qdrant, PostgreSQL, and Redis with all your saved documents).*

### 2. Start the Backend API
In a new terminal window:
```bash
source .venv/bin/activate
export $(grep -v '^#' .env | xargs)
uvicorn api.main:app --reload --port 8000
```

### 3. Start the Celery Worker
In a second terminal window:
```bash
source .venv/bin/activate
export $(grep -v '^#' .env | xargs)
celery -A workers.celery_app worker --loglevel=info
```

### 4. Start the Frontend UI
In a third terminal window:
```bash
cd frontend
npm run dev
```
Navigate to `http://localhost:5173` in your browser. All your previously indexed companies will be right there!

---

## 🚀 Scenario B: Running on a Brand New Device
*Since Qdrant and Postgres databases are stored locally, moving to a new computer means you need to install dependencies, set up your keys, and re-ingest the PDFs.*

### 1. Initial Setup
```bash
# Clone your repository
git clone https://github.com/Nithesh-2106/Forensic_Financial_Suite.git
cd Forensic_Financial_Suite

# Setup Python Virtual Environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Setup Frontend
cd frontend
npm install
cd ..
```

### 2. Add API Keys
Create a file named `.env` in the root folder, and paste your keys:
```env
OPENAI_API_KEY=sk-proj-...
COHERE_API_KEY=...
QDRANT_URL=http://localhost:6333
DATABASE_URL=postgresql+asyncpg://fis:fis@localhost:5432/fis_db
REDIS_URL=redis://localhost:6379/1
```

### 3. Spin up the Databases
You will need Docker Desktop installed on the new machine.
```bash
docker compose up -d
```

### 4. Re-Ingest Documents (Required for new machines)
You'll need to run the startup commands (API, Celery, Frontend) exactly as shown in **Scenario A**. Once the UI is running, you must either:
1. Use the **Upload Reports** tab in the UI to drag and drop PDFs to recreate the database.
2. Run the bulk ingestion script from the terminal: `python bulk_ingest.py`

---

## 🛠️ Tech Stack & Superpowers
* **Language/Framework:** Python (FastAPI), TypeScript (React)
* **Databases:** Qdrant (Semantic Vectors), PostgreSQL (Metadata), Redis (High-speed KPI cache)
* **AI Pipelines:** Celery (Asynchronous distributed processing so the UI never blocks)
* **Architectural Superpower:** Dual-lane PDF splitting. We separate flat narrative text from dense quantitative tables and hit them with distinct reranking and AI analysis logic to eliminate LLM hallucinations on numbers.
