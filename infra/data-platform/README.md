# The data platform on one laptop

Kafka, Airflow, dbt and Terraform are the real tools. Google Cloud Storage and
BigQuery are local stand-ins ([fake-gcs-server](https://github.com/fsouza/fake-gcs-server),
[bigquery-emulator](https://github.com/goccy/bigquery-emulator)). No Google
account, no bill. Results: [docs/PLATFORM_REARCHITECTURE.md](../../docs/PLATFORM_REARCHITECTURE.md#local-data-platform-run-2026-12-26).

```
CSV → backend → Kafka → consumers → user alert, BigQuery (clusters, run metrics)
CSV → Airflow (7 stages, Parquet in Cloud Storage) → Postgres, BigQuery (also every review)
                                                         └→ dbt → issue summary, regressions
```

Needs Docker Desktop with about 3 GB of free memory, and `backend/.env` for the
NVIDIA keys (without them, embeddings use the local model). Run from the
repository root in PowerShell. Nothing here touches the live site or its database.

**Start**

```powershell
docker build --build-arg LITE=1 -t roast-backend:local backend

$dc = "docker compose --env-file backend/.env -f infra/data-platform/docker-compose.yml"
iex "$dc run --rm terraform"            # validate, plan, create the storage bucket
iex "$dc up -d --build"                 # everything else
```

**Upload through the API and Kafka**

```powershell
Get-Content infra/data-platform/check.py | docker exec -i roast-data-backend-1 python -
```

**Run the Airflow pipeline** for an upload id (also how to redo or rescue one).
Runs and logs: http://localhost:8080, user `admin`, password from the second command.

```powershell
docker exec roast-data-airflow-1 airflow dags unpause roast_bulk_review_pipeline
docker exec roast-data-airflow-1 cat /opt/airflow/standalone_admin_password.txt
docker exec roast-data-airflow-1 airflow dags trigger roast_bulk_review_pipeline -c '{\"upload_id\": 1}'
```

**Build the dbt reports** (dbt runs on the laptop, in its own environment)

```powershell
py -3.12 -m venv .dbt-venv
.dbt-venv\Scripts\pip install "dbt-core~=1.9.0" "dbt-bigquery~=1.9.0"
.dbt-venv\Scripts\dbt deps --project-dir dbt/roast_dbt --profiles-dir dbt/roast_dbt
.dbt-venv\Scripts\python infra/data-platform/run_dbt.py build
```

**Stop and delete all of it**

```powershell
iex "$dc down -v"
```

Cloud Storage keeps its data in memory. If it restarts, run the `terraform` line
again to get the bucket back. The BigQuery emulator gains about 1 GB of memory per
dbt build; at 2.5 GB it restarts, so run that build again.
