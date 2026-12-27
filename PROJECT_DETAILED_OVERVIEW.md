# Roast Google Reviews - Comprehensive Project Overview

## Purpose

Roast is a review intelligence platform that turns raw app store reviews into structured engineering work. It ingests CSV files, cleans and clusters feedback, assigns severity, generates AI explanations, runs shadow validation, and exposes everything through a dashboard and analytics UI.

This document is meant to be the single high-detail reference for the current codebase: architecture, features, data flow, runtime behavior, UI surfaces, backend services, persistence model, safety rails, and configuration.

## What the Product Does

At a user level, the product does the following:

- Authenticates users with Supabase.
- Lets users upload review CSV files.
- Enforces monthly upload and review limits by plan.
- Processes the file into clusters of similar issues.
- Filters noise: 4-5 star reviews that are generic praise or very short.
- Extracts metadata such as version and device when available.
- Assigns severities to clusters: critical, high, medium, low.
- Generates per-severity AI summaries.
- Generates per-cluster RCA notes for critical and high issues.
- Runs shadow validation (the v2 comparison and its file checks are off by default).
- Displays dashboard, analytics, clusters, upload history, and AI debug views.
- Exports structured data to CSV and PDF, and supports issue-oriented workflows.

## Current Tech Stack

### Backend

- FastAPI
- Python 3.13 style codebase, running in a virtual environment
- SQLModel and SQLAlchemy
- PostgreSQL via Supabase
- Pydantic
- httpx
- python-dotenv
- openai SDK for NVIDIA OpenAI-compatible API access
- pandas
- numpy
- scikit-learn
- Supabase Auth integration

### Frontend

- Next.js App Router
- React 19
- TypeScript
- Tailwind CSS
- Framer Motion
- Supabase browser client
- Lucide icons
- Three.js related components for visual effects

### AI / ML / Data

- **Tier 0 (Hosted NVIDIA API)**: `NvidiaEmbeddingProvider` with key rotation (`NVIDIA_EMBED_API_KEYS`), model fallback (`nvidia/nemotron-3.5-embed-1b`), and `_run_coro_blocking` thread-pool safety wrapper
- **Tier 1 (Local ONNX int8)**: CPU-optimized `all-MiniLM-L6-v2` (`onnx/model_quint8_avx2.onnx`) with PyTorch fallback
- **Tier 2 (HF Inference API)** & **Tier 3 (sklearn TF-IDF + SVD)**: Per-batch fitted fallback
- **NVIDIA NIM OpenAI-compatible API**: RCA generation, Instructor function-calling, and AI Debug Center Playground
- **LangGraph 5-Node Agent**: Multi-step investigation, hybrid Qdrant + BM25 retrieval (RRF + Cross-Encoder reranking), self-critique, and RAGAS evaluation
- **Scale-Adaptive FAISS Clustering**: K-means on normalized embeddings, about one cluster per 150 reviews, at most 400
- **Drift Monitoring & Fix Verification**: Keyword + semantic cosine similarity regression detection ("Fix Didn't Hold")

### Infrastructure & Data Platform

- **Transactional Store (OLTP)**: PostgreSQL via Supabase
- **Analytical Warehouse (OLAP)**: BigQuery streaming & batch load jobs (`BigQueryWarehouseSink`)
- **Event Bus & Messaging**: Kafka durable queue (`KafkaMessageQueue`), dead-letter topics (`*.dlq`), and at-least-once `processed_events` inbox table
- **Orchestration**: Airflow DAG (`roast_pipeline_dag.py`) with GCS Parquet stage handoffs
- **Data Transformation**: dbt (`dbt/roast_dbt/`) with models partitioned by `issue_fingerprint`
- **Deployed today**: backend as a container on **Heroku** (`backend/Dockerfile`, binds the injected `$PORT`), frontend on **Vercel**, Postgres + auth on **Supabase**. An earlier DigitalOcean App Platform deployment has been retired.
- **Written and CI-validated, but never applied**: GKE manifests (`k8s/` — HPA, PDB, Workload Identity) and Terraform (`infra/terraform/` — BigQuery, GCS, IAM). No `terraform apply` has been run and the manifests still carry a `PROJECT_ID` placeholder, so this is not live infrastructure — see [docs/PLATFORM_REARCHITECTURE.md](docs/PLATFORM_REARCHITECTURE.md#honest-remaining-gaps).
- **Self-host path**: `docker-compose.yml` brings up backend + frontend as two containers against the same Supabase instance.

## Repository Shape

### Top-Level Areas

- `backend/` - FastAPI backend, workers, services, models, migrations, shadow orchestration, Kafka/BigQuery/GCS infra
- `airflow/` - Airflow DAGs (`roast_pipeline_dag.py`) for decoupled batch pipeline execution
- `dbt/` - dbt models (`roast_dbt/`) for BigQuery analytics data marts
- `infra/` - Terraform definitions for GCP BigQuery, GCS, IAM, Service Accounts
- `k8s/` - Kubernetes GKE manifests, HPA, PDB, ConfigMaps
- `frontend/` - Next.js 16 App Router UI and components
- `dataset/` - training and adversarial CSVs
- `extra/` - documentation, architecture notes, audits, migration guides, helper scripts

### Backend Structure

- `backend/app/main.py` - FastAPI entrypoint & router registration
- `backend/app/api/` - upload, clusters, triage-queue, cross-platform matches, test-stub, playground APIs
- `backend/app/routes/` - auth and plan routes
- `backend/app/services/` - bulk processing, multi-tier embeddings (`bulk_embedding.py`), LLM service (`llm_service.py`), RCA pregeneration, notifications (`notifications.py`)
- `backend/app/services/ai/` - LangGraph agent (`rca_agent.py`), Instructor schemas (`structured_rca.py`), Qdrant vector store (`vector_store.py`), RAGAS eval (`evaluation.py`), Playwright stubs (`repro_stub_generator.py`)
- `backend/src/infrastructure/` - `providers.py` (`NvidiaEmbeddingProvider`), `messaging/` (`kafka_queue.py`, `consumers.py`), `warehouse/` (`bigquery_sink.py`, `gcs_staging.py`)
- `backend/app/models/` - SQLModel models (`Upload`, `Cluster`, `Profile`, `UserMonthlyUsage`)
- `backend/app/core/` - config, plans, shadow deployment, memory release
- `backend/migrations/` - SQL schema migrations (`add_fix_verification_and_alerts.sql`, `create_processed_events.sql`)

### Frontend Structure

- `frontend/src/app/` - App Router pages
- `frontend/src/components/` - reusable UI components
- `frontend/src/lib/` - API client and Supabase clients
- `frontend/src/middleware.ts` - middleware logic if present in the app shell

## High-Level Architecture

```mermaid
flowchart TD
  U[User] --> F[Next.js Frontend]
  F -->|Supabase Auth Token| B[FastAPI Backend]
  B --> P[Plan Enforcement]
  B --> UPL[Upload Record + CSV Save]
  UPL --> W[Background Worker / Bulk Processor]
  W --> N[Noise Filtering]
  N --> E[Embedding Backend]
  E --> C[Clustering]
  C --> DB[(PostgreSQL / Supabase)]
  C --> S[Shadow Deployment]
  S --> R[Regression Detection]
  S -. off by default .-> D[Drift Monitor]
  S --> L[LLM RCA + Severity Summaries]
  L --> NVIDIA[NVIDIA NIM]
  DB --> A[Analytics / Dashboard / Clusters]
  A --> F
```

## Execution Model

The system is hybrid and has two backend generations:

- v1 legacy bulk pipeline is still the main active runtime path.
- v2 is a DI-based architecture in `backend/src/` that can be bootstrapped when enabled.
- v3 is not a separate full pipeline in the user-facing app, but exists as monitoring logic and shadow validation.

At startup, the backend does the following:

1. Initializes the bulk API.
2. Initializes the database engine.
3. Starts the background worker.
4. Optionally boots the newer DI container.
5. Registers v1 routes and optionally v2 routes.
6. Adds architecture routing middleware when available.

## Backend Startup

### `backend/app/main.py`

This is the main FastAPI application.

Key responsibilities:

- Configures structured logging.
- Runs a lifespan startup hook.
- Initializes bulk upload API support.
- Starts the background worker.
- Optionally bootstraps the v2 architecture container.
- Registers auth and plan routers.
- Adds v2 upload routes when enabled.
- Configures CORS for local development, Vercel, and roast.systems.
- Exposes root and health endpoints.

### Startup Behavior

On startup, the backend expects:

- Supabase database credentials
- Supabase Auth / profile integration
- Upload storage path
- LLM credentials for NVIDIA
- Embedding credentials if using HuggingFace inference

## Backend Configuration

### `backend/app/core/config.py`

This config object controls the legacy bulk pipeline.

It defines:

- `DATABASE_URL`
- `MODEL_NAME`
- `BATCH_SIZE`
- `NUM_WORKERS`
- `COSINE_THRESHOLD`
- `MIN_TEXT_LENGTH`
- `WORKER_POLL_INTERVAL`
- `UPLOAD_DIR`
- `MAX_UPLOAD_SIZE_MB`
- keyword lists for noise filtering

The config is optimized for production-ish bulk review processing with relatively strict filtering.

### `backend/src/bootstrap.py`

This is the newer architecture bootstrap.

It wires:

- embedding providers
- vector stores
- clustering engines
- actionability scorers
- ranking strategies
- event bus
- dependency injection container

This is a more modular architecture than the legacy bulk path, but the currently active product flow is still the bulk pipeline.

## Authentication and User Model

### Supabase Auth

The backend auth routes integrate with Supabase Auth. Users can sign up, log in, refresh tokens, and fetch current profile information.

Routes include:

- `POST /auth/signup`
- `POST /auth/login`
- `POST /auth/google`
- `GET /auth/me`
- `POST /auth/refresh`
- `POST /auth/logout`

### Backend Auth Storage

Profiles live in the `profiles` table and are represented by a profile model in the backend.

The auth layer is responsible for:

- creating profiles on signup
- mapping provider metadata
- reading the authenticated user for protected routes
- attaching the user to upload and plan operations

## Plan Enforcement

### `backend/app/routes/plan_routes.py`

The product has plan-based limits.

The plan route system provides:

- current plan info
- uploads used this month
- plan label
- upload limit
- review limit
- reset date
- plan update endpoint

This is tied to the upload enforcement logic so users cannot exceed their quota.

### Plan Enforcement Happens During Upload

Before processing a file, the backend checks:

- monthly uploads used
- row count / review count of the file
- whether the plan is unlimited or capped

If a user exceeds limits, the API returns HTTP 402 with a structured error code such as:

- `UPLOAD_LIMIT_REACHED`
- `REVIEW_LIMIT_EXCEEDED`

## Upload Flow

### `backend/app/api/bulk_api.py`

This module initializes the bulk subsystem:

- creates the database engine
- creates tables
- ensures upload directory exists
- registers bulk routes

### `backend/app/api/bulk_routes.py`

This is the primary user-facing upload and retrieval API.

Important routes:

- `POST /upload` - Upload CSV and trigger background processing
- `GET /uploads` - List user's uploads with status and metrics
- `GET /uploads/{id}/progress` - Size-aware progress and stage tracker
- `GET /uploads/{id}/clusters` - Filtered, clustered issue tickets
- `GET /uploads/{id}/triage-queue` - 4-signal priority ranked queue ("Fix first")
- `GET /uploads/{id}/cross-platform-matches` - Cross-platform candidate bug pairing (iOS <-> Android)
- `GET /uploads/{id}/severity-explanations/{severity}` - AI category summaries
- `GET /clusters/{id}` - Cluster details with `ai_metadata`, reviews, and keywords
- `PATCH /clusters/{id}/status` - Update ticket status (`fresh_roast`, `resolved`, etc.)
- `GET /clusters/{id}/explain` - On-demand LLM triage note
- `POST /clusters/{id}/playground` - Interactive AI Debug Center playground
- `POST /clusters/{id}/test-stub` - Auto-generated runnable Playwright test skeleton
- `GET /settings/alerts` & `PUT /settings/alerts` - Configure Slack/Discord webhooks & notification flags
- `POST /push/subscribe`, `POST /push/unsubscribe`, `GET /push/status` - WebPush browser notifications
- `GET /account/sessions`, `GET /account/export`, `DELETE /account` - Active session tracking and GDPR privacy compliance
- `GET /health/db` - PostgreSQL connection pool diagnostics

### Upload Processing Steps

1. User uploads a CSV.
2. File type is validated.
3. Plan limits are checked.
4. File size is checked.
5. Review count is estimated.
6. Upload row is created with status `shadow_processing`.
7. File is written to the upload directory.
8. Shadow deployment is scheduled.
9. Background processing eventually marks the upload as completed or failed.

## Bulk Processing Pipeline

### `backend/app/services/bulk_processor.py`

This is the core review processing engine.

It performs:

- CSV loading
- schema detection
- noise filtering
- batch embedding
- in-memory clustering
- cluster persistence

### Detailed Stage Breakdown

#### 1. CSV Loading

The CSV loader detects review text columns and normalizes schema names.

It can map columns such as:

- `content`
- `review`
- `text`
- `message`
- `comment`
- `feedback`
- `body`

It also maps optional metadata columns such as:

- `reviewId`
- `userName`
- `score`
- `appVersion`
- `thumbsUpCount`

If no obvious content column exists, it uses heuristic fallback based on average text length.

#### 2. Noise Filtering

The processor removes reviews that are likely not useful for issue detection.

Noise rules include:

- 4-5 star reviews under 25 characters
- 4-5 star reviews with generic praise and no complaint word

Every 1-3 star review is kept. A review with a complaint word is kept too, whatever its rating and even if it also contains praise.

#### 3. Text Pre-Deduplication & Embedding

The processor first normalizes text (`re.sub(r"\s+", " ", text.strip().lower())`) and extracts unique texts via `np.unique(..., return_inverse=True)`. Only unique reviews are embedded, and embeddings are re-expanded using inverse indices, eliminating redundant computation on repeated reviews.

The kept reviews are embedded using the multi-tier embedding backend:
- **Tier 0 (Hosted NVIDIA API)**: `EMBEDDING_BACKEND=nvidia` uses `NvidiaEmbeddingProvider` ([`backend/src/infrastructure/embeddings/providers.py`](backend/src/infrastructure/embeddings/providers.py)) with 1B models (`nvidia/nemotron-3.5-embed-1b`), multi-key rotation (`NVIDIA_EMBED_API_KEYS`), and `_run_coro_blocking` thread-pool safety.
- **Tier 1 (Local ONNX int8)**: Pre-quantized `all-MiniLM-L6-v2` (`onnx/model_quint8_avx2.onnx`) running on CPU with AVX2 acceleration and PyTorch fallback.
- **Tier 2 (HF Inference API)**: Hosted MiniLM via HuggingFace API if `EMBEDDING_BACKEND=hf_api`.
- **Tier 3 (Per-batch TF-IDF + SVD)**: Fitted fresh per-batch to guarantee zero vocabulary leakage between uploads.

#### 4. Scale-Adaptive Clustering & Medoid Selection

- **Scale-Adaptive FAISS K-means**: Normalizes the embeddings and runs `faiss.Kmeans` (25 iterations, fixed seed) with K = reviews / 150, at most 400. This replaced linking reviews by a similarity threshold, which chained most reviews of a large upload into one cluster and needed an $O(n^2)$ search.
- **Medoid Representative Picking**: Identifies the medoid review (the review vector with highest cosine similarity to the cluster centroid) rather than an arbitrary first review, producing accurate titles and severity tags.
- **Cluster Cohesion**: Computes mean cosine similarity between member review vectors and the normalized centroid.
- **Issue Reference Axis**: Projects embeddings against pre-computed issue vs. praise seed centroids (`_issue_reference_centroids`) to measure issue-specificity and down-weight generic praise clusters.
- **Severity & Star-Rating Signals**: Integrates star ratings as language-agnostic severity signals (reviews 4-5 stars treated differently from 1-3 stars).

#### 5. Persistence & Fix Verification

Top priority clusters across each severity category (up to 5 per category) are persisted to the database. The background task then triggers:
- **Fix Verification Loop**: Checks new clusters against user's previously resolved clusters using both token Jaccard overlap and local semantic cosine similarity (`_SEMANTIC_REGRESSION_THRESHOLD = 0.62`).
- **Proactive Alerts**: Batches new critical clusters and regressions into a single notification dispatched across configured Slack/Discord webhooks, WebPush browser push, and Resend email.

### Why This Matters

This pipeline is optimized for bulk processing: text pre-dedup, scale-adaptive FAISS, medoid selection, and in-memory clustering allow 100k+ reviews to be processed cleanly without per-review database overhead.

## Embedding Backend

### `backend/app/services/bulk_embedding.py`

The embedding system operates on a robust 4-tier hierarchy:

#### Tier 0: Hosted NVIDIA API (`NvidiaEmbeddingProvider`)
- Set `EMBEDDING_BACKEND=nvidia` and configure `NVIDIA_EMBED_API_KEYS`
- Targets 1B parameter embedding models (`nvidia/nemotron-3.5-embed-1b`)
- Multi-key round-robin rotation multiplies account rate-limit headroom
- Handles model fallback on HTTP 429, 503, or 410 EOL
- Runs asynchronously on a dedicated worker thread via `_run_coro_blocking` to prevent event-loop clashes in FastAPI

#### Tier 1: Local ONNX int8 (`all-MiniLM-L6-v2`)
- Default CPU path using pre-quantized `onnx/model_quint8_avx2.onnx`
- ~20–25% faster than plain PyTorch with AVX2 CPU acceleration
- Capped to 128 tokens per review (`EMBEDDING_MAX_SEQ_LENGTH`)
- Explicitly enforces CPU thread allocation (`torch.set_num_threads`)

#### Tier 2: HuggingFace Inference API
- Opt-in hosted MiniLM inference when `EMBEDDING_BACKEND=hf_api` and `HUGGINGFACE_API_KEY` is provided

#### Tier 3: sklearn TF-IDF + TruncatedSVD Fallback
- Memory-safe fallback fitted fresh per-batch
- Guarantees zero vocabulary cross-contamination between different user uploads

### Embedding Characteristics

- Batch processing with configurable batch size and concurrency
- Automatic fallback without failing the upload run
- Embedding dimensions: 512 for NVIDIA Tier-0, 384 for MiniLM/TF-IDF tiers
- Normalization and vector validation built-in

## LLM Service

### `backend/app/services/llm_service.py`

The AI text generation path routes through NVIDIA NIM via the official `openai` SDK's `AsyncOpenAI` client.

Key capabilities:
- **Model chain**: `NVIDIA_MODEL` (default `nvidia/nemotron-3.5-super-vl-120b-a12b`), then `NVIDIA_FALLBACK_MODELS` in order. A model that is retired, times out or returns nothing is replaced by the next one and skipped for a while. Shared by plain generation, structured RCA and RAGAS (`llm_models.py`).
- **Shared Sliding-Window Self-Throttling**: Enforces a strict 35 req/60s limit across the process singleton (`get_llm_service()`), keeping all concurrent calls safely under NVIDIA's 40 req/min account limit.
- **Client-Side Timeout**: Strict 15-second timeout (`self.timeout = 15.0`) passed directly into `AsyncOpenAI`, preventing hung model IDs from blocking requests.
- **Prompt Persona Instructions**: Supports 16+ model family persona styles (`persona_label`) for the AI Debug Center playground (DeepSeek reasoning, Mistral terse, Gemma hedged, OpenAI direct, etc.) without hitting uninvokable model IDs.
- **Fallback Sentinel**: Promoted `FALLBACK_MESSAGE` constant so evaluators can distinguish model errors from legitimate answers.

## Agentic Root Cause Analysis (RCA) & Pre-Generation

### `backend/app/services/explanation_pregenerate.py`

This service coordinates post-upload AI enrichment for severity summaries and per-cluster RCAs.

### Per-Cluster LangGraph RCA Agent ([`backend/app/services/ai/`](backend/app/services/ai/))

For the top CRITICAL and HIGH clusters (up to 5 per upload), the service invokes a 5-node LangGraph agent ([`rca_agent.py`](backend/app/services/ai/rca_agent.py)):
1. **`investigate`**: Gathers top sample reviews into an evidence block.
2. **`retrieve_similar`**: Calls Qdrant embedded on-disk vector store + BM25 keyword search ([`vector_store.py`](backend/app/services/ai/vector_store.py)) using Reciprocal Rank Fusion (RRF, $k=60$) and Cross-Encoder reranking (`ms-marco-MiniLM-L-6-v2`) to retrieve precedent from previously analyzed clusters, resolved or not. The reranker needs the full Docker image; in the `LITE=1` build the search returns nothing and the agent continues without precedent.
3. **`hypothesize`**: Drafts a root-cause hypothesis, checking for regressions.
4. **`critique`**: Second adversarial LLM pass evaluating draft against actual evidence.
5. **`finalize`**: Uses Instructor in function-calling mode ([`structured_rca.py`](backend/app/services/ai/structured_rca.py)) to output a schema-validated `StructuredRCA` (likelihood, scope, affected surfaces, reproduction steps, diagnostic checklist, suggested fix, prevention notes, confidence).

### Automated RAGAS Quality Scoring ([`evaluation.py`](backend/app/services/ai/evaluation.py))
- Scores final hypothesis for **Faithfulness** and **Answer Relevancy** against actual review text using `ragas.llms.InstructorLLM` and local MiniLM embeddings.
- Calls `_generate_score_reasoning` to explain in plain English why the score was assigned.
- Persists structured scores, similar issues, and agent steps to `Cluster.ai_metadata`.
- Upserts the finalized cluster into the Qdrant vector store as future precedent.
- Single-shot prompt/generate fallback is preserved if the agent pipeline fails.

## Shadow Deployment & Fix Verification

### `backend/app/core/shadow_deployment.py`

Production safety and verification layer:
- **Env-Gated Comparison**: Runs v1 as source of truth; v2 comparison run is gated via `SHADOW_V2_ENABLED` (default: false) and `SHADOW_V2_SAMPLE_RATE` to save processing time. In 14 recorded comparisons both versions gave the same cluster count and average severity. That is only a first check: both keep at most 20 clusters, and it does not compare which reviews were grouped together. When v2 is skipped, the stored `match_score` of 1.0 is only a placeholder.
- **Fix Verification Loop**: Compares new cluster titles against all previously resolved clusters for that user using:
  - Token-level Jaccard word overlap ($\ge 0.40$)
  - Sentence embedding cosine similarity ($\ge 0.62$, catching paraphrases like *"App crashes on login"* vs *"App freezes when signing in"*)
  - Records `regression_detected`, `regression_confidence`, `regression_match_method`, and `regression_resolved_at`.
- **Proactive Multi-Channel Alerting**: Dispatches batched notifications across Slack/Discord webhooks, WebPush browser push, and Resend email for new CRITICAL clusters or failed fixes.
- **Processing Time Tracking**: Records `processing_time_seconds` for display in the analytics dashboard.

## Drift Monitoring

### `backend/drift_monitor.py`

The drift monitor compares a baseline dataset with a current dataset to detect shifts such as:

- rating distribution drift
- review length drift
- many exact duplicate reviews (more than 5%)
- floods of very short reviews (more than half under 10 characters)

It writes JSON reports for drift and adversarial detection.

It runs only when the v2 shadow run is enabled. That run passes the same file as baseline and current, so it can flag duplicates and short reviews there, but not drift. To check drift, run it with two different files, or use the PSI check in `backend/mlops/drift_check.py`.

## Data Model

### `backend/app/models/bulk_models.py`

The main tables are:

#### Upload

Represents a single review CSV upload.

Important fields:

- id
- user_id
- filename
- file_size_bytes
- total_reviews
- status
- error_message
- processed_reviews
- filtered_noise
- clusters_created
- ai_analyzed_count
- processing_time_ms
- processing_time_seconds
- created_at
- completed_at

#### Cluster

Represents a group of semantically similar reviews.

Important fields:

- id
- upload_id
- cluster_uuid
- title
- severity
- status
- rca_title
- rca_hypothesis
- rca_steps
- rca_fix
- ai_analyzed
- affected_versions
- affected_devices
- keywords
- sample_reviews
- review_count
- assigned_to
- assigned_at
- regression_detected
- regression_of_title
- created_at
- updated_at
- resolved_at

#### SeverityExplanation

Stores pre-generated severity summaries.

Fields:

- upload_id
- severity
- status
- explanation
- generated_at
- created_at

#### Review

Represents individual reviews if stored in a more granular workflow.

### Persistence Notes

The codebase currently uses clustered review storage heavily, with review-level persistence being optional or legacy depending on flow.

## Frontend Architecture

### App Shell

The frontend uses Next.js App Router and is split into marketing pages and authenticated app pages.

### Global Layout

`frontend/src/app/layout.tsx` configures:

- custom Google fonts
- preloader
- cursor glow effect
- theme provider
- app metadata

### Main Frontend Sections

- marketing landing page
- login page
- upload page
- dashboard page
- analytics page
- clusters page
- AI debug page
- settings page
- pricing page
- docs page

## Frontend Authentication Flow

### Browser Supabase Client

The browser uses a Supabase client to:

- check auth state
- sign in with Google
- sign in with GitHub
- fetch the current session token
- attach the token to backend API calls

### Auth Behavior

- authenticated users can access the app area
- unauthenticated users are redirected to login or can use the marketing page CTA
- the marketing page switches buttons depending on auth state

## Frontend Pages

### Marketing Page

`frontend/src/app/(marketing)/page.tsx`

Features:

- cinematic landing page
- animated hero
- phone mockup section
- feature cards
- Google and GitHub sign-in buttons
- dashboard CTA if authenticated
- gradient / motion-heavy visual language

This page is the public entry point and explains the product to new users.

### Upload Page

`frontend/src/app/(app)/upload/page.tsx`

Features:

- CSV upload UI
- upload progress polling
- plan limit error handling
- redirect to analytics when processing is complete
- integration with backend upload endpoint

### Dashboard Page

`frontend/src/app/(app)/dashboard/page.tsx`

Features:

- authenticated user summary
- KPI cards
- usage dashboard
- kanban board showing roast history
- live fetched uploads and clusters
- severity counts and resolved issue tracking

### Analytics Page

`frontend/src/app/(app)/analytics/page.tsx`

Features:

- severity distribution
- recent activity
- cluster drill-down
- "SPIKING" badge for clusters at least 1.5σ above the average cluster of the same upload, with 15 or more reviews
- export to CSV and PDF
- on-demand cluster detail loading
- ticket export modal flow

### Clusters Page

`frontend/src/app/(app)/clusters/page.tsx`

Features:

- upload history
- per-upload cluster preview
- delete upload flow
- severity badges
- status badges
- upload metadata display

### AI Debug Page

`frontend/src/app/(app)/ai-debug/page.tsx`

Features:

- per-severity explanation access
- cluster RCA-style triage helper
- structured prompt builder
- debugging and deeper analysis workflow

### Settings and Pricing

These pages provide configuration, plan visibility, and user-facing product information.

## Frontend Components

### UI Components

Reusable components include:

- SpotlightCard
- KanbanBoard
- EmptyState
- TicketCard
- Preloader
- CursorGlow
- TicketExportModal
- TextReveal

### Layout Components

The app uses a visually distinctive layout system:

- top navigation
- glassmorphism-style cards
- animated backgrounds
- cinematic marketing components

### Dashboard Components

The usage dashboard fetches plan data from the backend proxy endpoint and visualizes:

- current plan
- uploads used
- upload limit
- review limit
- days until reset

## Frontend API Integration

### `frontend/src/lib/api-client.ts`

This client centralizes backend calls.

It supports:

- signup
- login
- logout
- current user lookup
- upload CSV
- get uploads
- get upload progress
- get clusters for an upload
- get cluster details
- analytics retrieval
- health check

The client attaches the Supabase auth token to backend calls.

### API Base URL

The frontend defaults to `NEXT_PUBLIC_API_URL` and falls back to `http://localhost:8000` in development.

## Analytics and Dashboard Data Flow

The dashboard and analytics pages mainly do read-side work:

- query Supabase-authenticated data
- fetch uploads and clusters
- display severity, status, and regression info
- load detailed cluster records as needed
- export enriched data for reporting

This means the backend writes the primary data, while the frontend reads and renders the results.

## Export Features

The analytics page supports export paths such as:

- CSV export
- PDF/print export
- ticket-oriented workflows through modal components

Exports include cluster metadata, RCA text, affected versions/devices, sample reviews, and regression info where available.

## Safety, Observability, and Operations

### Logging

The backend uses structured logging with timestamps, level names, module names, and messages.

### Resource Tracking

The bulk processor can use a resource tracker for CPU/memory summary when available.

### Database Health

`GET /health/db` reports connection pool state for diagnostics.

### Rate Limiting and Backoff

The LLM service and other flows include retry logic and guardrails for transient failures.

### Circuit / Failure Handling

The older A4F/Groq circuit breaker path has been removed from the active LLM service, but the general system still handles failures gracefully with fallback messages and status flags.

## Important Endpoints

### Backend

- `GET /`
- `GET /health`
- `POST /upload`
- `GET /uploads`
- `GET /uploads/{id}/progress`
- `GET /uploads/{id}/clusters`
- `GET /uploads/{id}/severity-explanations/{severity}`
- `GET /clusters/{id}`
- `GET /clusters/{id}/explain`
- `GET /user/plan`
- `GET /health/db`
- Auth routes under `/auth/*`

### Frontend Routes

- `/`
- `/login`
- `/upload`
- `/dashboard`
- `/analytics`
- `/clusters`
- `/ai-debug`
- `/settings`
- `/pricing`
- `/docs`

## Environment Variables

### Backend Relevant Variables

- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`
- `JWT_SECRET_KEY`
- `HUGGINGFACE_API_KEY`
- `NVIDIA_API_KEY`
- `NVIDIA_API_URL`
- `NVIDIA_MODEL`
- `UPLOAD_DIR`
- `MAX_UPLOAD_SIZE_MB`
- `BATCH_SIZE`
- `NUM_WORKERS`
- `ENABLE_V2_ARCHITECTURE`
- `DEFAULT_ARCHITECTURE_VERSION`
- `LOG_LEVEL`

### Frontend Relevant Variables

- `NEXT_PUBLIC_API_URL`
- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`

## Current Codebase Reality vs Older Docs

Some docs in `extra/` and `RUN_PROJECT.md` still mention older architecture or older LLM providers. The current active backend has been updated to NVIDIA NIM for RCA generation and no longer depends on the old A4F/Groq path.

That means the codebase should be understood in two layers:

- active runtime behavior in `backend/app/` and `frontend/src/`
- historical/auxiliary documentation in `extra/` and older guides

## Practical Mental Model

If you are working in this repository, the fastest way to think about it is:

1. The frontend is the product surface.
2. The backend bulk API is the live processing engine.
3. The worker and shadow deployment handle asynchronous processing.
4. The embedding backend builds the issue signal.
5. The LLM service turns clusters into readable RCA.
6. Supabase provides auth and storage-backed persistence.
7. The dashboard and analytics pages are mostly data presentation and workflow surfaces.

## Suggested Reading Order

If you want to understand the project deeply, read in this order:

1. `backend/app/main.py`
2. `backend/app/api/bulk_api.py`
3. `backend/app/api/bulk_routes.py`
4. `backend/app/services/bulk_processor.py`
5. `backend/app/services/bulk_embedding.py`
6. `backend/app/services/llm_service.py`
7. `backend/app/services/explanation_pregenerate.py`
8. `backend/app/core/shadow_deployment.py`
9. `backend/app/models/bulk_models.py`
10. `frontend/src/lib/api-client.ts`
11. `frontend/src/app/(app)/upload/page.tsx`
12. `frontend/src/app/(app)/dashboard/page.tsx`
13. `frontend/src/app/(app)/analytics/page.tsx`
14. `frontend/src/app/(app)/clusters/page.tsx`
15. `frontend/src/app/(app)/ai-debug/page.tsx`

## Summary

This project is a review-intelligence SaaS with:

- Supabase auth
- CSV upload and plan enforcement
- bulk ingestion and clustering
- severity scoring
- shadow validation
- regression checks, with optional drift checks
- NVIDIA-powered RCA generation
- analytics and debugging dashboards
- a polished Next.js frontend with strong product branding

It is a hybrid codebase, so the best understanding comes from following both the legacy `app/` runtime path and the newer `src/` architecture, then mapping them back to the frontend pages that expose the product.
