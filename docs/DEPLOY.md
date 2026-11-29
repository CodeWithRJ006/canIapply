# CanIApply: Production Deployment Guide

This guide provides click-by-click instructions for deploying CanIApply to production using **Neon** (Postgres 16 + pgvector), **Render** (API Docker service), **Vercel** (Vite frontend with reverse proxy), and **GitHub Actions** (daily cron ingestion pipeline).

---

## 1. Database Provisioning (Neon Postgres 16 + pgvector)

1. Sign up or log in at [Neon Console](https://console.neon.tech).
2. Click **Create Project**:
   - **Name**: `caniapply-db`
   - **Postgres version**: `16`
   - **Region**: Choose the region closest to your compute (e.g., `US East (Ohio)` or `EU Central (Frankfurt)`).
3. Open the **SQL Editor** tab in Neon and execute:
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   ```
4. Verify the pgvector extension is active:
   ```sql
   SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';
   ```
5. In the Neon Dashboard, copy the **Connection details** (`Connection string`).
   - Convert the driver to psycopg v3: replace `postgresql://` with `postgresql+psycopg://`.
   - Ensure `sslmode=require` is present in the query parameters.
   - Example:
     ```
     postgresql+psycopg://caniapply_owner:SECRET_PASS@ep-example-123456.us-east-2.aws.neon.tech/caniapply?sslmode=require
     ```

---

## 2. API Deployment (Render Docker Web Service)

1. Sign up or log in at [Render Dashboard](https://dashboard.render.com).
2. Click **New +** $\rightarrow$ **Web Service**.
3. Connect your GitHub repository (`canIapply`).
4. Configure the service:
   - **Name**: `caniapply-api`
   - **Region**: Match the Neon database region.
   - **Language**: `Docker`
   - **Branch**: `main`
   - **Root Directory**: `backend`
   - **Dockerfile Path**: `backend/Dockerfile`
   - **Instance Type**: `Free` (0.1 CPU, 512 MB RAM) or `Starter`
5. Configure **Health Check Path**:
   - `/api/health`
6. Add the following **Environment Variables**:
   | Key | Value | Description |
   | :--- | :--- | :--- |
   | `DATABASE_URL` | `postgresql+psycopg://...` | Neon connection string with psycopg v3 |
   | `LLM_PROVIDER` | `gemini` | Production LLM engine |
   | `LLM_MODEL` | `gemini-2.5-flash` | Production model |
   | `GEMINI_API_KEY` | `AIzaSy...` | Google AI Studio API key |
   | `LLM_RPM` | `10` | Token bucket limiter rate |
   | `LLM_DAILY_CAP` | `500` | Daily spend budget guard |
   | `EMBEDDER` | `fastembed` | Dense embeddings engine |
   | `CORS_ORIGINS` | `["https://<your-app>.vercel.app"]` | Allowed web origins |
   | `GIT_SHA` | `v1.0.0` | Build release identifier |
7. Click **Create Web Service**.
   - Render builds the multi-stage Docker container.
   - During build, the `BAAI/bge-small-en-v1.5` ONNX model weights (67MB) are downloaded into `/app/.fastembed_cache`.
   - Note down the public Render URL: `https://caniapply-api.onrender.com`.

---

## 3. Frontend Deployment (Vercel with `/api/*` Rewrite)

Deploying the frontend with a reverse proxy rewrite ensures that the session cookie (`sid`) is set as a **first-party cookie** on the web origin, eliminating cross-origin cookie restrictions and credentialed CORS vulnerabilities.

1. Sign up or log in at [Vercel Dashboard](https://vercel.com).
2. Click **Add New...** $\rightarrow$ **Project**.
3. Import your GitHub repository (`canIapply`).
4. Configure project settings:
   - **Framework Preset**: `Vite`
   - **Root Directory**: `frontend`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
   - **Install Command**: `npm ci`
5. Check `frontend/vercel.json` in your repository:
   ```json
   {
     "$schema": "https://openapi.vercel.sh/vercel.json",
     "framework": "vite",
     "rewrites": [
       {
         "source": "/api/:path*",
         "destination": "https://caniapply-api.onrender.com/api/:path*"
       },
       {
         "source": "/(.*)",
         "destination": "/index.html"
       }
     ],
     "headers": [
       {
         "source": "/(.*)",
         "headers": [
           { "key": "X-Content-Type-Options", "value": "nosniff" },
           { "key": "X-Frame-Options", "value": "DENY" },
           { "key": "Referrer-Policy", "value": "strict-origin-when-cross-origin" },
           { "key": "Permissions-Policy", "value": "camera=(), microphone=(), geolocation=()" }
         ]
       }
     ]
   }
   ```
6. Replace `https://caniapply-api.onrender.com` with your real Render API URL if different.
7. Click **Deploy**.

---

## 4. Daily Ingestion Cron Pipeline (GitHub Actions)

CanIApply maintains a fresh, live index of public Greenhouse and Lever postings through an automated daily pipeline.

1. In your GitHub repository, navigate to **Settings** $\rightarrow$ **Secrets and variables** $\rightarrow$ **Actions**.
2. Add the following **Repository Secrets**:
   - `PROD_DATABASE_URL`: The Neon PostgreSQL connection string.
   - `GEMINI_API_KEY`: Your Gemini API key for nightly fact extraction.
   - `PROD_API_URL`: Your deployed Render API root (e.g. `https://caniapply-api.onrender.com`).
3. The workflow file at `.github/workflows/cron.yml` executes automatically every day at 02:00 UTC:
   - Applies pending database migrations (`alembic upgrade head`).
   - Ingests new and updated jobs from Greenhouse and Lever boards (`app.cli ingest`).
   - Extracts structured facts with quote evidence (`app.cli extract`).
   - Generates 384-dimensional dense vectors (`app.cli embed`).
   - Runs an automated health check against `/api/health`.

---

## 5. Performance, Memory & Free-Tier Limits

- **FastEmbed Memory Consumption**:
  The ONNX runtime embedding model `BAAI/bge-small-en-v1.5` consumes ~67MB of disk storage and peaks at ~220–280MB RAM during batch inference. This fits inside the 512MB RAM ceiling of Render's free tier.
- **Cold-Start Optimization**:
  By baking the model weights into the Docker image at build time via `RUN uv run python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"`, container startup requires no HuggingFace downloads.
  *Note: Free-tier Render instances spin down after 15 minutes of inactivity. The initial cold request may take up to 50 seconds to boot the container.*
- **LLM Rate Limits & Daily Budget**:
  The system uses Google Gemini 2.5 Flash. In accordance with safety rules, calls are rate-limited via token bucket (10 RPM) with an in-database daily cap (`LLM_DAILY_CAP=500`). When the budget is reached, the API returns a 503 `budget_exceeded` status code.
