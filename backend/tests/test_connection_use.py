"""The backend once froze: requests held one database connection while waiting for another."""

import inspect
import uuid
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

from app.api import bulk_routes
from app.database import auth_supabase, database
from app.models.bulk_models import get_engine
from app.models.models_supabase import Profile

POOLER_SLOTS = 16


def test_sign_in_check_gives_its_connection_back(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 't.db'}", poolclass=QueuePool)
    Profile.__table__.create(engine)
    user_id = uuid.uuid4()
    session_factory = sessionmaker(bind=engine)
    with session_factory() as db:
        db.add(Profile(id=user_id, email="a@example.com"))
        db.commit()

    auth_user = SimpleNamespace(id=user_id, email="a@example.com", user_metadata={}, app_metadata={})
    auth = SimpleNamespace(get_user=lambda token: SimpleNamespace(user=auth_user))
    monkeypatch.setattr(auth_supabase, "supabase", SimpleNamespace(auth=auth))

    with session_factory() as db:
        user = auth_supabase.get_current_user(SimpleNamespace(credentials="token"), db)
        assert engine.pool.checkedout() == 0
        assert user.email == "a@example.com"
        assert engine.pool.checkedout() == 0  # reading the user didn't take it again


def test_both_pools_together_fit_the_pooler():
    pools = [database.engine.pool, get_engine("postgresql://u:p@localhost/x").pool]
    assert sum(pool.size() + pool._max_overflow for pool in pools) < POOLER_SLOTS


def test_blocking_endpoints_stay_off_the_event_loop():
    for blocking in (
        auth_supabase.get_current_user,
        bulk_routes.get_severity_explanation,
        bulk_routes.get_upload_status,
        bulk_routes.get_upload_clusters,
    ):
        assert not inspect.iscoroutinefunction(blocking), blocking.__name__
