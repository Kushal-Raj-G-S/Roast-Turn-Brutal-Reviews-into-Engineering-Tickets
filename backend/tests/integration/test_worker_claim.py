"""How the job worker and pipelines write upload rows (needs Postgres)."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

os.environ.setdefault("DATABASE_URL", "postgresql://unused:unused@localhost/unused")

from app.models.bulk_models import Upload  # noqa: E402
from app.workers.bulk_worker import BulkWorker  # noqa: E402

pytestmark = pytest.mark.integration

DSN = os.getenv(
    "TEST_POSTGRES_DSN",
    "postgresql+psycopg2://test:test@localhost:55432/roast_test",
)


@pytest.fixture
def engine():
    engine = create_engine(DSN)
    try:
        engine.connect().close()
    except OperationalError:
        pytest.skip("Postgres not reachable")
    schema = f"claim_{uuid.uuid4().hex[:8]}"
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    scoped = create_engine(DSN, connect_args={"options": f"-csearch_path={schema}"})
    Upload.__table__.create(scoped)
    yield scoped
    scoped.dispose()
    with engine.begin() as conn:
        conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    engine.dispose()


def add_uploads(engine, count, status="pending"):
    with Session(engine) as session:
        for _ in range(count):
            session.add(Upload(user_id=uuid.uuid4(), filename="r.csv", status=status))
        session.commit()


def test_each_upload_is_claimed_once(engine):
    add_uploads(engine, 20)
    add_uploads(engine, 1, status="shadow_processing")
    workers = [BulkWorker(engine) for _ in range(4)]

    def drain(worker):
        claimed = []
        # A worker may find every free row locked for a moment, so poll more
        # often than there are rows.
        for _ in range(40):
            job_id = worker._claim_pending_job()
            if job_id is not None:
                claimed.append(job_id)
        return claimed

    with ThreadPoolExecutor(4) as pool:
        claimed = [job for jobs in pool.map(drain, workers) for job in jobs]

    assert len(claimed) == 20
    assert len(set(claimed)) == 20


def test_a_row_being_claimed_is_skipped(engine):
    add_uploads(engine, 1)
    with engine.begin() as other_replica:
        other_replica.execute(text("SELECT id FROM uploads FOR UPDATE"))
        assert BulkWorker(engine)._claim_pending_job() is None
    assert BulkWorker(engine)._claim_pending_job() is not None


def test_finishing_an_upload_can_be_saved(engine):
    """Pipelines store datetime.utcnow(). Newer sqlmodel releases reject that,
    which leaves every upload stuck in 'processing'."""
    add_uploads(engine, 1)
    with Session(engine) as session:
        upload = session.get(Upload, 1)
        upload.status = "completed"
        upload.completed_at = datetime.utcnow()
        session.commit()
        assert session.get(Upload, 1).completed_at is not None
