  # Roast 🔥

  **Turn app store reviews into engineering tickets — automatically.**

  Roast ingests raw user reviews, clusters them by semantic similarity, runs an **agentic LLM pipeline** for Root Cause Analysis (with retrieval over past issues and automated quality scoring), and exports structured tickets straight to GitHub Issues or Linear. Built for mobile teams who are drowning in feedback but starved for signal.

  **Live at → [www.roast.systems](https://www.roast.systems)**

  ---

  ## The Problem

  Product teams get thousands of app store reviews. Most tooling just shows you a star rating. Roast goes further — it reads every review, groups them by **what's actually broken**, assigns severity, and drafts a ready-to-file bug report with an AI-agent-generated, retrieval-grounded root cause hypothesis — scored for how well it's actually supported by the evidence.

  No manual tagging. No spreadsheets. Just actionable tickets.

  ---

  ## What You Can Do (Full Feature List)

  ### 📤 Upload & Ingest
  - Drag-and-drop any reviews CSV (up to 500 MB) from Google Play, App Store, or custom exports
  - Schema intelligence auto-detects 13+ column formats — no mapping required
  - **Size-aware processing screen** — a 5-stage tracker (filter → embed → cluster → severity → AI RCA) paced by the file's own real review count, not a generic spinner, plus rotating pipeline facts so a multi-minute job on a large file doesn't feel stuck
  - Supports up to **100,000 reviews per file** on paid plans (tested up to 900k+ raw rows)

  ### 🤖 AI Analysis Pipeline & Multi-Tier Embeddings
  - **Text dedup before embedding** — exact + normalized (case/whitespace-insensitive) duplicate reviews are embedded once and re-expanded, cutting redundant embedding work on large uploads
  - **Multi-tier embedding hierarchy**:
    - **Tier 0 (Hosted NVIDIA API)** — `EMBEDDING_BACKEND=nvidia` uses NVIDIA's hosted 1B-param models (`nvidia/nemotron-3.5-embed-1b`) via `NvidiaEmbeddingProvider` with multi-key round-robin rotation (`NVIDIA_EMBED_API_KEYS`), model fallback on HTTP 429/410, and async thread-pool loop safety.
    - **Tier 1 (Local ONNX int8)** — Default CPU path using pre-quantized `all-MiniLM-L6-v2` (`onnx/model_quint8_avx2.onnx`) with PyTorch fallback.
    - **Tier 2 (HF Inference API)** — Opt-in hosted MiniLM inference (`EMBEDDING_BACKEND=hf_api`).
    - **Tier 3 (sklearn TF-IDF + SVD)**: Per-batch fitted fallback ensuring zero multi-process vocabulary contamination.
  - **Noise filtering** — drops 4–5 star reviews that are only generic praise ("great app!") or under 25 characters. Every 1–3 star review and anything with a complaint word is kept
  - **Scale-adaptive clustering** — FAISS K-means on normalized embeddings, with about one cluster per 150 reviews (at most 400), so very large uploads don't stall on O(n²) similarity search
  - **Severity scoring** — every cluster gets automatically classified as `CRITICAL / HIGH / MEDIUM / LOW`
  - **Fix verification loop** — when a cluster you marked `resolved` resurfaces in a later upload, Roast flags it as **"fix didn't hold."** Matches on both keyword overlap *and* semantic similarity (e.g., "App crashes on login" vs "App freezes when signing in" scores 0.00 on keyword overlap but **0.71 semantically**). Each flag carries a confidence % and which signal caught it
  - **Spike badge** — the analytics page marks a cluster as **SPIKING** when its review count is at least 1.5σ above the average cluster in the same upload, with ≥ 15 reviews
  - **Adversarial checks (experimental, off by default)** — the shadow-run monitor flags files with > 5% exact duplicate reviews, or where most reviews are only a few characters long

  ### 🧠 Agentic Root Cause Analysis (RCA)
  Every CRITICAL and HIGH cluster is analyzed by a **multi-step LangGraph agent**, not a single LLM call:

  1. **Investigate** — reads the cluster's sample reviews
  2. **Retrieve similar** — hybrid search (dense vector + BM25 keyword, fused with Reciprocal Rank Fusion, reranked with a cross-encoder) over previously analyzed clusters, to check "have we seen this before?" The reranker needs the full Docker image. In the lighter `LITE=1` build, which the live site uses, the agent continues without past matches
  3. **Hypothesize** — drafts a root-cause hypothesis, explicitly flagging if it looks like a regression of a past issue
  4. **Critique** — a second LLM pass adversarially checks the draft against the evidence: what's unsupported, what alternative was overlooked
  5. **Finalize** — produces a schema-validated structured result (via function-calling, not free-text parsing): hypothesis, likelihood, affected surface, reproduction steps, diagnostic checklist, suggested fix, prevention notes, confidence score

  Then **RAGAS evaluation** scores the final hypothesis for **Faithfulness** and **Answer Relevancy** against the actual review text — so you can see whether an explanation is well-supported by evidence or speculative, not just take the model's word for it. Every run is traced end-to-end (Langfuse if configured, otherwise a local trace log) with a `trace_id` you can inspect.

  Runs on NVIDIA NIM with a chain of three models: `nvidia/nemotron-3.5-super-vl-120b-a12b` first, then `nvidia/nemotron-3.5-lightning-30b-a3b`, then `poolside/laguna-xs-2.1`. A model that fails is skipped for a minute, a retired one for an hour. If the agent pipeline itself fails, a plain single-shot prompt takes over.

  ### 📊 Analytics Dashboard
  - Full severity distribution (CRITICAL / HIGH / MEDIUM / LOW counts)
  - Status distribution (`fresh_roast → assigned → in_progress → resolved / wont_fix`)
  - Expandable cluster cards — view sample reviews, affected versions & devices, keywords
  - **Agent analysis panel** per cluster — the reasoning pipeline, precedent found, faithfulness/relevancy score bars, and why
  - **Recurring-issue badges**, **evidence-support badges** (well-supported vs. speculative — verify manually), and **severity-adjustment badges** when the agent's suggested severity differs from the assigned one
  - **⚡ "Fix first" ranking** — one toggle switches from severity buckets to a single ranked queue scored from four fused signals (severity + AI evidence faithfulness + fix-didn't-hold + review volume), so a HIGH whose fix demonstrably failed correctly outranks a CRITICAL whose explanation is speculative. Full score breakdown on hover — never a black-box number
  - **Release bisect** — "first seen in v1.2025.343, most reports on v1.2025.350, 3 versions affected," derived from the review data itself (shown only when your CSV actually carries an app-version column)
  - **Cross-platform fusion** — flags when an Android cluster and an iOS cluster look like one shared-backend bug rather than two unrelated client issues, so you don't triage it twice
  - **One-click repro test stub** — turns the agent's reproduction steps into a runnable Playwright test skeleton, with `TODO` placeholders instead of invented selectors
  - Sentiment-aware top-signal card — won't mislabel a positive-sentiment cluster as a "complaint"
  - Live "AI analysis still running" banner while the background agent pass completes
  - Upload history with per-upload cluster previews and delete (cascading)
  - Kanban board view (up to 50 live tickets across status columns)

  ### 🔬 AI Debug Center *(Pro+ only)*
  - Per-severity category summaries — "here's what all your CRITICAL issues have in common," with clickable evidence citations that jump to and expand the exact cluster being referenced
  - **Live Playground** — run the actual RCA prompt against the live model yourself, right in the browser: pick a "model style" persona (16+ family presets — Meta, DeepSeek, Qwen, GLM, Mistral, Google, NVIDIA, and more), set the temperature, and get a genuinely differently-structured answer (step-by-step reasoning vs. terse vs. hedged vs. ranked-list, depending on style) — backed by one fast, verified model so it never hangs on an uninvokable model ID. Copy the result or reset back to the default prompt any time.

  ### 🔔 Proactive Alerts
  - Paste a **Slack incoming-webhook or Discord webhook** URL in Settings — the format is auto-detected, so you don't have to say which one you're using
  - Fires the moment something actually warrants interrupting you: a **fix didn't hold**, or a **new CRITICAL cluster** appears
  - "Send test alert" button to verify the wiring before you rely on it; toggle alerts off without losing the URL
  - Free on both platforms — no paid integration, no extra account

  ### 📥 Export — 5 Formats

  | Format | What gets exported | Where |
  |---|---|---|
  | **CSV** | All clusters — title, severity, status, review count, regression flag, RCA hypothesis, affected versions/devices, keywords, top 3 sample reviews | Downloads to browser |
  | **PDF** | Same data as CSV in print-ready formatted layout with aggregated stats table | Browser print dialog |
  | **GitHub Issues** | Full markdown ticket posted directly via GitHub API using your personal access token | Your repo's Issues tab |
  | **Linear** | Issue created via Linear GraphQL API using your API key — priority mapped from severity | Your Linear team |
  | **Markdown** | Clipboard-ready formatted ticket with severity badge, signal strength, cluster type, RCA, 8 user quotes with ratings | Clipboard |

  Each export intelligently branches by cluster type:

  | Cluster Type | Routing |
  |---|---|
  | `crash / performance / login / payment` | Full RCA bug report |
  | `feature_request` | PM backlog format with user voice quotes |
  | `complaint` | UX team format with impact assessment |
  | `positive` | Product signal — not filed as a bug |
  | `ad / gameplay / ui / bug` | Type-specific labels and descriptions |

  ---

  ## Pricing

  5 tiers — enforced at upload time (HTTP 402 with error codes `UPLOAD_LIMIT_REACHED` / `REVIEW_LIMIT_EXCEEDED`):

  | Plan | Uploads / Month | Max Reviews / File | Price |
  |---|---|---|---|
  | **Free** | 5 | 20,000 | $0 |
  | **Starter** | 10 | 50,000 | $10 / mo |
  | **Pro** | 50 | 100,000 | $25 / mo |
  | **Business** | 100 | 100,000 | $49 / mo |
  | **Enterprise** | Unlimited | Unlimited | Custom |

  - **AI Debug Center** is Pro+ only
  - **Enhanced CSV/PDF export with AI debug info** is Pro+ only
  - Monthly usage resets per calendar month; track remaining quota on your dashboard

  ---

  ## Authentication

  - Email + password signup/login, email confirmation and password reset
  - **Google OAuth** one-click sign-in
  - **GitHub OAuth** sign-in — built, but switched off until the GitHub provider is enabled in Supabase (`NEXT_PUBLIC_GITHUB_LOGIN=true` shows the button)
  - All auth via Supabase — JWTs, refresh tokens, session management handled automatically

  ---

  ## Stack

  | Layer | Tech |
  |---|---|
  | Backend | FastAPI · Python 3.13 · SQLModel · SQLAlchemy |
  | Embeddings | **Tier 0:** Hosted NVIDIA API (`nvidia/nemotron-3.5-embed-1b`, multi-key rotation) · **Tier 1:** Local ONNX int8 `all-MiniLM-L6-v2` (built into the image, runs without torch) · **Tier 2:** HuggingFace API · **Tier 3:** sklearn TF-IDF + SVD |
  | Agentic RCA | LangGraph (multi-step agent) · Instructor (schema-validated structured output) · RAGAS (Faithfulness / Answer Relevancy scoring) |
  | Retrieval / Memory | Qdrant (embedded, on-disk vector store) + BM25, fused with Reciprocal Rank Fusion, cross-encoder reranked |
  | Observability | Langfuse (optional) with local JSONL trace-log fallback |
  | LLM | NVIDIA NIM (`nvidia/nemotron-3.5-super-vl-120b-a12b`, with two fallback models) via OpenAI-compatible SDK with sliding-window self-throttling |
  | Data Platform | Apache Kafka (ingest event bus & DLQ) · Apache Airflow (subprocesses, per-stage retries, GCS Parquet staging) · Google BigQuery (columnar OLAP sink) · dbt (issue_clusters_summary & regression marts) |
  | Notifications | Resend (transactional email & Monday weekly digest) · WebPush / VAPID (browser push) · Slack & Discord incoming webhooks |
  | Frontend | Next.js 16 (App Router) · React 19 · TypeScript · Tailwind CSS · Framer Motion |
  | Database | PostgreSQL (Supabase) with connection pool diagnostic monitoring (`/health/db`) |
  | Auth & Security | Supabase Auth (email / Google OAuth) · 2FA · Active Session Tracking · GDPR Export & Delete |
  | Infra & Deployment | **Running in production:** Heroku (backend container) · Vercel (frontend) · Supabase (DB + auth) — **Run locally:** Kubernetes inside Docker, using kind ([details](#docker--kubernetes-run-locally)) · Kafka, Airflow, dbt and Terraform against local stand-ins for Google Cloud ([details](#data-platform-run-locally)) — **Written, never deployed to Google Cloud:** GKE manifests (HPA/PDB/Workload Identity) · Terraform (BigQuery/GCS/IAM) · Docker Compose (self-host stack) |

  ---

  ## How It Works

  ```
  CSV Upload → Schema Detection → Noise Filter → Dedup → Local Embedding (ONNX)
      → Scale-Adaptive Clustering (FAISS K-means) → Severity Classification
      → Shadow Deployment (v1 always; v2 comparison sampled/off by default)
      → Regression Detection → Alerts (new CRITICAL issues, fixes that didn't hold)
      → LangGraph RCA Agent (investigate → retrieve → hypothesize → critique → finalize)
      → RAGAS Quality Scoring → Vector-Store Indexing (for future precedent)
      → Severity Summaries
      → Export to GitHub / Linear / CSV / PDF / Markdown
  ```

  1. **Upload** — any CSV dropped in; schema auto-detected, plan limits checked
  2. **Filter** — drops 4–5 star reviews that are only generic praise or under 25 characters, unless they contain a complaint word
  3. **Dedup + Embed** — exact/normalized text dedup, then local ONNX-quantized MiniLM embeddings (falls back to HF Inference API or TF-IDF+SVD if the local model can't load)
  4. **Cluster** — FAISS K-means on normalized embeddings (cosine similarity), about one cluster per 150 reviews, at most 400
  5. **Shadow run** — v1 always runs and is the source of truth; the v2 architecture comparison run is disabled by default (env-gated) since it doubles processing time — flip it back on with `SHADOW_V2_ENABLED` when re-validating an architecture change
  6. **RCA agent** — for each CRITICAL/HIGH cluster: retrieve similar past issues, hypothesize, self-critique, finalize a structured result, score it with RAGAS, index it back into the vector store as future precedent
  7. **Export** — any of 5 formats, any cluster, instantly

  For the full detailed diff against the previous single-shot-LLM architecture — what changed, why, and the real bugs it fixed — see **[NEW_ARCHITECTURE_CHANGES.md](NEW_ARCHITECTURE_CHANGES.md)**.

  ---

  ## Key API Endpoints

  ```
  POST   /upload                                    Upload CSV, starts full pipeline
  GET    /uploads                                   List uploads (paginated)
  GET    /uploads/{id}/progress                     Live processing status + metrics
  GET    /uploads/{id}/clusters                     All clusters for an upload
  GET    /uploads/{id}/triage-queue                 Confidence-weighted 4-signal triage queue
  GET    /uploads/{id}/cross-platform-matches       Cross-platform candidate bug pairing (iOS <-> Android)
  GET    /uploads/{id}/severity-explanations/{sev}  AI category summary (poll while pending)
  GET    /clusters/{id}                             Full cluster detail (RCA, ai_metadata, reviews, keywords)
  PATCH  /clusters/{id}/status                      Update ticket status (fresh_roast, resolved, etc.)
  GET    /clusters/{id}/explain                     On-demand triage note (LLM, max 25 reviews)
  POST   /clusters/{id}/playground                  Ad-hoc prompt/persona/temperature experiment (Debug Center)
  POST   /clusters/{id}/test-stub                   Generate runnable Playwright repro test skeleton
  GET    /settings/alerts                           Get Slack/Discord webhook and alert flags
  PUT    /settings/alerts                           Update alert settings (webhook URL, email/push toggles)
  POST   /settings/alerts/test                      Send test Slack/Discord webhook ping
  POST   /settings/alerts/test-email                Send test email alert via Resend
  POST   /push/subscribe                            Register browser WebPush VAPID subscription
  POST   /push/unsubscribe                          Unregister browser WebPush subscription
  GET    /push/status                               Check browser push subscription status
  POST   /push/test                                 Send test browser push notification
  GET    /account/sessions                          List active device/browser sessions
  GET    /account/export                            Export user profile and uploaded data (GDPR)
  DELETE /account                                   Permanently delete user account and cascading data
  GET    /user/plan                                 Current plan + usage + limits + reset date
  POST   /auth/signup                               Create account
  POST   /auth/login                                Login
  POST   /auth/google                               Google OAuth
  GET    /auth/me                                   Current user profile
  GET    /health                                    API health
  GET    /health/db                                 Connection pool diagnostics
  ```

  ---

  ## Reliability & Observability

  - **Shadow Deployment** — v1 runs on every upload as the source of truth; the v2 architecture comparison run is env-gated (`SHADOW_V2_ENABLED` / `SHADOW_V2_SAMPLE_RATE`) rather than run on every upload, since it doubles processing time. In 14 recorded comparisons both versions gave the same cluster count and average severity. That is only a first check: both keep at most 20 clusters, and it does not compare which reviews were grouped together. When v2 is skipped, the stored `match_score` of 1.0 is only a placeholder
  - **Upload checks (experimental)** — when v2 is enabled, `drift_monitor.py` also looks for adversarial patterns (>5% duplicate rate). Its drift check (>0.5 mean score shift) needs two different files; the shadow run passes the same file twice, so it cannot report drift there. Input drift for the served model is measured with PSI (`mlops/drift_check.py` and Prometheus)
  - **Failed uploads no longer get stuck** — a v1 processing failure now marks the upload `failed` with an error message instead of leaving it spinning at "processing" forever
  - **LLM Retry Control** — transient NVIDIA request failures retry with short backoff; a real client-side timeout is enforced (15s) so a hanging/invalid model can't block a request indefinitely; the app returns a safe fallback message if the provider stays unavailable
  - **RCA never goes fully silent** — if the LangGraph agent pipeline fails for any reason, generation falls back to a plain single-shot LLM prompt
  - **Rate-limit self-throttling** — a shared, singleton-enforced sliding window (35 req/60s) keeps every LLM caller under NVIDIA's account limit rather than reacting to 429s after the fact
  - **DB Connection Pool** — pool_size=10, max_overflow=20, pool_timeout=10s, pool_recycle=300s; monitored via `GET /health/db`
  - **Exponential Backoff** — worker retries DB failures with 5→10→20→40→80→120s cap; disposes pool on failure

  ---

  ## Quick Start (Local)

  ```bash
  # Backend (Python 3.13+, Node 18+ required)
  cd backend
  python -m venv venv && .\venv\Scripts\activate   # Windows
  pip install -r requirements.txt -c constraints.txt   # pinned, tested versions
  uvicorn app.main:app --reload                     # → localhost:8000

  # Frontend
  cd frontend
  npm install
  npm run dev                                       # → localhost:3000
  ```

  **Required environment variables:**
  ```
  DATABASE_URL         Supabase PostgreSQL connection string (no default — the app
                        will refuse to start without it; never commit a real value)
  NVIDIA_API_KEY       NVIDIA NIM API key
  ```

  **Optional environment variables:**
  ```
  EMBEDDING_BACKEND      nvidia | torch | hf_api — default is local ONNX int8 MiniLM. Set to 'nvidia' for Tier-0 hosted embeddings.
  NVIDIA_EMBED_API_KEYS  Comma-separated API keys for Tier-0 NVIDIA hosted embeddings (enables round-robin key rotation)
  NVIDIA_EMBED_DIMENSION Dimension for NVIDIA hosted embeddings (default: 512)
  NVIDIA_EMBED_MODELS    Models for NVIDIA hosted embeddings (default: nvidia/nemotron-3.5-embed-1b)
  NVIDIA_MODEL          Main LLM (default: nvidia/nemotron-3.5-super-vl-120b-a12b)
  NVIDIA_FALLBACK_MODELS  Tried in order when the main LLM fails (default: nvidia/nemotron-3.5-lightning-30b-a3b,poolside/laguna-xs-2.1)
  HUGGINGFACE_API_KEY    Only used if EMBEDDING_BACKEND=hf_api is explicitly set
  SHADOW_V2_ENABLED      true to always run the v2 comparison pipeline (default: false)
  SHADOW_V2_SAMPLE_RATE  e.g. 0.1 to sample v2 on 1-in-10 uploads instead of all/none
  LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY  Enable Langfuse tracing for the RCA agent (falls back to local JSONL trace log)
  EVENT_BUS_BACKEND      kafka | memory — default 'memory'. Set to 'kafka' for durable stream ingest
  KAFKA_BOOTSTRAP_SERVERS Kafka broker connection string (e.g. broker:9092)
  GCP_PROJECT_ID         Google Cloud Project ID for BigQuery & GCS Parquet staging
  GCS_STAGING_BUCKET     GCS bucket for Airflow Parquet stage handoffs
  BIGQUERY_DATASET       BigQuery dataset name for analytical warehouse (default: roast_warehouse)
  RESEND_API_KEY         Resend API key for transactional email & weekly digest
  RESEND_FROM_EMAIL      From address for email alerts (default: Roast <onboarding@resend.dev>)
  VAPID_PRIVATE_KEY      Base64url raw 32-byte EC private key for browser push notifications
  VAPID_PUBLIC_KEY       VAPID public key for WebPush browser registration
  ```

  ---

  ## Docker & Kubernetes (run locally)

  **What "local" means here:** Kubernetes runs *inside Docker* on one laptop.
  [kind](https://kind.sigs.k8s.io) ("Kubernetes in Docker") starts a Docker
  container that acts as the Kubernetes node, and Roast's pods run inside it. It is
  real Kubernetes, but with one node and no cloud. The live site does not use it;
  it runs as a single container on Heroku.

  ```
  Laptop
  └── Docker Desktop
      └── kind node (one Docker container = the Kubernetes cluster)
          └── namespace: roast
              ├── roast-backend     2–4 pods, scaled on CPU
              ├── weekly-digest     CronJob, Mondays 09:00 UTC
              ├── postgres          throwaway database
              ├── supabase-auth     login server (GoTrue)
              ├── prometheus        metrics + alert rules
              └── grafana           dashboard
  ```

  | Tool | What it does in Roast |
  |---|---|
  | Docker | Builds the backend image (`backend/Dockerfile`), used by both Heroku and Kubernetes |
  | kind | Creates the local cluster |
  | Deployment | Keeps the backend pods running, replaces dead ones, does rolling updates and rollbacks |
  | Service | One stable address in front of all backend pods |
  | Autoscaler (HPA) | Adds pods when average CPU passes 70% |
  | Pod disruption budget | Limits how many pods planned maintenance can take down at once |
  | CronJob | Sends the weekly digest once, however many pods are running |
  | ConfigMap / Secret | Settings and keys, kept out of the image |
  | Kustomize | Reuses the cloud manifests in `k8s/`, changing only what a laptop needs (`infra/kind/`) |
  | Prometheus + Grafana | Collect and show request, latency and drift metrics |

  **Run it** (needs Docker Desktop, `kind`, `kubectl`, and `backend/.env` with the NVIDIA keys):
  ```powershell
  .\infra\kind\up.ps1

  # Then, each in its own terminal:
  kubectl --context kind-roast -n roast port-forward svc/roast-backend-svc 8000:80   # http://localhost:8000/docs
  kubectl --context kind-roast -n roast port-forward svc/grafana 3001:3000           # http://localhost:3001

  # Remove the whole cluster:
  kind delete cluster --name roast
  ```

  **Tested on it (25 Dec 2026):**

  | Test | Result |
  |---|---|
  | Delete a pod, then a rolling update, under constant requests | 1,611 requests, 0 failed |
  | Release a broken version, roll back, then update again, under constant requests | 913 requests, 0 failed |
  | Autoscaling | 2 → 4 pods, triggered by CPU use at pod startup, not by user traffic |
  | Signup, login, wrong password | Worked; wrong password rejected (401) |
  | Upload 3,000 real reviews | About 4–5 s on each of the v1 and v2 pipelines |
  | Backend memory after those uploads | 490 MB peak |

  **Problems this run exposed, now fixed:**
  - Pods ignored the stop signal and were killed after 60 s. They now stop in about 1 s.
  - Every pod sent its own weekly digest, and two pods could process the same upload.
  - The hosted embedding model had been retired. A small local model in the image now takes over.
  - A newer library version stopped uploads from finishing. Versions are now pinned in `backend/constraints.txt`.

  **Not done:** Google Kubernetes Engine (the manifests are written but never
  applied there), more than one node, canary or blue-green releases. Details:
  [docs/PLATFORM_REARCHITECTURE.md](docs/PLATFORM_REARCHITECTURE.md).

  ---

  ## Data platform (run locally)

  Kafka, Airflow, dbt and Terraform, run on one laptop at no cost. Cloud Storage
  and BigQuery are **local stand-ins, not Google Cloud**, and the live site does not
  use any of this. How to run it: [infra/data-platform/README.md](infra/data-platform/README.md).

  | Tool | What it does in Roast |
  |---|---|
  | Kafka | Carries an event for each finished upload to the user alert and the warehouse loader |
  | Airflow | Runs the same pipeline as 7 separate stages, with retries, to redo or rescue an upload |
  | BigQuery (emulator) | Keeps reviews, issues and run metrics for reporting |
  | dbt | Builds the issue summary and the "did this get worse?" report, with 20 data tests |
  | Terraform | Describes the Google Cloud resources; locally it creates only the bucket |

  **Tested on it (26 Dec 2026), with 3,000 real reviews:**

  | Test | Result |
  |---|---|
  | Upload through the API and Kafka | 4.2 s, 5 issues, every event handled once |
  | Same reviews through Airflow | Same 5 issues, 77 to 146 s per run |
  | First stage fails once | Retried, then finished |
  | First stage keeps failing | 4 tries, then the upload is marked failed with a message for the user |
  | BigQuery goes down | The API keeps working |
  | dbt build | 5 models and 20 data tests, all passed |
  | Same reviews with the ratings made worse | All 5 issues reported as regressed |

  The run exposed several bugs, now fixed: a silent embedding service could hang an
  upload, a BigQuery outage froze the API, and Airflow runs never marked an upload
  as finished. Full record and limits:
  [docs/PLATFORM_REARCHITECTURE.md](docs/PLATFORM_REARCHITECTURE.md#local-data-platform-run-2026-12-26).

  ---

  ## MLOps: train, track, serve, monitor

  A small scikit-learn model that predicts whether a review is actionable, taken
  through the full model lifecycle. Commands: [backend/mlops/README.md](backend/mlops/README.md).

  | Step | How |
  |---|---|
  | Train and track | `mlops/train.py` logs five candidates to MLflow with parameters, metrics, data fingerprint and git commit |
  | Promote | The best one becomes `champion` only if it beats a simple baseline and the current champion |
  | Serve | `POST /api/v2/model/predict`, off unless `ENABLE_MODEL_SERVING=true` (on in the kind cluster) |
  | Monitor | `GET /metrics` → Prometheus (4 alert rules) → Grafana |
  | Detect drift | PSI compares recent input with the training data; `mlops/drift_check.py` does the same for a file |

  **Limits:** the training labels come from rules, not people, so a high score means
  "agrees with the rules". The upload pipeline does not use this model, and
  retraining is manual.

  ---

  ## Deploy (Production)

  What actually runs today: the **backend as a container on Heroku**, the
  **frontend on Vercel**, and **Supabase** for Postgres + auth. (An earlier
  DigitalOcean App Platform deployment was retired; the GKE/Terraform path
  was only tried on a laptop and never applied to Google Cloud — see
  [docs/PLATFORM_REARCHITECTURE.md](docs/PLATFORM_REARCHITECTURE.md#honest-remaining-gaps).)

  **Backend → Heroku** (container deploy — uses `backend/heroku.yml` and `backend/Dockerfile`, no Procfile)
  ```
  git subtree split --prefix backend          # prints a commit id
  git push heroku <commit-id>:main            # Heroku builds it from backend/heroku.yml
  ```
  The image's entrypoint binds Heroku's injected `$PORT`:
  ```
  uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```

  **Frontend → Vercel**
  ```
  NEXT_PUBLIC_API_URL=https://<your-app>.herokuapp.com
  ```
  `next.config.ts` deliberately skips `output: "standalone"` when `VERCEL=1`
  is set, because Vercel runs its own `@vercel/nft` tracing and standalone
  mode breaks its build.

  **Self-hosting instead** (any Docker host — VM, Render, Fly, Cloud Run):
  ```
  docker compose up --build
  ```

  ---

  ## Project Structure

  ```
  /backend
    app/
      api/          Route handlers (upload, clusters, export, playground)
      services/     Embedding, clustering, RCA, LLM, noise filter
        ai/         LangGraph RCA agent, structured output, hybrid-search
                    vector store, RAGAS evaluation, tracing/observability
      models/       SQLModel schemas (Upload, Cluster, Profile, Usage)
      workers/      Async background worker (poll loop, LLM tasks)
      core/         Config, plans enforcement, shadow deployment, memory
      routes/       Auth + plan routes
    src/            v2 domain-driven architecture (DI, use cases, entities)
    migrations/     SQL migration scripts
    export_schema_snapshot.py     Dump live DB schema (no data) for backup/cloning
    restore_schema_from_snapshot.py  Replay a schema snapshot onto a fresh Supabase project
    mlops/          Model training (MLflow) and drift check
  /k8s              Kubernetes manifests (deployment, service, autoscaler, CronJob)
  /infra
    kind/           Runs the manifests on a local cluster inside Docker (up.ps1)
    monitoring/     Prometheus, alert rules, Grafana dashboard
    terraform/      Google Cloud resources (applied only to a local stand-in)
  /frontend
    src/
      app/          Next.js App Router pages (dashboard, upload, analytics,
                    ai-debug, clusters, pricing, settings, login, signup, docs)
      components/   KanbanBoard, TicketExportModal, UsageDashboard, SpotlightCard,
                    AgentAnalysisPanel, BrandIcons, PipelineScrollWorld (landing hero)
  /dataset          25+ real app review CSVs (Instagram, WhatsApp, TikTok, Spotify…)
                    + adversarial test sets (bot campaigns, spam, corrupted data)
  ```

  MIT License
