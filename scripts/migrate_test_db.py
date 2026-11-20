"""Upgrade the database in BTIS_TEST_DATABASE_URL to the latest Alembic revision.

Only database names ending in _test are accepted. Usage: .venv/bin/python scripts/migrate_test_db.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.config.loader import environment_value, project_root  # noqa: E402


def main() -> int:
    url = environment_value("BTIS_TEST_DATABASE_URL")
    if not url:
        print("error: BTIS_TEST_DATABASE_URL is not set", file=sys.stderr)
        return 2
    if not str(make_url(url).database or "").endswith("_test"):
        print("error: database name must end with _test", file=sys.stderr)
        return 2
    config = Config(str(project_root() / "alembic.ini"))
    config.set_main_option("script_location", str(project_root() / "migrations"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(config, "head")
    command.current(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
