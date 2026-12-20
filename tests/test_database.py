from tests.conftest import run_alembic


def test_health_db_returns_ok(client):
    assert client.get("/health/db").json() == {"database": "ok"}


def test_migrations_match_models(test_database):
    # Fails if a model was changed without creating a migration.
    run_alembic("check")
