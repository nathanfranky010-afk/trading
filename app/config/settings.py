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


class LogSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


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


class Settings(BaseModel):
    """Runtime settings. Secrets stay optional strings and are never logged."""

    model_config = ConfigDict(extra="forbid")

    database_url: str | None = None
    database_url_reader: str | None = None
    chain: ChainSettings
    api: ApiSettings = Field(default_factory=ApiSettings)
    log: LogSettings = Field(default_factory=LogSettings)
    snapshots: SnapshotSettings = Field(default_factory=SnapshotSettings)
    quotes: QuoteSettings = Field(default_factory=QuoteSettings)
    whales: WhaleSettings = Field(default_factory=WhaleSettings)
    taostats_api_key: str | None = None
    coingecko_api_key: str | None = None

    @property
    def taostats_enabled(self) -> bool:
        return bool(self.taostats_api_key)

    @property
    def coingecko_api_key_configured(self) -> bool:
        return bool(self.coingecko_api_key)
