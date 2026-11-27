"""Whether a stored spec may be decoded. A compatible row is not a quote or a dry run."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.blockchain.adaptation import DECODER_ID, baseline_digests, readset_hash
from app.blockchain.runtimes import PROFILES, SPEC_NAME
from app.database.models import RuntimeDecoder


def decoder_accepted(session: Session, spec_version: int) -> bool:
    """Seeded profiles, or a COMPATIBLE row whose fingerprint matches spec 495.

    A changed read set, a different decoder, or a row that enables execution is refused.
    """
    if spec_version in PROFILES:
        return True
    row = session.get(RuntimeDecoder, spec_version)
    if row is None or row.status != "COMPATIBLE" or row.execution_enabled:
        return False
    if row.spec_name != SPEC_NAME or row.decoder_id != DECODER_ID:
        return False
    return row.readset_hash == readset_hash(baseline_digests())


def accepted_spec_versions(session: Session) -> tuple[int, ...]:
    """Seeded specs plus stored rows that pass the shared fingerprint rule."""
    found = set(PROFILES)
    from sqlalchemy import select

    for row in session.scalars(select(RuntimeDecoder)).all():
        if decoder_accepted(session, row.spec_version):
            found.add(row.spec_version)
    return tuple(sorted(found))
