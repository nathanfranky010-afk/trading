"""Load config/base.yaml and overlay BTIS environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

import yaml
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.config.settings import Settings
from app.core.errors import ConfigError

_FORBIDDEN_ENV = {
    "BT_WALLET",
    "BT_WALLET_PASSWORD",
    "BT_WALLET_PASSWORD_FILE",
}
_FORBIDDEN_YAML = {
    "api_key",
    "auth_secret",
    "coingecko_api_key",
    "coldkey_password",
    "database_url",
    "database_url_reader",
    "hotkey_password",
    "mnemonic",
    "password",
    "private_key",
    "secret",
    "secret_seed",
    "seed",
    "taostats_api_key",
    "wallet_password",
}
_SECRET_ENV_SUFFIXES = ("_PRIVATE_KEY", "_MNEMONIC", "_SECRET_SEED")
_SECRET_ENV_NAMES = {"PRIVATE_KEY", "SEED", "MNEMONIC", "SECRET_SEED", "WALLET_PASSWORD"}
_DATABASE_SCHEMES = ("postgresql://", "postgresql+psycopg://")


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_config_path() -> Path:
    override = os.environ.get("BTIS_CONFIG")
    if override:
        return Path(override)
    cwd_candidate = Path.cwd() / "config" / "base.yaml"
    if cwd_candidate.is_file():
        return cwd_candidate
    return project_root() / "config" / "base.yaml"


def load_config(
    path: Path | None = None,
    *,
    require_database: bool,
    environ: Mapping[str, str] | None = None,
    env_file: Path | None = None,
) -> Settings:
    """Build settings. `require_database` is true for worker commands."""
    env = dict(os.environ if environ is None else environ)
    file_values = _read_env_file(_env_file_path(env_file, env))
    merged = dict(file_values)
    for key, value in env.items():
        if (
            key in file_values
            or key.startswith("BTIS_")
            or key in {"TAOSTATS_API_KEY", "COINGECKO_API_KEY"}
        ):
            merged[key] = value

    config_path = path if path is not None else _config_path_from(env)
    raw = _load_yaml(config_path)
    _reject_secret_yaml(raw)
    _apply_env(raw, merged)
    try:
        settings = Settings.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(_validation_message(exc)) from exc
    _require_database(settings, require_database)
    return settings


def _config_path_from(env: Mapping[str, str]) -> Path:
    override = env.get("BTIS_CONFIG")
    if override:
        return Path(override)
    return default_config_path()


def _env_file_path(explicit: Path | None, env: Mapping[str, str]) -> Path | None:
    if explicit is not None:
        return explicit
    named = env.get("BTIS_ENV_FILE")
    if named:
        return Path(named)
    candidate = Path.cwd() / ".env"
    if candidate.is_file():
        return candidate
    packaged = project_root() / ".env"
    if packaged.is_file():
        return packaged
    return None


def _load_yaml(path: Path) -> dict:
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if loaded is None:
        loaded = {}
    if not isinstance(loaded, dict):
        raise ConfigError(f"config root must be a mapping: {path}")
    return loaded


def _reject_secret_yaml(node: object, trail: str = "config") -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            name = str(key).lower()
            if name in _FORBIDDEN_YAML:
                raise ConfigError(
                    f"refusing {trail}.{key}: put secrets in the environment, not YAML"
                )
            _reject_secret_yaml(value, f"{trail}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            _reject_secret_yaml(value, f"{trail}[{index}]")


def _read_env_file(path: Path | None) -> dict[str, str]:
    if path is None or not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :]
        if "=" not in line:
            raise ConfigError(f"invalid env file {path}:{line_number}")
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        _reject_env_key(key, f"{path}:{line_number}")
        values[key] = value
    return values


def _reject_env_key(key: str, where: str) -> None:
    upper = key.upper()
    if upper in _FORBIDDEN_ENV or upper in _SECRET_ENV_NAMES or upper.endswith(_SECRET_ENV_SUFFIXES):
        raise ConfigError(f"refusing wallet or key material in {where}: {key}")


def _apply_env(raw: dict, env: Mapping[str, str]) -> None:
    database = env.get("BTIS_DATABASE_URL", "").strip()
    reader = env.get("BTIS_DATABASE_URL_READER", "").strip()
    if database:
        raw["database_url"] = _database_url(database, "BTIS_DATABASE_URL")
    if reader:
        raw["database_url_reader"] = _database_url(reader, "BTIS_DATABASE_URL_READER")
    level = env.get("BTIS_LOG_LEVEL", "").strip()
    if level:
        raw.setdefault("log", {})
        if not isinstance(raw["log"], dict):
            raise ConfigError("log must be a mapping")
        raw["log"]["level"] = level.upper()
    fast = env.get("BTIS_ALLOW_FAST_BLOCKS", "").strip().lower()
    if fast:
        raw.setdefault("chain", {})
        if not isinstance(raw["chain"], dict):
            raise ConfigError("chain must be a mapping")
        raw["chain"]["allow_fast_blocks"] = fast in {"1", "true", "yes"}
    mode = env.get("BTIS_MODE", "").strip().lower()
    if mode:
        if mode not in {"test", "production"}:
            raise ConfigError("BTIS_MODE must be test or production")
        raw["mode"] = mode
    raw["production_approved"] = env.get("BTIS_PRODUCTION_APPROVED", "").strip().lower() == "yes"
    auth_secret = env.get("BTIS_AUTH_SECRET", "").strip()
    if auth_secret:
        raw["auth_secret"] = auth_secret
    taostats = env.get("TAOSTATS_API_KEY", "").strip()
    coingecko = env.get("COINGECKO_API_KEY", "").strip()
    if taostats:
        raw["taostats_api_key"] = taostats
    if coingecko:
        raw["coingecko_api_key"] = coingecko
    _apply_collection_env(raw, env)
    _apply_research_env(raw, env)
    _apply_research_agent_env(raw, env)
    _apply_outside_signal_env(raw, env)
    _apply_paper_follow_env(raw, env)
    _apply_paper_quote_env(raw, env)
    _apply_strategy_publisher_env(raw, env)
    _apply_paper_risk_env(raw, env)
    _apply_realtime_env(raw, env)
    _apply_indicators_env(raw, env)


def _apply_collection_env(raw: dict, env: Mapping[str, str]) -> None:
    """Optional overrides. Unset variables leave config/base.yaml in place."""
    mapping = {
        "BTIS_LIVE_CONCURRENCY": ("live_concurrency", int),
        "BTIS_BACKFILL_CONCURRENCY": ("backfill_concurrency", int),
        "BTIS_LIVE_REQUEST_INTERVAL": ("live_request_interval_seconds", float),
        "BTIS_LIVE_LIMIT_BACKOFF": ("live_limit_backoff_seconds", float),
        "BTIS_LIVE_LIMIT_BACKOFF_CAP": ("live_limit_backoff_cap_seconds", float),
    }
    chosen = {}
    for name, (key, cast) in mapping.items():
        text = env.get(name, "").strip()
        if not text:
            continue
        try:
            chosen[key] = cast(text)
        except ValueError as exc:
            raise ConfigError(f"{name} must be a number") from exc
    if not chosen:
        return
    raw.setdefault("collection", {})
    if not isinstance(raw["collection"], dict):
        raise ConfigError("collection must be a mapping")
    raw["collection"].update(chosen)


def _apply_research_env(raw: dict, env: Mapping[str, str]) -> None:
    """Non-secret research defaults. Unset variables leave config/base.yaml in place."""
    mapping = {
        "BTIS_RESEARCH_SHORTLIST_CAP": ("shortlist_cap", int),
        "BTIS_RESEARCH_MIN_RESERVE_TAO": ("min_reserve_tao", str),
        "BTIS_RESEARCH_MIN_AGE_BLOCKS": ("min_age_blocks", int),
        "BTIS_RESEARCH_MAX_ROUND_TRIP_IMPACT": ("max_round_trip_impact", str),
        "BTIS_RESEARCH_REFERENCE_SIZE_TAO": ("reference_size_tao", str),
        "BTIS_RESEARCH_FILL_DELAY_BLOCKS": ("fill_delay_blocks", int),
        "BTIS_RESEARCH_MAX_POOL_SHARE": ("max_pool_share", str),
        "BTIS_RESEARCH_MAX_ADVERSE_MOVE": ("max_adverse_move", str),
    }
    chosen = {}
    for name, (key, cast) in mapping.items():
        text = env.get(name, "").strip()
        if not text:
            continue
        try:
            chosen[key] = cast(text)
        except ValueError as exc:
            raise ConfigError(f"{name} must be a number") from exc
    if not chosen:
        return
    raw.setdefault("research", {})
    if not isinstance(raw["research"], dict):
        raise ConfigError("research must be a mapping")
    raw["research"].update(chosen)


def _apply_research_agent_env(raw: dict, env: Mapping[str, str]) -> None:
    """Non-secret model overrides. BTIS_XAI_API_KEY is never copied into settings."""
    mapping = {
        "BTIS_RESEARCH_AGENT_ENABLED": ("enabled", _bool_text),
        "BTIS_RESEARCH_AGENT_PROVIDER": ("provider", str),
        "BTIS_RESEARCH_AGENT_API_STYLE": ("api_style", str),
        "BTIS_RESEARCH_AGENT_BASE_URL": ("base_url", str),
        "BTIS_RESEARCH_AGENT_MODEL": ("model", str),
        "BTIS_RESEARCH_AGENT_TEMPERATURE": ("temperature", float),
        "BTIS_RESEARCH_AGENT_MAX_TOKENS": ("max_tokens", int),
        "BTIS_RESEARCH_AGENT_MAX_CALLS": ("max_calls_per_run", int),
    }
    chosen: dict = {}
    override = env.get("BTIS_RESEARCH_AGENT_FILE", "").strip()
    if override and Path(override).is_file():
        loaded = yaml.safe_load(Path(override).read_text(encoding="utf-8")) or {}
        if not isinstance(loaded, dict):
            raise ConfigError("research agent override must be a mapping")
        for key in loaded:
            if key in {"api_key", "BTIS_XAI_API_KEY", "XAI_API_KEY"}:
                raise ConfigError("the API key is not a setting")
        chosen.update(loaded)
    for name, (key, cast) in mapping.items():
        text = env.get(name, "").strip()
        if not text:
            continue
        if name in {"BTIS_XAI_API_KEY", "XAI_API_KEY"}:
            continue
        try:
            chosen[key] = cast(text)
        except ValueError as exc:
            raise ConfigError(f"{name} is not valid") from exc
    if not chosen:
        return
    raw.setdefault("research_agent", {})
    if not isinstance(raw["research_agent"], dict):
        raise ConfigError("research_agent must be a mapping")
    raw["research_agent"].update(chosen)


def _apply_strategy_publisher_env(raw: dict, env: Mapping[str, str]) -> None:
    """Holdings account, the optional regime-label map, and pair derivation. These are not secrets."""
    account = env.get("BTIS_PAPER_HOLDINGS_ACCOUNT", "").strip()
    regime = env.get("BTIS_REGIME_MAP_ENABLED", "").strip()
    derive = env.get("BTIS_DERIVE_PAIRS", "").strip()
    trend = env.get("BTIS_REGIME_UNCERTAIN_MAX_ABS_T", "").strip()
    challengers = env.get("BTIS_STRATEGY_CHALLENGERS_ENABLED", "").strip()
    maximum = env.get("BTIS_STRATEGY_MAX_CHALLENGERS", "").strip()
    if not account and not regime and not derive and not trend and not challengers and not maximum:
        return
    section = raw.setdefault("strategy_publisher", {})
    if not isinstance(section, dict):
        return
    if account:
        section["holdings_account"] = account
    if regime:
        section["regime_map_enabled"] = _bool_text(regime)
    if derive:
        section["derive_pairs"] = _bool_text(derive)
    if trend:
        section["regime_uncertain_max_abs_t"] = trend
    if challengers:
        try:
            section["challengers_enabled"] = _bool_text(challengers)
        except ValueError as exc:
            raise ConfigError("BTIS_STRATEGY_CHALLENGERS_ENABLED must be true or false") from exc
    if maximum:
        try:
            section["max_challengers"] = int(maximum)
        except ValueError as exc:
            raise ConfigError("BTIS_STRATEGY_MAX_CHALLENGERS must be an integer") from exc


def _apply_realtime_env(raw: dict, env: Mapping[str, str]) -> None:
    """Shadow Redis store. Unset leaves it off, and the process does not open Redis."""
    enabled = env.get("BTIS_REALTIME_ENABLED", "").strip()
    url = env.get("BTIS_REDIS_URL", "").strip()
    blocks = env.get("BTIS_REALTIME_BLOCK_WINDOW", "").strip()
    bars = env.get("BTIS_REALTIME_BAR_WINDOW", "").strip()
    intake = env.get("BTIS_REALTIME_INTAKE", "").strip()
    on_block = env.get("BTIS_REALTIME_STRATEGY_ON_BLOCK", "").strip()
    inline = env.get("BTIS_REALTIME_INLINE_POLICY", "").strip()
    paper = env.get("BTIS_REALTIME_PAPER_ON_SIGNAL", "").strip()
    trace = env.get("BTIS_REALTIME_TRACE", "").strip()
    if not any((enabled, url, blocks, bars, intake, on_block, inline, paper, trace)):
        return
    section = raw.setdefault("realtime", {})
    if not isinstance(section, dict):
        raise ConfigError("realtime must be a mapping")
    if enabled:
        try:
            section["enabled"] = _bool_text(enabled)
        except ValueError as exc:
            raise ConfigError("BTIS_REALTIME_ENABLED must be true or false") from exc
    if url:
        section["redis_url"] = url
    if blocks:
        try:
            section["block_window"] = int(blocks)
        except ValueError as exc:
            raise ConfigError("BTIS_REALTIME_BLOCK_WINDOW must be an integer") from exc
    if bars:
        try:
            section["bar_window"] = int(bars)
        except ValueError as exc:
            raise ConfigError("BTIS_REALTIME_BAR_WINDOW must be an integer") from exc
    if intake:
        try:
            section["intake"] = _bool_text(intake)
        except ValueError as exc:
            raise ConfigError("BTIS_REALTIME_INTAKE must be true or false") from exc
    if on_block:
        try:
            section["strategy_on_block"] = _bool_text(on_block)
        except ValueError as exc:
            raise ConfigError("BTIS_REALTIME_STRATEGY_ON_BLOCK must be true or false") from exc
    if inline:
        try:
            section["inline_policy"] = _bool_text(inline)
        except ValueError as exc:
            raise ConfigError("BTIS_REALTIME_INLINE_POLICY must be true or false") from exc
    if paper:
        try:
            section["paper_on_signal"] = _bool_text(paper)
        except ValueError as exc:
            raise ConfigError("BTIS_REALTIME_PAPER_ON_SIGNAL must be true or false") from exc
    if trace:
        try:
            section["trace"] = _bool_text(trace)
        except ValueError as exc:
            raise ConfigError("BTIS_REALTIME_TRACE must be true or false") from exc


def _apply_paper_risk_env(raw: dict, env: Mapping[str, str]) -> None:
    """Paper position cap. These are not secrets."""
    cap = env.get("BTIS_PAPER_MAX_OPEN_POSITIONS", "").strip()
    scale = env.get("BTIS_PAPER_ALLOW_SCALE_IN", "").strip()
    if not cap and not scale:
        return
    paper = raw.setdefault("paper", {})
    if not isinstance(paper, dict):
        raise ConfigError("paper must be a mapping")
    risk = paper.setdefault("risk", {})
    if not isinstance(risk, dict):
        raise ConfigError("paper.risk must be a mapping")
    if cap:
        try:
            risk["max_open_positions"] = int(cap)
        except ValueError as exc:
            raise ConfigError("BTIS_PAPER_MAX_OPEN_POSITIONS must be an integer") from exc
    if scale:
        risk["allow_scale_in"] = _bool_text(scale)


def _apply_paper_quote_env(raw: dict, env: Mapping[str, str]) -> None:
    """Quote fan-out, the post-validation quote pass, and block wakeup. These are not secrets."""
    text = env.get("BTIS_PAPER_QUOTE_CONCURRENCY", "").strip()
    flag = env.get("BTIS_PAPER_QUOTE_AFTER_VALIDATE", "").strip()
    wake = env.get("BTIS_PAPER_WAKE_ON_BLOCK", "").strip()
    if not text and not flag and not wake:
        return
    raw.setdefault("paper", {})
    if not isinstance(raw["paper"], dict):
        raise ConfigError("paper must be a mapping")
    if text:
        try:
            concurrency = int(text)
        except ValueError as exc:
            raise ConfigError("BTIS_PAPER_QUOTE_CONCURRENCY must be an integer") from exc
        quotes = raw["paper"].setdefault("quotes", {})
        if not isinstance(quotes, dict):
            raise ConfigError("paper.quotes must be a mapping")
        quotes["concurrency"] = concurrency
    if flag:
        try:
            raw["paper"]["quote_after_validate"] = _bool_text(flag)
        except ValueError as exc:
            raise ConfigError("BTIS_PAPER_QUOTE_AFTER_VALIDATE must be true or false") from exc
    if wake:
        try:
            raw["paper"]["wake_on_block"] = _bool_text(wake)
        except ValueError as exc:
            raise ConfigError("BTIS_PAPER_WAKE_ON_BLOCK must be true or false") from exc


def _apply_paper_follow_env(raw: dict, env: Mapping[str, str]) -> None:
    """Follow-mode lag. These are not secrets."""
    chosen: dict = {}
    lag = env.get("BTIS_PAPER_FOLLOW_MAX_LAG_BLOCKS", "").strip()
    if lag:
        try:
            chosen["max_lag_blocks"] = int(lag)
        except ValueError as exc:
            raise ConfigError("BTIS_PAPER_FOLLOW_MAX_LAG_BLOCKS must be an integer") from exc
    flag = env.get("BTIS_PAPER_FOLLOW_SKIP_AHEAD", "").strip()
    if flag:
        chosen["skip_ahead"] = _bool_text(flag)
    if not chosen:
        return
    raw.setdefault("paper", {})
    if not isinstance(raw["paper"], dict):
        raise ConfigError("paper must be a mapping")
    follow = raw["paper"].setdefault("follow", {})
    if not isinstance(follow, dict):
        raise ConfigError("paper.follow must be a mapping")
    follow.update(chosen)


def _apply_indicators_env(raw: dict, env: Mapping[str, str]) -> None:
    """Incremental indicator pass. Unset leaves the full-history default in place."""
    flag = env.get("BTIS_INDICATORS_INCREMENTAL", "").strip()
    warmup = env.get("BTIS_INDICATORS_WARMUP_BARS", "").strip()
    if not flag and not warmup:
        return
    btas = raw.get("btas")
    if not isinstance(btas, dict):
        return
    indicators = btas.get("indicators")
    if not isinstance(indicators, dict):
        return
    if flag:
        try:
            indicators["incremental"] = _bool_text(flag)
        except ValueError as exc:
            raise ConfigError("BTIS_INDICATORS_INCREMENTAL must be true or false") from exc
    if warmup:
        try:
            indicators["warmup_bars"] = int(warmup)
        except ValueError as exc:
            raise ConfigError("BTIS_INDICATORS_WARMUP_BARS must be an integer") from exc


def _apply_outside_signal_env(raw: dict, env: Mapping[str, str]) -> None:
    """The collector switch. The X bearer token is never copied into settings."""
    text = env.get("BTIS_OUTSIDE_SIGNALS_ENABLED", "").strip()
    if not text:
        return
    raw.setdefault("outside_signals", {})
    if not isinstance(raw["outside_signals"], dict):
        raise ConfigError("outside_signals must be a mapping")
    raw["outside_signals"]["enabled"] = _bool_text(text)


def _bool_text(value: str) -> bool:
    if value.lower() in {"1", "true", "yes"}:
        return True
    if value.lower() in {"0", "false", "no"}:
        return False
    raise ValueError(value)


def _database_url(value: str, name: str) -> str:
    if not value.startswith(_DATABASE_SCHEMES):
        raise ConfigError(f"{name} must start with postgresql:// or postgresql+psycopg://")
    return value


def environment_value(name: str, *, environ: Mapping[str, str] | None = None, env_file: Path | None = None) -> str | None:
    """One variable from the process environment, else from the env file."""
    env = dict(os.environ if environ is None else environ)
    value = env.get(name, "").strip()
    if value:
        return value
    value = _read_env_file(_env_file_path(env_file, env)).get(name, "").strip()
    return value or None


RESEARCH_URL_NAMES = ("BTIS_RESEARCH_DATABASE_URL", "BTIS_TEST_DATABASE_URL")
PAPER_URL_NAMES = ("BTIS_PAPER_DATABASE_URL", "BTIS_DATABASE_URL")
LIVE_READ_URL_NAMES = ("BTIS_LIVE_READ_DATABASE_URL", "BTIS_TEST_DATABASE_URL", "BTIS_DATABASE_URL")


def environment_name() -> str:
    """`BTIS_ENVIRONMENT` is `test` or `production`. Unset keeps the older per-URL behavior."""
    value = (environment_value("BTIS_ENVIRONMENT") or "").strip().lower()
    if value and value not in {"test", "production"}:
        raise ConfigError("BTIS_ENVIRONMENT must be test or production")
    return value


def research_database_url() -> str:
    """The research pages and btis-users read BTIS_RESEARCH_DATABASE_URL, else BTIS_TEST_DATABASE_URL.

    In a test environment, an unset research URL uses BTIS_DATABASE_URL so the pages share the warehouse.
    """
    try:
        url = _first_url(RESEARCH_URL_NAMES, "the research pages")
    except ConfigError:
        if environment_name() != "test":
            raise
        warehouse = environment_value("BTIS_DATABASE_URL") or ""
        if not warehouse:
            raise ConfigError("set one of BTIS_RESEARCH_DATABASE_URL, BTIS_TEST_DATABASE_URL, BTIS_DATABASE_URL for the research pages") from None
        url = _database_url(warehouse, "BTIS_DATABASE_URL")
    return guard_database_url(url, "research database")


def live_read_database_url() -> str:
    """Live pages read the worker database, not the frozen research copy.

    BTIS_LIVE_READ_DATABASE_URL wins, then BTIS_TEST_DATABASE_URL, then BTIS_DATABASE_URL.
    A database named btis is refused. Prefer the btis_reader role in the URL.
    """
    url = _first_url(LIVE_READ_URL_NAMES, "live page reads")
    database = (make_url(url).database or "").lower()
    if database == "btis":
        raise ConfigError("live read refuses database 'btis'")
    if not database.endswith("_test"):
        raise ConfigError(f"live read refuses database {database!r}; the name must end in _test")
    return guard_database_url(url, "live read")


def paper_database_url() -> str:
    """Real-time paper reads the live collector database.

    BTIS_PAPER_DATABASE_URL wins. Otherwise the worker uses BTIS_DATABASE_URL.
    """
    return guard_database_url(_first_url(PAPER_URL_NAMES, "real-time paper"), "paper database")


def guard_database_url(url: str, name: str) -> str:
    """A test environment refuses `btis` and any name that does not end in `_test`."""
    if not environment_name():
        return url
    database = make_url(url).database or ""
    if environment_name() == "test" and (database == "btis" or not database.endswith("_test")):
        raise ConfigError(f"{name} refuses database {database!r}; a test environment name ends in _test")
    if environment_name() == "production" and database.endswith("_test"):
        raise ConfigError(f"{name} refuses test database {database!r}")
    return url


def _first_url(names: tuple[str, ...], purpose: str) -> str:
    for name in names:
        value = environment_value(name)
        if value:
            return _database_url(value, name)
    raise ConfigError(f"set one of {', '.join(names)} for {purpose}")


def _require_database(settings: Settings, require_database: bool) -> None:
    if require_database and not settings.database_url:
        raise ConfigError("BTIS_DATABASE_URL is required for worker commands")


def _validation_message(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors():
        location = ".".join(str(item) for item in error["loc"])
        parts.append(f"{location}: {error['msg']}")
    return "; ".join(parts) or "invalid configuration"
