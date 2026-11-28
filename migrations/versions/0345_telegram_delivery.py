"""Delivery state for BTAS Telegram alerts. Upgrade only adds a table.

Revision ID: 0345_telegram_delivery
Revises: 0344_indicator_version
Create Date: 2026-11-28

Parent revision 0344_indicator_version is the indicators migration. This file
does not change analysis_alerts or any collected chain table.
"""

import sqlalchemy as sa
from alembic import op

revision = "0345_telegram_delivery"
down_revision = "0344_indicator_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "CREATE TABLE IF NOT EXISTS btis.alert_deliveries ("
            "alert_key TEXT NOT NULL, "
            "opened_at TIMESTAMPTZ NOT NULL, "
            "destination TEXT NOT NULL, "
            "status TEXT NOT NULL, "
            "attempt_count INTEGER NOT NULL, "
            "last_attempt_at TIMESTAMPTZ, "
            "sent_at TIMESTAMPTZ, "
            "next_attempt_at TIMESTAMPTZ, "
            "PRIMARY KEY (alert_key, opened_at, destination), "
            "CONSTRAINT alert_delivery_status CHECK (status IN ('pending', 'sent', 'failed')), "
            "CONSTRAINT alert_delivery_attempts CHECK (attempt_count >= 0), "
            "CONSTRAINT fk_alert_deliveries_alert FOREIGN KEY (alert_key, opened_at) "
            "REFERENCES btis.analysis_alerts (alert_key, opened_at) ON DELETE RESTRICT)"
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS btis.alert_deliveries"))
