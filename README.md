# NEXUS INTEL — Autonomous AI Relationship Intelligence Agent

An autonomous AI relationship research and intelligence platform built for enterprise sales and strategic account development. Starting from a company name, target executive (or generic role such as `"Current CEO"`), and title, the agent verifies the executive, searches public web/governance/news sources, resolves entities, checks overlapping career tenures, and recursively expands a persistent, interactive relationship map.

## Production Architecture

- **Unified Deployment (`Dockerfile` / `backend/wsgi.py`)**: Gunicorn (`gthread` worker, 16 threads) serves both the compiled React + TypeScript + Vite SPA (`frontend/dist`) and the Flask REST + Server-Sent Events (SSE) API over a single HTTPS origin.
- **Persistent Graph Storage (`backend/database.py`)**: Supports **PostgreSQL** (`DATABASE_URL`) and **SQLite WAL** (`RELATIONSHIP_AGENT_DB` / `/data/relationship_intel.db`), with automatic schema initialization, session-level isolation (`X-Session-Id` / `nexus_session`), protected verified demo accounts (`is_demo=1`), and automatic interrupted-job recovery on restart.
- **Autonomous AI Engines (`backend/agent/`)**:
  - `ResearchPlanner`: Multi-category search planning across Categories A–F (`current_company`, `board`, `investor_parent`, `career_former`, `education_institutional`, `public_social`).
  - `SearchDiscoveryEngine`: Concurrent live discovery via DuckDuckGo, Google News RSS, Wikipedia API, direct corporate website crawling, and optional Tavily/Serper keys.
  - `EntityResolutionEngine`: Alias/initial resolution with organization-overlap homonym protection.
  - `RelationshipExtractionEngine`: Server-side Gemini / OpenAI JSON synthesis with automatic deterministic NLP extraction fallback.
  - `EvidenceVerificationEngine`: Source reliability scoring, overlapping tenure verification, and title conflict detection.
  - `ContactDiscoveryEngine`: Extracts published business contact channels and explicitly labels inferred corporate email formats as unverified.
  - `RecursiveResearchEngine`: Priority-queue recursive expansion (`level_1`, `level_2`, `level_3`, `deep`) with pause, resume, node expansion, and SSE + polling fallback.
- **Security & Public Protections (`backend/security.py`)**: SSRF protection blocking private/loopback/metadata IPs, sliding-window rate limiting, concurrent job limits, prompt-injection sanitization, security response headers, and locked server-side API credentials (`ALLOW_RUNTIME_KEY_EDIT=false`).

## Hosting & Deployment

### Option A: Render (Recommended Free / Low-Cost Docker Blueprint)
1. Push this repository to GitHub.
2. In Render, click **New → Blueprint** and select the repository (`render.yaml` is pre-configured).
3. Add a PostgreSQL database (or attach a Persistent Disk at `/data` on Starter plan) and set `DATABASE_URL` (and optional `GEMINI_API_KEY` / `OPENAI_API_KEY` / `TAVILY_API_KEY`).

### Option B: Railway (Docker + Persistent Volume)
1. Connect the GitHub repository in Railway (`railway.toml` and `Dockerfile` are pre-configured).
2. Add a Volume mounted at `/data` (or attach Railway PostgreSQL `DATABASE_URL`).
3. Deploy — `/api/health` is checked automatically.

## Local Development & Testing

```powershell
# Build frontend production bundle
cd frontend
npm install
npm run build
cd ..

# Run all unit, API, and security tests
python -m unittest discover -s tests -v

# Start server locally
python -m backend.app
```

Open `http://127.0.0.1:5000`.
