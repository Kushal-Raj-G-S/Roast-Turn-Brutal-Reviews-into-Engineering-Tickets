"""Upload a CSV as a new user and show where the data ended up.

Runs inside the backend container:
    docker exec -i roast-data-backend-1 python - < check.py          sample reviews
    docker exec -i roast-data-backend-1 python - /tmp/file.csv < check.py
"""
import csv
import io
import secrets
import sys
import time

import httpx
from google.auth.credentials import AnonymousCredentials
from google.cloud import bigquery
from sqlalchemy import text

from app.database.database import engine

SAMPLE = [
    ("App crashes every time I open the camera", 1), ("Crash on startup after the update", 1),
    ("Login fails with an error, cannot sign in", 1), ("Cannot log in, says invalid token", 2),
    ("Payment was deducted but premium is locked", 1), ("Charged twice for the subscription", 1),
    ("Very slow and freezes when uploading photos", 2), ("Battery drains fast in background", 2),
]

if len(sys.argv) > 1:
    body = open(sys.argv[1], encoding="utf-8").read()
else:
    buf = io.StringIO()
    out = csv.writer(buf)
    out.writerow(["content", "score"])
    out.writerows(SAMPLE * 5)
    body = buf.getvalue()

api = httpx.Client(base_url="http://localhost:8000", timeout=60)
login = {"email": f"test-{secrets.token_hex(4)}@example.com", "password": secrets.token_urlsafe(16)}
api.post("/auth/signup", json={**login, "full_name": "Local Test"}).raise_for_status()
token = api.post("/auth/login", json=login).raise_for_status().json()["access_token"]
api.headers["Authorization"] = f"Bearer {token}"

r = api.post("/api/v2/upload", files={"file": ("reviews.csv", body, "text/csv")})
r.raise_for_status()
upload_id = r.json()["upload_id"]
started = time.time()
while time.time() - started < 120:
    p = api.get(f"/api/v2/uploads/{upload_id}/progress").json()
    if p["status"] in ("completed", "failed"):
        break
    time.sleep(1)
print(f"upload {upload_id}: {p['status']} after {time.time() - started:.0f}s")

time.sleep(8)  # the Kafka consumer loads the warehouse after the upload finishes
with engine.connect() as db:
    print("postgres:", dict(db.execute(text(
        "select status, total_reviews, filtered_noise, processed_reviews, clusters_created,"
        " processing_time_ms from uploads where id=:u"), {"u": upload_id}).mappings().one()))
    print("events handled once each:", [tuple(x) for x in db.execute(text(
        "select consumer_name, count(*) from processed_events where upload_id=:u group by 1"),
        {"u": upload_id})])

bq = bigquery.Client(project="roast-local", credentials=AnonymousCredentials(),
                     client_options={"api_endpoint": "http://bigquery:9050"})
for table in ("reviews", "clusters", "upload_metrics"):
    n = list(bq.query(f"select count(*) from roast_warehouse.{table} where upload_id={upload_id}").result())[0][0]
    print(f"warehouse {table}: {n} rows")
