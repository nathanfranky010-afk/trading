"""Typed non-secret configuration."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DURATION_SECONDS = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14_400, "24h": 86_400, "7d": 604_800, "30d": 2_592_000}
BUCKET_SECONDS = 300
REGIME_LABELS = ("bullish", "sideways", "high_volatility", "bearish", "ambiguous")

NetworkName = Literal["finney", "test", "archive", "local", "devnet"]


class ChainSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    network: NetworkName = "finney"
    endpoint: str
    fallback_endpoints: list[str]
    archive_endpoints: list[str]
    retry_forever: bool = False
    allow_fast_blocks: bool = False

    @field_validator("endpoint", "fallback_endpoints", "archive_endpoints")
    @classmethod
    def websocket_urls(cls, value: str | list[str]) -> str | list[str]:
        urls = [value] if isinstance(value, str) else value
        for url in urls:
            if not (url.startswith("ws://") or url.startswith("wss://")):
                raise ValueError(f"endpoint must be ws:// or wss://, got {url!r}")
        return value

    @field_validator("retry_forever")
    @classmethod
    def no_infinite_retry(cls, value: bool) -> bool:
        if value:
            raise ValueError("retry_forever must stay false; systemd restarts the process")
        return value


class ApiSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host: str = "127.0.0.1"
    port: int = 8080

    @field_validator("host")
    @classmethod
    def localhost_only(cls, value: str) -> str:
        if value not in {"127.0.0.1", "localhost"}:
            raise ValueError("api.host must be 127.0.0.1 or localhost")
        return value

    @field_validator("port")
    @classmethod
    def valid_port(cls, value: int) -> int:
        if not 1 <= value <= 65535:
            raise ValueError("api.port is outside 1-65535")
        return value


class AuthSettings(BaseModel):
    """Sign-in policy. The signing secret comes from BTIS_AUTH_SECRET only."""

    model_config = ConfigDict(extra="forbid")

    session_hours: int = 12
    secure_cookie: bool = False
    login_attempts: int = 5
    lockout_minutes: int = 15
    token_days: int = 90

    @field_validator("session_hours")
    @classmethod
    def session_bounds(cls, value: int) -> int:
        if not 1 <= value <= 168:
            raise ValueError("auth.session_hours must be 1-168")
        return value

    @field_validator("login_attempts", "lockout_minutes", "token_days")
    @classmethod
    def positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("auth limits must be >= 1")
        return value


class CollectionSettings(BaseModel):
    """Live and historical workers do not share a concurrency budget.

    `live_concurrency` is how many historical blocks catch-up reads at once.
    The public archive refuses a large fan-out, so the default stays small.
    """

    model_config = ConfigDict(extra="forbid")

    live_concurrency: int = 4
    backfill_concurrency: int = 1
    live_request_interval_seconds: float = 0.25
    live_limit_backoff_seconds: float = 2
    live_limit_backoff_cap_seconds: float = 30

    @field_validator("live_concurrency", "backfill_concurrency")
    @classmethod
    def positive(cls, value: int) -> int:
        if not 1 <= value <= 16:
            raise ValueError("concurrency must be from 1 to 16")
        return value

    @field_validator("live_request_interval_seconds", "live_limit_backoff_seconds", "live_limit_backoff_cap_seconds")
    @classmethod
    def non_negative(cls, value: float) -> float:
        if value < 0:
            raise ValueError("collection timing must be >= 0")
        return value


class LogSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


class AnomalySettings(BaseModel):
    """Severity bands from the market-calculations note. They are configuration."""

    model_config = ConfigDict(extra="forbid")

    min_points: int = 30
    min_active_returns: int = 10
    z_high: Decimal = Decimal("4")
    z_critical: Decimal = Decimal("6")
    cooldown_buckets: int = 1
    min_return_std: Decimal = Decimal("0.00001")

    @field_validator("z_high", "z_critical", "min_return_std", mode="before")
    @classmethod
    def as_decimal(cls, value: object) -> Decimal:
        return Decimal(str(value))

    @field_validator("min_points", "cooldown_buckets")
    @classmethod
    def positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("anomaly window settings must be >= 1")
        return value

    @model_validator(mode="after")
    def active_within_window(self) -> AnomalySettings:
        if not 0 <= self.min_active_returns <= self.min_points:
            raise ValueError("anomalies.min_active_returns must be between 0 and min_points")
        if self.min_return_std <= 0:
            raise ValueError("anomalies.min_return_std must be positive")
        return self


class SnapshotSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interval_blocks: int = 1

    @field_validator("interval_blocks")
    @classmethod
    def positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("snapshots.interval_blocks must be >= 1")
        return value


class QuoteSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sizes_tao: list[int] = Field(default_factory=lambda: [1, 10, 100, 1000])

    @field_validator("sizes_tao")
    @classmethod
    def positive_sizes(cls, value: list[int]) -> list[int]:
        if not value or any(size < 1 for size in value):
            raise ValueError("quotes.sizes_tao needs positive integers")
        return value


class WhaleSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    absolute_tao: Decimal = Decimal("1000")
    reserve_fraction: Decimal = Decimal("0.01")
    percentile: Decimal = Decimal("0.99")
    price_impact: Decimal = Decimal("0.02")

    @field_validator(
        "absolute_tao",
        "reserve_fraction",
        "percentile",
        "price_impact",
        mode="before",
    )
    @classmethod
    def as_decimal(cls, value: object) -> Decimal:
        return Decimal(str(value))


def _decimal(value: object) -> Decimal:
    return Decimal(str(value))


def _buckets(duration: str, name: str) -> int:
    if duration not in DURATION_SECONDS:
        raise ValueError(f"{name} must be one of {sorted(DURATION_SECONDS)}")
    return DURATION_SECONDS[duration] // BUCKET_SECONDS


class ScoringSettings(BaseModel):
    """`btas-score-pctrank-v1`, METHODS_PROPOSAL.md section 3."""

    model_config = ConfigDict(extra="forbid")

    lookback: str = "24h"
    every_buckets: int = 12
    min_universe: int = 20
    min_bucket_coverage: Decimal = Decimal("1.0")
    max_spot_age_blocks: int = 5
    min_active_returns: int = 24
    min_reserve_tao: Decimal = Decimal("100")
    quality_gate: bool = True
    regime_factor: dict[str, int] = Field(
        default_factory=lambda: {"bullish": 100, "sideways": 50, "high_volatility": 25, "bearish": 0, "ambiguous": 0}
    )

    @field_validator("min_bucket_coverage", "min_reserve_tao", mode="before")
    @classmethod
    def as_decimal(cls, value: object) -> Decimal:
        return _decimal(value)

    @model_validator(mode="after")
    def bounds(self) -> ScoringSettings:
        _buckets(self.lookback, "btas.scoring.lookback")
        if self.every_buckets < 1 or self.min_universe < 2 or self.max_spot_age_blocks < 0 or self.min_active_returns < 0:
            raise ValueError("btas.scoring counts are out of range")
        if not Decimal(0) < self.min_bucket_coverage <= Decimal(1) or self.min_reserve_tao < 0:
            raise ValueError("btas.scoring coverage must be in (0, 1] and the reserve >= 0")
        if set(self.regime_factor) != set(REGIME_LABELS) or any(not 0 <= value <= 100 for value in self.regime_factor.values()):
            raise ValueError(f"btas.scoring.regime_factor must map {list(REGIME_LABELS)} to 0-100")
        return self

    @property
    def lookback_buckets(self) -> int:
        return _buckets(self.lookback, "btas.scoring.lookback")


class CorrelationSettings(BaseModel):
    """`btas-correlation-v2`, METHODS_PROPOSAL.md section 4."""

    model_config = ConfigDict(extra="forbid")

    windows: dict[str, str] = Field(default_factory=lambda: {"24h": "5m", "7d": "1h", "30d": "1h"})
    every_buckets: dict[str, int] = Field(default_factory=lambda: {"24h": 12, "7d": 288, "30d": 288})
    methods: list[str] = Field(default_factory=lambda: ["pearson", "spearman"])
    min_coverage: Decimal = Decimal("0.8")
    min_observations_floor: int = 30
    min_active_fraction: Decimal = Decimal("0.2")
    universe_top_by_reserve: int = 50

    @field_validator("min_coverage", "min_active_fraction", mode="before")
    @classmethod
    def as_decimal(cls, value: object) -> Decimal:
        return _decimal(value)

    @model_validator(mode="after")
    def bounds(self) -> CorrelationSettings:
        if not self.windows or set(self.windows) != set(self.every_buckets):
            raise ValueError("btas.correlation.windows and every_buckets must name the same windows")
        for window, interval in self.windows.items():
            if DURATION_SECONDS.get(window, 0) <= DURATION_SECONDS.get(interval, 10**9) or DURATION_SECONDS[window] % DURATION_SECONDS[interval]:
                raise ValueError(f"btas.correlation window {window} must be a multiple of its interval {interval}")
        if any(count < 1 for count in self.every_buckets.values()):
            raise ValueError("btas.correlation.every_buckets must be >= 1")
        if not self.methods or set(self.methods) - {"pearson", "spearman"}:
            raise ValueError("btas.correlation.methods must be pearson and/or spearman")
        if not Decimal(0) < self.min_coverage <= Decimal(1) or not Decimal(0) <= self.min_active_fraction <= Decimal(1):
            raise ValueError("btas.correlation fractions must be in [0, 1]")
        if self.min_observations_floor < 2 or self.universe_top_by_reserve < 2:
            raise ValueError("btas.correlation needs at least 2 observations and 2 subnets")
        return self


class RegimeSettings(BaseModel):
    """`btas-regime-v2`, METHODS_PROPOSAL.md section 5."""

    model_config = ConfigDict(extra="forbid")

    lookback: str = "24h"
    every_buckets: int = 12
    min_coverage: Decimal = Decimal("0.9")
    min_active_returns: int = 24
    max_spot_age_blocks: int = 5
    t_trend: Decimal = Decimal("2.0")
    t_flat: Decimal = Decimal("1.0")
    vol_baseline_windows: int = 7
    vol_high_ratio: Decimal = Decimal("2.0")
    global_min_reserve_share: Decimal = Decimal("0.9")

    @field_validator("min_coverage", "t_trend", "t_flat", "vol_high_ratio", "global_min_reserve_share", mode="before")
    @classmethod
    def as_decimal(cls, value: object) -> Decimal:
        return _decimal(value)

    @model_validator(mode="after")
    def bounds(self) -> RegimeSettings:
        _buckets(self.lookback, "btas.regime.lookback")
        if self.every_buckets < 1 or self.min_active_returns < 0 or self.vol_baseline_windows < 1 or self.max_spot_age_blocks < 0:
            raise ValueError("btas.regime counts are out of range")
        if not Decimal(0) < self.t_flat <= self.t_trend or self.vol_high_ratio <= Decimal(1):
            raise ValueError("btas.regime needs 0 < t_flat <= t_trend and vol_high_ratio > 1")
        if not Decimal(0) < self.min_coverage <= Decimal(1) or not Decimal(0) < self.global_min_reserve_share <= Decimal(1):
            raise ValueError("btas.regime fractions must be in (0, 1]")
        return self

    @property
    def lookback_buckets(self) -> int:
        return _buckets(self.lookback, "btas.regime.lookback")


class TelegramSettings(BaseModel):
    """Outbound Telegram alerts. The bot token and chat id stay in the environment."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False


class AlertSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    telegram: TelegramSettings = Field(default_factory=TelegramSettings)


class IndicatorSettings(BaseModel):
    """Approved EMA, RSI, MACD, Bollinger, and ATR parameters. The interval is 5-minute spot bars."""

    model_config = ConfigDict(extra="forbid")

    version: str = "btas-indicators-v1"
    interval: str = "5m"
    ema_lengths: list[int] = Field(default_factory=lambda: [12, 26, 50])
    rsi_length: int = 14
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    bollinger_length: int = 20
    bollinger_stdev: Decimal = Decimal(2)
    atr_length: int = 14
    incremental: bool = False
    warmup_bars: int = 500

    @field_validator("bollinger_stdev", mode="before")
    @classmethod
    def as_decimal(cls, value: object) -> Decimal:
        return _decimal(value)

    @field_validator("version")
    @classmethod
    def named(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("btas.indicators.version is required")
        return value

    @field_validator("interval")
    @classmethod
    def five_minutes(cls, value: str) -> str:
        if value != "5m":
            raise ValueError("btas.indicators.interval must be 5m")
        return value

    @model_validator(mode="after")
    def bounds(self) -> IndicatorSettings:
        lengths = [self.rsi_length, self.macd_fast, self.macd_slow, self.macd_signal, self.bollinger_length, self.atr_length]
        if any(length < 1 for length in [*lengths, *self.ema_lengths]) or len(set(self.ema_lengths)) != len(self.ema_lengths):
            raise ValueError("btas.indicators lengths must be unique and >= 1")
        if self.macd_fast >= self.macd_slow:
            raise ValueError("btas.indicators macd_fast must be shorter than macd_slow")
        if self.bollinger_stdev <= 0:
            raise ValueError("btas.indicators.bollinger_stdev must be > 0")
        if self.warmup_bars < 1:
            raise ValueError("btas.indicators.warmup_bars must be >= 1")
        needed = max(
            [
                *self.ema_lengths,
                self.rsi_length + 1,
                self.macd_slow + self.macd_signal,
                self.bollinger_length,
                self.atr_length,
            ]
        )
        if self.warmup_bars < needed:
            raise ValueError("btas.indicators.warmup_bars must cover the longest indicator window")
        return self


class BtasSettings(BaseModel):
    """Research configuration. A method block left unset (None) keeps that pass reporting method_not_configured."""

    model_config = ConfigDict(extra="forbid")

    windows: list[str] = Field(
        default_factory=lambda: ["5m", "15m", "1h", "4h", "24h", "7d", "30d"]
    )
    score_weights_pct: dict[str, int] = Field(
        default_factory=lambda: {
            "capital_flow": 25,
            "price_momentum": 20,
            "whale_behavior": 15,
            "trading_volume": 15,
            "liquidity": 10,
            "subnet_fundamentals": 10,
            "market_regime": 5,
        }
    )
    quote_sizes_tao: list[Decimal] = Field(default_factory=list)
    scoring: ScoringSettings | None = None
    correlation: CorrelationSettings | None = None
    regime: RegimeSettings | None = None
    indicators: IndicatorSettings | None = None
    alert_cooldown_seconds: int | None = 3600
    alerts: AlertSettings = Field(default_factory=AlertSettings)
    schedule_seconds: int | None = None

    @field_validator("windows")
    @classmethod
    def known_windows(cls, value: list[str]) -> list[str]:
        allowed = {"5m", "15m", "1h", "4h", "24h", "7d", "30d"}
        if not value or any(window not in allowed for window in value) or len(value) != len(set(value)):
            raise ValueError("btas.windows must be unique names from the approved set")
        return value

    @field_validator("score_weights_pct")
    @classmethod
    def weights_sum(cls, value: dict[str, int]) -> dict[str, int]:
        expected = {
            "capital_flow",
            "price_momentum",
            "whale_behavior",
            "trading_volume",
            "liquidity",
            "subnet_fundamentals",
            "market_regime",
        }
        if set(value) != expected or any(weight < 0 for weight in value.values()) or sum(value.values()) != 100:
            raise ValueError("btas.score_weights_pct must name the seven factors and sum to 100")
        return value

    @field_validator("quote_sizes_tao", mode="before")
    @classmethod
    def quote_decimals(cls, value: object) -> list[Decimal]:
        if not isinstance(value, list):
            raise ValueError("btas.quote_sizes_tao must be a list")
        sizes = [Decimal(str(item)) for item in value]
        if any(size <= 0 for size in sizes):
            raise ValueError("btas.quote_sizes_tao values must be > 0")
        return sizes

    @field_validator("alert_cooldown_seconds", "schedule_seconds")
    @classmethod
    def unset_or_positive(cls, value: int | None) -> int | None:
        if value is not None and value < 1:
            raise ValueError("btas intervals and minimums must be >= 1 when set")
        return value


class BtbsRiskSettings(BaseModel):
    """Optional order gates for `app.backtesting.risk.RiskPolicy`. Unset means the gate is off."""

    model_config = ConfigDict(extra="forbid")

    max_positions: int | None = None
    max_order_tao: Decimal | None = None
    max_drawdown_tao: Decimal | None = None
    max_loss_tao: Decimal | None = None
    max_concentration_bps: int | None = None
    enforce_reserve: bool = True

    @field_validator("max_order_tao", "max_drawdown_tao", "max_loss_tao", mode="before")
    @classmethod
    def positive_tao(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        amount = _decimal(value)
        if amount <= 0:
            raise ValueError("btbs.risk TAO limits must be > 0 when set")
        return amount

    @field_validator("max_positions", "max_concentration_bps")
    @classmethod
    def positive_count(cls, value: int | None) -> int | None:
        if value is not None and value < 1:
            raise ValueError("btbs.risk counts must be >= 1 when set")
        return value


class BtbsSettings(BaseModel):
    """Historical simulation. Fills use stored runtime quotes; the risk-free rate is never assumed."""

    model_config = ConfigDict(extra="forbid")

    bar_interval: str = "5m"
    history_bars: int = 64
    risk_free_per_period: Decimal | None = None
    max_quote_rounds: int = 200
    max_quotes_per_run: int = 2000
    quote_concurrency: int = 1
    risk: BtbsRiskSettings = Field(default_factory=BtbsRiskSettings)

    @field_validator("bar_interval")
    @classmethod
    def known_interval(cls, value: str) -> str:
        if value not in DURATION_SECONDS:
            raise ValueError(f"btbs.bar_interval must be one of {sorted(DURATION_SECONDS)}")
        return value

    @field_validator("risk_free_per_period", mode="before")
    @classmethod
    def risk_free(cls, value: object) -> Decimal | None:
        return None if value is None else _decimal(value)

    @field_validator("history_bars", "max_quote_rounds", "max_quotes_per_run", "quote_concurrency")
    @classmethod
    def at_least_one(cls, value: int) -> int:
        if value < 1:
            raise ValueError("btbs counts must be >= 1")
        return value


class ResearchSettings(BaseModel):
    """Paper-research defaults. Every number is owner-changeable and is not a measured result.

    `config_version` changes when a default changes. The API key is not a field here.
    """

    model_config = ConfigDict(extra="forbid")

    config_version: str = "research-snapshot-v1"
    eligibility_version: str = "shortlist-eligibility-v1"
    shortlist_cap: int = 3
    min_reserve_tao: Decimal = Decimal("100")
    min_age_blocks: int = 7200
    max_round_trip_impact: Decimal = Decimal("0.05")
    reference_size_tao: Decimal = Decimal("1")
    deregistration_risk_excludes: bool = False
    near_bottom_count: int = 16
    chain_settings_version: str = "chain-settings-v1"
    strategy_name: str = "momentum"
    strategy_version: str = "0"
    horizon_bars: int = 24
    risk_budget: Decimal = Decimal("0.01")
    stop_distance: Decimal = Decimal("0.05")
    starting_tao: Decimal = Decimal("100")
    fill_delay_blocks: int = 1
    delay_sensitivity_blocks: list[int] = Field(default_factory=lambda: [0, 5])
    max_adverse_move: Decimal = Decimal("0.02")
    max_pool_share: Decimal = Decimal("0.02")
    max_open_positions: int = 3
    max_subnet_share: Decimal = Decimal("0.34")
    max_total_exposure: Decimal = Decimal("0.90")
    min_cash_reserve_tao: Decimal = Decimal("1")
    allow_scale_in: bool = False
    max_tranches: int = 1
    kill_drawdown_pct: Decimal = Decimal("0.10")
    kill_flatten: bool = False
    kill_forward_multiple: Decimal = Decimal("2")
    kill_consecutive_losses: int = 3
    chain_reserve_multiple: int = 1000
    min_stake_tao: Decimal = Decimal("0.002")
    yield_mode: Literal["not_modeled"] = "not_modeled"
    policy_version: str = "btrs-policy-v3"

    @field_validator(
        "min_reserve_tao",
        "max_round_trip_impact",
        "reference_size_tao",
        "risk_budget",
        "stop_distance",
        "starting_tao",
        "max_adverse_move",
        "max_pool_share",
        "max_subnet_share",
        "max_total_exposure",
        "min_cash_reserve_tao",
        "kill_drawdown_pct",
        "kill_forward_multiple",
        "min_stake_tao",
        mode="before",
    )
    @classmethod
    def as_decimal(cls, value: object) -> Decimal:
        return _decimal(value)

    @field_validator(
        "shortlist_cap",
        "min_age_blocks",
        "near_bottom_count",
        "horizon_bars",
        "max_open_positions",
        "max_tranches",
        "kill_consecutive_losses",
        "chain_reserve_multiple",
    )
    @classmethod
    def at_least_one(cls, value: int) -> int:
        if value < 1:
            raise ValueError("research counts must be >= 1")
        return value

    @model_validator(mode="after")
    def bounds(self) -> ResearchSettings:
        if self.fill_delay_blocks < 0:
            raise ValueError("research fill delay must be >= 0")
        if any(item < 0 for item in self.delay_sensitivity_blocks):
            raise ValueError("research delay sensitivity must be >= 0")
        if self.yield_mode != "not_modeled":
            raise ValueError("research yield_mode stays not_modeled until observed emissions are stored")
        if self.min_stake_tao <= 0 or self.chain_reserve_multiple < 1:
            raise ValueError("research stake bounds are out of range")
        return self


class ResearchAgentSettings(BaseModel):
    """Non-secret model defaults. The API key is never a field."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    provider: str = "xai"
    api_style: Literal["responses", "chat_completions"] = "responses"
    base_url: str = "https://api.x.ai/v1"
    model: str = "grok-4.7"
    temperature: float = 0
    max_tokens: int = 1024
    timeout_seconds: int = 30
    connect_timeout_seconds: int = 10
    max_calls_per_run: int = 6
    max_retries_per_read: int = 1
    run_deadline_seconds: int = 60
    max_tokens_per_run: int = 8000
    config_version: str = "research-agent-model-v1"

    @field_validator("temperature")
    @classmethod
    def temperature_bounds(cls, value: float) -> float:
        if not 0 <= value <= 2:
            raise ValueError("research_agent.temperature must be from 0 to 2")
        return value

    @field_validator("base_url")
    @classmethod
    def https_base(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("research_agent.base_url must start with https://")
        return value.rstrip("/")

    @field_validator(
        "max_tokens",
        "timeout_seconds",
        "connect_timeout_seconds",
        "max_calls_per_run",
        "run_deadline_seconds",
        "max_tokens_per_run",
    )
    @classmethod
    def positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("research_agent limits must be >= 1")
        return value

    @field_validator("max_retries_per_read")
    @classmethod
    def retries(cls, value: int) -> int:
        if value < 0:
            raise ValueError("research_agent.max_retries_per_read must be >= 0")
        return value


class OutsideSignalSettings(BaseModel):
    """Automatic X-call collection. Off until the owner turns it on. No key is stored here."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    interval_seconds: int = 900
    lookback_days: int = 1
    horizon_blocks: int = 600
    block_seconds: int = 12
    max_calls_per_hour: int = 6
    max_tokens_per_hour: int = 50000
    max_turns: int = 2
    input_usd_per_million: Decimal = Decimal("2")
    cached_input_usd_per_million: Decimal = Decimal("0.50")
    output_usd_per_million: Decimal = Decimal("6")
    posts_usd_per_thousand: Decimal = Decimal("5")
    users_usd_per_thousand: Decimal = Decimal("10")
    handles: list[str] = Field(default_factory=list)

    @field_validator("handles")
    @classmethod
    def bare_handles(cls, value: list[str]) -> list[str]:
        cleaned = []
        for handle in value:
            name = handle.strip().lstrip("@")
            if name:
                cleaned.append(name)
        return cleaned

    @field_validator(
        "interval_seconds",
        "lookback_days",
        "horizon_blocks",
        "block_seconds",
        "max_calls_per_hour",
        "max_tokens_per_hour",
        "max_turns",
    )
    @classmethod
    def positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("outside_signals limits must be >= 1")
        return value


class StrategyPublisherSettings(BaseModel):
    """Publisher inputs. The regime map stays off until the owner enables it."""

    model_config = ConfigDict(extra="forbid")

    holdings_account: str | None = None
    regime_map_enabled: bool = False
    regime_map: dict[str, str] = Field(default_factory=lambda: {"sideways": "range_bound"})
    regime_uncertain_max_abs_t: Decimal = Decimal("2")
    relative_pairs: list[list[int]] = Field(default_factory=list)
    derive_pairs: bool = False
    pair_min_correlation: Decimal = Decimal("0.5")
    pair_min_observations: int = 30
    training_bars: int = 48
    eval_bars: int = 12
    max_derived_pairs: int = 5
    reference_size_tao: Decimal = Decimal("1")
    challengers_enabled: bool = False
    max_challengers: int = 1

    @field_validator("pair_min_correlation", "reference_size_tao", "regime_uncertain_max_abs_t", mode="before")
    @classmethod
    def publisher_decimals(cls, value: object) -> Decimal:
        return _decimal(value)

    @field_validator("regime_uncertain_max_abs_t")
    @classmethod
    def uncertain_t_positive(cls, value: Decimal) -> Decimal:
        if value <= 0:
            raise ValueError("strategy_publisher.regime_uncertain_max_abs_t must be positive")
        return value

    @field_validator("relative_pairs")
    @classmethod
    def pair_shape(cls, value: list[list[int]]) -> list[list[int]]:
        for pair in value:
            if len(pair) != 2 or pair[0] == pair[1] or any(item < 1 for item in pair):
                raise ValueError("strategy_publisher.relative_pairs entries are two different lifecycle ids")
        return value

    @field_validator("training_bars", "eval_bars", "max_derived_pairs", "pair_min_observations")
    @classmethod
    def publisher_counts(cls, value: int) -> int:
        if value < 1:
            raise ValueError("strategy_publisher counts must be >= 1")
        return value

    @field_validator("max_challengers")
    @classmethod
    def challenger_cap(cls, value: int) -> int:
        if value < 0:
            raise ValueError("strategy_publisher.max_challengers must be zero or more")
        return value


class PaperRiskSettings(BaseModel):
    """Position cap for the paper worker. A new lifecycle that is already held is refused unless scale-in is on."""

    model_config = ConfigDict(extra="forbid")

    max_open_positions: int = 3
    allow_scale_in: bool = False
    policy_version: str = "btrs-paper-policy-v1"

    @field_validator("max_open_positions")
    @classmethod
    def at_least_one_position(cls, value: int) -> int:
        if value < 1:
            raise ValueError("paper.risk.max_open_positions must be >= 1")
        return value

    @field_validator("policy_version")
    @classmethod
    def version_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("paper.risk.policy_version is required")
        return value


class PaperFollowSettings(BaseModel):
    """Follow mode may jump a stale cursor. --run does not use this."""

    model_config = ConfigDict(extra="forbid")

    max_lag_blocks: int = 150
    skip_ahead: bool = True

    @field_validator("max_lag_blocks")
    @classmethod
    def lag_non_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("paper.follow.max_lag_blocks must be zero or more")
        return value


class PaperQuoteSettings(BaseModel):
    """How many runtime quotes paper reads at once. The chain call stays read-only."""

    model_config = ConfigDict(extra="forbid")

    concurrency: int = 8
    attempts: int = 3
    backoff_seconds: float = 0.5
    backoff_cap_seconds: float = 8

    @field_validator("concurrency", "attempts")
    @classmethod
    def at_least_one(cls, value: int) -> int:
        if value < 1:
            raise ValueError("paper.quotes counts must be >= 1")
        return value

    @field_validator("backoff_seconds", "backoff_cap_seconds")
    @classmethod
    def non_negative(cls, value: float) -> float:
        if value < 0:
            raise ValueError("paper.quotes backoff must be >= 0")
        return value


class PaperSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    follow: PaperFollowSettings = Field(default_factory=PaperFollowSettings)
    quotes: PaperQuoteSettings = Field(default_factory=PaperQuoteSettings)
    risk: PaperRiskSettings = Field(default_factory=PaperRiskSettings)
    # Off until a follow pass quotes buys it has just validated. The next pass
    # still quotes them when this stays false.
    quote_after_validate: bool = False
    # Off until follow wakes on a stored finalized block and newly eligible
    # BUY retries are taken ahead of the oldest-first recheck backlog.
    wake_on_block: bool = False


class RealtimeSettings(BaseModel):
    """Shadow feature store. Off, Redis is not contacted and decisions are unchanged."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    redis_url: str | None = None
    block_window: int = 25
    bar_window: int = 64
    intake: bool = False
    strategy_on_block: bool = False
    inline_policy: bool = False
    paper_on_signal: bool = False
    trace: bool = False

    @field_validator("block_window", "bar_window")
    @classmethod
    def at_least_one_block(cls, value: int) -> int:
        if value < 1:
            raise ValueError("realtime windows must be >= 1")
        return value


class Settings(BaseModel):
    """Runtime settings. Secrets stay optional strings and are never logged."""

    model_config = ConfigDict(extra="forbid")

    database_url: str | None = None
    database_url_reader: str | None = None
    mode: Literal["test", "production"] | None = None
    production_approved: bool = False
    chain: ChainSettings
    api: ApiSettings = Field(default_factory=ApiSettings)
    log: LogSettings = Field(default_factory=LogSettings)
    collection: CollectionSettings = Field(default_factory=CollectionSettings)
    snapshots: SnapshotSettings = Field(default_factory=SnapshotSettings)
    quotes: QuoteSettings = Field(default_factory=QuoteSettings)
    whales: WhaleSettings = Field(default_factory=WhaleSettings)
    anomalies: AnomalySettings = Field(default_factory=AnomalySettings)
    btas: BtasSettings = Field(default_factory=BtasSettings)
    btbs: BtbsSettings = Field(default_factory=BtbsSettings)
    research: ResearchSettings = Field(default_factory=ResearchSettings)
    research_agent: ResearchAgentSettings = Field(default_factory=ResearchAgentSettings)
    outside_signals: OutsideSignalSettings = Field(default_factory=OutsideSignalSettings)
    paper: PaperSettings = Field(default_factory=PaperSettings)
    realtime: RealtimeSettings = Field(default_factory=RealtimeSettings)
    strategy_publisher: StrategyPublisherSettings = Field(default_factory=StrategyPublisherSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    auth_secret: str | None = Field(default=None, repr=False)
    taostats_api_key: str | None = None
    coingecko_api_key: str | None = None

    @field_validator("auth_secret")
    @classmethod
    def long_secret(cls, value: str | None) -> str | None:
        if value is not None and len(value) < 32:
            raise ValueError("BTIS_AUTH_SECRET must be at least 32 characters")
        return value

    @property
    def taostats_enabled(self) -> bool:
        return bool(self.taostats_api_key)

    @property
    def coingecko_api_key_configured(self) -> bool:
        return bool(self.coingecko_api_key)
