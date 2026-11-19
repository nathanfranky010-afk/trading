"""Typed non-secret configuration."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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


class CollectionSettings(BaseModel):
    """Live and historical workers do not share a concurrency budget."""

    model_config = ConfigDict(extra="forbid")

    live_concurrency: int = 1
    backfill_concurrency: int = 1

    @field_validator("live_concurrency", "backfill_concurrency")
    @classmethod
    def positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("concurrency must be >= 1")
        return value


class LogSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


class AnomalySettings(BaseModel):
    """Severity bands from the market-calculations note. They are configuration."""

    model_config = ConfigDict(extra="forbid")

    min_points: int = 30
    z_high: Decimal = Decimal("4")
    z_critical: Decimal = Decimal("6")
    cooldown_buckets: int = 1

    @field_validator("z_high", "z_critical", mode="before")
    @classmethod
    def as_decimal(cls, value: object) -> Decimal:
        return Decimal(str(value))

    @field_validator("min_points", "cooldown_buckets")
    @classmethod
    def positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("anomaly window settings must be >= 1")
        return value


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


class BtasSettings(BaseModel):
    """Research configuration. Unset knobs stay None until a method is approved."""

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
    correlation_min_observations: int | None = None
    alert_cooldown_seconds: int | None = None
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

    @field_validator("correlation_min_observations", "alert_cooldown_seconds", "schedule_seconds")
    @classmethod
    def unset_or_positive(cls, value: int | None) -> int | None:
        if value is not None and value < 1:
            raise ValueError("btas intervals and minimums must be >= 1 when set")
        return value


class Settings(BaseModel):
    """Runtime settings. Secrets stay optional strings and are never logged."""

    model_config = ConfigDict(extra="forbid")

    database_url: str | None = None
    database_url_reader: str | None = None
    chain: ChainSettings
    api: ApiSettings = Field(default_factory=ApiSettings)
    log: LogSettings = Field(default_factory=LogSettings)
    collection: CollectionSettings = Field(default_factory=CollectionSettings)
    snapshots: SnapshotSettings = Field(default_factory=SnapshotSettings)
    quotes: QuoteSettings = Field(default_factory=QuoteSettings)
    whales: WhaleSettings = Field(default_factory=WhaleSettings)
    anomalies: AnomalySettings = Field(default_factory=AnomalySettings)
    btas: BtasSettings = Field(default_factory=BtasSettings)
    taostats_api_key: str | None = None
    coingecko_api_key: str | None = None

    @property
    def taostats_enabled(self) -> bool:
        return bool(self.taostats_api_key)

    @property
    def coingecko_api_key_configured(self) -> bool:
        return bool(self.coingecko_api_key)
