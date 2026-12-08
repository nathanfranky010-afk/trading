"""Import the processes a restart actually loads. SQLAlchemy stays on 2.0.58."""

from __future__ import annotations

import os

os.environ.setdefault("BTIS_ENVIRONMENT", "test")
os.environ.setdefault("BTIS_TEST_DATABASE_URL", "postgresql+psycopg://127.0.0.1/btis_import_test")
os.environ.setdefault("BTIS_DATABASE_URL", "postgresql+psycopg://127.0.0.1/btis_import_test")
os.environ.setdefault("BTIS_AUTH_SECRET", "import-smoke-test-secret-not-a-credential")


def test_paper_research_and_validation_import_on_sqlalchemy_2_0() -> None:
    import sqlalchemy

    assert sqlalchemy.__version__ == "2.0.58"
    import app.strategy.validation
    import app.workers.paper
    import app.api.research

    assert app.strategy.validation.approved_version_ids is not None
    assert app.workers.paper.FOLLOW_SECONDS == 12
    assert app.api.research.app is not None
