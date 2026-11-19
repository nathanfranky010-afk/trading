"""Error types shared by later phases. Only ConfigError is raised in Phase 02."""


class BtisError(Exception):
    """Base error for BTIS."""


class ConfigError(BtisError):
    """Configuration is missing, unsafe, or internally inconsistent."""


class ChainUnavailable(BtisError):
    """The chain endpoint could not serve a read."""


class RuntimeUnsupported(BtisError):
    """This runtime spec or storage item has no checked parser."""


class ParseError(BtisError):
    """A payload could not be parsed for its declared spec."""


class QualityError(BtisError):
    """A record failed a data-quality rule."""
