"""Health samples. `python -m app.monitoring.health` runs one check."""

__all__ = ["next_sample", "probe_database", "write_sample"]


def __getattr__(name: str):
    if name in __all__:
        from app.monitoring import health

        return getattr(health, name)
    raise AttributeError(name)
