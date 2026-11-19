"""Taostats stays closed until an API key exists. No pool row is synthesized."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.collectors.historical.jobs import mark_blocked
from app.database.models import CollectionJob


def apply_taostats(session: Session, job: CollectionJob, *, api_key: str | None) -> CollectionJob:
    if not api_key:
        mark_blocked(job, "TAOSTATS_API_KEY is not set; no pool history was requested")
        session.flush()
        return job
    mark_blocked(job, "Taostats has no checked fixture in this build; no pool history was requested")
    session.flush()
    return job
