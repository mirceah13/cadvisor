"""The test database comes up from the migrations and the API answers on it."""


def test_the_migrations_build_the_schema_the_models_expect(database):
    from sqlalchemy import inspect
    from app.core.database import Base
    import app.models  # noqa: F401

    inspector = inspect(database)
    for table in Base.metadata.sorted_tables:
        assert inspector.has_table(table.name), f"no migration creates {table.name}"
        have = {c["name"] for c in inspector.get_columns(table.name)}
        missing = {c.name for c in table.columns} - have
        assert not missing, f"{table.name} lacks {sorted(missing)}: a model changed without a migration"


def test_register_then_me(signup):
    account = signup("Atelier Unu")
    me = account.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json()["email"] == account.email
