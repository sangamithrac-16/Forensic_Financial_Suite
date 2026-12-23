# 🚀 Financial Intelligence Suite: Startup Guide

Follow these steps to relaunch the entire system from a fresh terminal session.

## 1. Start Infrastructure (Databases)
Ensure Docker Desktop is running, then start the database cluster:
```bash
docker-compose up -d
```
*This starts Postgres (SQL), Qdrant (Vectors), and Redis (Cache/Queue).*

## 2. Environment Setup
Navigate to the root directory and activate the virtual environment:
```bash
source .venv/bin/activate
export $(grep -v '^#' .env | xargs)
```

## 3. Launch Backend API
In a **new terminal tab** (with environment activated):
```bash
uvicorn api.main:app --reload --port 8000
```
*Accessible at: http://localhost:8000*

## 4. Launch AI Workers (Async Processing)
In a **new terminal tab** (with environment activated):
```bash
celery -A workers.celery_app worker --loglevel=info --concurrency=4
```

## 5. Launch Frontend Dashboard
In a **new terminal tab**:
```bash
cd frontend
npm run dev
```
*Dashboard accessible at: http://localhost:5173/dashboard*

---

### 💡 Troubleshooting Tips
- **Port 8000 already in use?** Run `lsof -ti :8000 | xargs kill -9`.
- **Worker not picking up tasks?** Ensure Redis is healthy with `docker ps`.
- **Missing Data?** Ensure you choose "JOHNSON" or "APPLE" and click "Refresh Health Data".
