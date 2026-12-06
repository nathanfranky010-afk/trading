"""Guards for research migrations. Production is never a target."""

from __future__ import annotations


def assert_migration_database(name: str | None) -> None:
    """Refuse `btis` and any name that does not end with `_test`.

    `0349_pool_lifecycle_index` refuses only the name `btis`. This guard also
    applies `require_test_database`: the name has to end with `_test`.
    """
    if name is None or name.lower() == "btis" or not name.endswith("_test"):
        raise RuntimeError(
            f"refusing research migration on database {name!r}; "
            "use a name that ends with _test and is not btis"
        )
