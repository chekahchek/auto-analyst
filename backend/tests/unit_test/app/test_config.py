from app.config import Settings


def test_sync_db_url_replaces_asyncpg():
    settings = Settings(
        app_env="test",
        db_url="postgresql+asyncpg://postgres:postgres@localhost:5432/test_db",
    )
    assert (
        settings.sync_db_url
        == "postgresql+psycopg2://postgres:postgres@localhost:5432/test_db"
    )


def test_env_var_overrides_ini_value(monkeypatch):
    monkeypatch.setenv(
        "DB_URL", "postgresql+asyncpg://postgres:postgres@db:5432/auto_analyst"
    )
    settings = Settings.from_ini(app_env="test")
    assert (
        settings.db_url == "postgresql+asyncpg://postgres:postgres@db:5432/auto_analyst"
    )


def test_ini_value_used_when_env_var_missing(monkeypatch):
    monkeypatch.delenv("DB_URL", raising=False)
    settings = Settings.from_ini(app_env="test")
    assert (
        settings.db_url
        == "postgresql+asyncpg://postgres:postgres@localhost:5432/auto_analyst_test"
    )
