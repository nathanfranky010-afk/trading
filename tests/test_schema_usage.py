"""btis_writer and btis_reader can use every bt* schema. No DDL for those roles."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from app.config.loader import project_root
from app.workers.service import repository_head

REVISION = "0346_schema_usage"
PARENT = "0345_telegram_delivery"
ROLES = ("btis_writer", "btis_reader")


def _migration() -> str:
    return Path("migrations/versions/0346_schema_usage.py").read_text(encoding="utf-8")


def _scripts() -> ScriptDirectory:
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    return ScriptDirectory.from_config(cfg)


def test_0346_grants_usage_and_the_table_rights_the_schemas_intended() -> None:
    text_body = _migration()
    upgrade, downgrade = text_body.split("def downgrade")
    assert f'revision = "{REVISION}"' in text_body
    assert f'down_revision = "{PARENT}"' in text_body
    for schema in ("btss", "btbs"):
        assert f"GRANT USAGE ON SCHEMA {schema} TO btis_writer, btis_reader" in upgrade
        assert f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {schema} TO btis_writer" in upgrade
        assert f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO btis_reader" in upgrade
        assert f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO btis_writer" in upgrade
        assert f"REVOKE USAGE ON SCHEMA {schema} FROM btis_writer, btis_reader" in downgrade
    assert "DROP " not in downgrade
    assert "CREATE " not in upgrade
    script = _scripts()
    assert script.get_heads() == [REVISION]
    assert script.get_revision(REVISION).down_revision == PARENT
    assert repository_head() == REVISION


def _require_test_database(url: str) -> str:
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


@pytest.mark.skipif(not os.environ.get("BTIS_TEST_DATABASE_URL"), reason="BTIS_TEST_DATABASE_URL is not set")
def test_writer_and_reader_have_usage_on_every_bt_schema_after_upgrade() -> None:
    url = _require_test_database(os.environ["BTIS_TEST_DATABASE_URL"])
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            schemas = [
                row[0]
                for row in connection.execute(text("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'bt%' ORDER BY 1"))
            ]
            assert {"btis", "btss", "btbs"} <= set(schemas)
            for schema in schemas:
                for role in ROLES:
                    allowed = connection.execute(
                        text("SELECT has_schema_privilege(:role, :schema, 'USAGE')"),
                        {"role": role, "schema": schema},
                    ).scalar()
                    assert allowed is True, f"{role} lacks USAGE on {schema}"
            writer_dml = connection.execute(
                text(
                    "SELECT has_table_privilege('btis_writer', 'btss.strategy_signals', 'SELECT')"
                    " AND has_table_privilege('btis_writer', 'btss.strategy_signals', 'INSERT')"
                    " AND has_table_privilege('btis_writer', 'btss.strategy_signals', 'UPDATE')"
                    " AND has_table_privilege('btis_writer', 'btss.strategy_signals', 'DELETE')"
                )
            ).scalar()
            reader_select = connection.execute(
                text("SELECT has_table_privilege('btis_reader', 'btss.strategy_signals', 'SELECT')")
            ).scalar()
            reader_insert = connection.execute(
                text("SELECT has_table_privilege('btis_reader', 'btss.strategy_signals', 'INSERT')")
            ).scalar()
            assert writer_dml is True
            assert reader_select is True
            assert reader_insert is False
    finally:
        engine.dispose()
