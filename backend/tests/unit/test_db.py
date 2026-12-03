"""History database: migrations and repository.

Runs on SQLite always. Set REGGUARD_TEST_DATABASE_URL (CI does, with a PostgreSQL service
container) to run the same tests against PostgreSQL too. That database is wiped.
"""

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect, select
from sqlalchemy.exc import StatementError
from sqlalchemy.orm import Session

from regguard.core.errors import ConfigError
from regguard.core.types import Comparison, Verdict
from regguard.storage.db.models import Base, CaseResultRow, RunMetricRow
from regguard.storage.db.repository import HistoryRepository
from regguard.storage.db.session import (
    current_revision,
    database_url,
    downgrade,
    head_revision,
    make_engine,
    open_history,
    upgrade,
)
from tests.unit.run_factory import make_run, outcomes

TABLES = {"eval_run", "run_metric", "case_result", "comparison"}
POSTGRES_URL = os.environ.get("REGGUARD_TEST_DATABASE_URL")


@pytest.fixture(params=["sqlite", "postgres"])
def engine(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Engine]:
    """An empty database (no schema) on each backend that is available."""
    if request.param == "postgres":
        if not POSTGRES_URL:
            pytest.skip("REGGUARD_TEST_DATABASE_URL not set (PostgreSQL runs in CI)")
        eng = make_engine(POSTGRES_URL)
        if current_revision(eng) is not None:
            downgrade(eng, "base")
    else:
        eng = make_engine(f"sqlite:///{tmp_path / 'history.db'}")
    yield eng
    eng.dispose()


@pytest.fixture
def repo(engine: Engine) -> HistoryRepository:
    upgrade(engine)
    return HistoryRepository(engine)


# --- migrations -----------------------------------------------------------------------------


NEON = "postgresql://rg:s3cret@ep-cool-name-123.eu-central-1.aws.neon.tech/regguard"


def test_provider_connection_strings_use_psycopg_and_require_tls() -> None:
    url = database_url(NEON + "?sslmode=require&channel_binding=require\n")  # pasted as is
    assert url.drivername == "postgresql+psycopg"
    assert url.query["sslmode"] == "require" and url.query["channel_binding"] == "require"
    assert database_url("postgres://rg:x@db.example.com/regguard").query["sslmode"] == "require"


@pytest.mark.parametrize("mode", ["disable", "allow", "prefer"])
def test_unencrypted_remote_connections_are_refused(mode: str) -> None:
    with pytest.raises(ConfigError, match="unencrypted") as info:
        database_url(f"{NEON}?sslmode={mode}")
    assert "s3cret" not in str(info.value)  # the password never appears in errors


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://u:p@127.0.0.1:5433/x",
        "postgresql+psycopg://u:p@localhost/x",
        "postgresql+psycopg://u:p@db:5432/regguard",  # docker compose service name
    ],
)
def test_local_postgres_needs_no_tls(url: str) -> None:
    assert "sslmode" not in database_url(url).query


def test_postgres_connections_give_up_quickly(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unreachable database must not block a run for minutes (was ~130 s on Windows)."""
    pytest.importorskip("psycopg")
    import time

    from sqlalchemy.exc import OperationalError

    from regguard.storage.db import session

    assert session.CONNECT_TIMEOUT_S == 10
    monkeypatch.setattr(session, "CONNECT_TIMEOUT_S", 1)  # same mechanism, faster test
    engine = make_engine("postgresql+psycopg://u:p@127.0.0.1:1/none")
    start = time.perf_counter()
    with pytest.raises(OperationalError):
        engine.connect()
    assert time.perf_counter() - start < 8
    engine.dispose()


def test_sqlite_urls_are_untouched() -> None:
    assert database_url("sqlite:///.regguard/regguard.db").drivername == "sqlite"


@pytest.mark.usefixtures("isolated_env")  # never read the real .env
def test_settings_hide_and_clean_the_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    from regguard.core.config import load_settings

    monkeypatch.setenv("REGGUARD_DATABASE_URL", NEON + "\n")
    settings = load_settings()
    assert settings.database_url == NEON
    assert "s3cret" not in repr(settings)


def test_migrations_up_down_up(engine: Engine) -> None:
    upgrade(engine)
    assert current_revision(engine) == head_revision()
    assert set(inspect(engine).get_table_names()) >= TABLES

    downgrade(engine, "base")
    assert current_revision(engine) is None
    assert not TABLES & set(inspect(engine).get_table_names())

    upgrade(engine)
    assert current_revision(engine) == head_revision()


def test_migrations_produce_exactly_the_models_schema(engine: Engine) -> None:
    upgrade(engine)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == []


def test_open_history_creates_and_upgrades_local_sqlite(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'new' / 'dir' / 'history.db'}"  # parent dirs created
    engine = open_history(url)
    assert current_revision(engine) == head_revision()
    engine.dispose()


def test_open_history_refuses_an_outdated_schema_without_auto_upgrade(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="regguard db upgrade"):
        open_history(f"sqlite:///{tmp_path / 'h.db'}", auto_upgrade_sqlite=False)


# --- repository -----------------------------------------------------------------------------


def run_at(run_id: str, day: int, *, app: str = "t", fail: tuple[int, ...] = ()):  # type: ignore[no-untyped-def]
    run = make_run(outcomes(4, fail=fail), run_id=run_id, app=app)
    meta = run.meta.model_copy(
        update={"started_at": datetime(2026, 11, 1, tzinfo=UTC) + timedelta(days=day)}
    )
    return run.model_copy(update={"meta": meta})


def test_save_and_load_run_round_trip(repo: HistoryRepository) -> None:
    run = run_at("r1", 0, fail=(2,))
    assert repo.save_run(run) is True
    assert repo.save_run(run) is False  # idempotent
    assert repo.has_run("r1")
    assert repo.get_run("r1") == run
    assert repo.get_run("missing") is None
    assert repo.count_runs() == 1


def test_metrics_and_cases_are_queryable(repo: HistoryRepository) -> None:
    run = run_at("r1", 0, fail=(2,))
    repo.save_run(run)
    with Session(repo.engine) as session:
        metrics = {m.name: m.value for m in session.scalars(select(RunMetricRow))}
        cases = {c.case_id: c for c in session.scalars(select(CaseResultRow))}
    assert metrics.keys() == run.aggregates.keys()
    assert metrics["schema_valid"] == 1.0
    assert len(cases) == 4
    assert cases["email-0002"].passed is False
    assert cases["email-0001"].label == "billing"


def test_list_and_series_are_ordered_and_filtered(repo: HistoryRepository) -> None:
    repo.save_run(run_at("r2", 2))
    repo.save_run(run_at("r1", 1))
    repo.save_run(run_at("r3", 3, app="other"))

    assert [r.run_id for r in repo.list_runs()] == ["r3", "r2", "r1"]  # newest first
    assert [r.run_id for r in repo.list_runs(app="t")] == ["r2", "r1"]
    assert [r.run_id for r in repo.list_runs(limit=1)] == ["r3"]

    series = repo.metric_series("schema_valid", app="t")
    assert [(r.run_id, v) for r, v in series] == [("r1", 1.0), ("r2", 1.0)]  # oldest first
    assert [r.meta.run_id for r in repo.load_runs(app="t")] == ["r1", "r2"]


def test_timestamps_come_back_in_utc(repo: HistoryRepository) -> None:
    """SQLite drops the offset: the dashboard showed runs one hour off in UTC+1."""
    plus_one = timezone(timedelta(hours=1))
    run = run_at("r1", 0)
    started = datetime(2026, 12, 3, 1, 41, tzinfo=plus_one)  # = 00:41 UTC
    repo.save_run(
        run.model_copy(update={"meta": run.meta.model_copy(update={"started_at": started})})
    )

    (summary,) = repo.list_runs()
    assert summary.started_at.utcoffset() == timedelta(0)
    assert summary.started_at == datetime(2026, 12, 3, 0, 41, tzinfo=UTC)

    naive = run_at("r2", 0)
    with pytest.raises(StatementError, match="naive datetimes are ambiguous"):
        repo.save_run(
            naive.model_copy(
                update={"meta": naive.meta.model_copy(update={"started_at": datetime(2026, 12, 3)})}
            )
        )


def test_comparison_is_stored_and_replaced(repo: HistoryRepository) -> None:
    repo.save_run(run_at("cand", 1))
    first = Comparison(
        app="t",
        baseline_run_id="base",
        baseline_name="main",
        candidate_run_id="cand",
        verdict=Verdict.WARN,
        created_at=datetime(2026, 11, 2, tzinfo=UTC),
    )
    repo.save_comparison(first)
    repo.save_comparison(first.model_copy(update={"verdict": Verdict.PASS}))
    assert [c.verdict for c in repo.comparisons_for("cand")] == [Verdict.PASS]
