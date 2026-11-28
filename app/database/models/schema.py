"""Tables from docs/DATABASE_DESIGN.md and docs/DATA_DICTIONARY.md.

Block-keyed fact tables are RANGE partitioned by block_number.
Bucket tables are RANGE partitioned by bucket_start.
blocks stays unpartitioned so other tables can reference it.
No foreign key uses ON DELETE CASCADE.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.base import RAO, RAO_PER_TAO, RATIO, USD, Base, nonnegative

INTERVALS = "('1m', '5m', '15m', '1h', '4h', '24h', '7d', '30d')"


def _interval_check(name: str = "interval_known") -> CheckConstraint:
    return CheckConstraint(f"interval IN {INTERVALS}", name=name)


class Block(Base):
    __tablename__ = "blocks"
    __table_args__ = (
        nonnegative("block_number"),
        Index("ix_blocks_block_time", "block_time"),
        CheckConstraint("source IN ('live', 'backfill')", name="source_known"),
    )

    block_number: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    block_hash: Mapped[str] = mapped_column(Text, unique=True)
    parent_hash: Mapped[str | None] = mapped_column(Text)
    state_root: Mapped[str | None] = mapped_column(Text)
    extrinsics_root: Mapped[str | None] = mapped_column(Text)
    block_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    spec_version: Mapped[int | None] = mapped_column(Integer)
    extrinsic_count: Mapped[int | None] = mapped_column(Integer)
    event_count: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(Text)
    inserted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class Extrinsic(Base):
    __tablename__ = "extrinsics"
    __table_args__ = (
        PrimaryKeyConstraint("block_number", "extrinsic_index", name="pk_extrinsics"),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_extrinsics_block_number_blocks",
        ),
        Index(
            "uq_extrinsics_hash_in_block",
            "block_number",
            "extrinsic_hash",
            unique=True,
            postgresql_where=text("extrinsic_hash IS NOT NULL"),
        ),
        Index("ix_extrinsics_module_function", "module", "function", "block_number"),
        Index("ix_extrinsics_signer", "signer", "block_number"),
        nonnegative("extrinsic_index"),
        nonnegative("fee_rao"),
        nonnegative("tip_rao"),
        CheckConstraint(
            "decode_status IS NULL OR decode_status IN ('decoded', 'undecodable')",
            name="decode_status_known",
        ),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    extrinsic_index: Mapped[int] = mapped_column(Integer)
    extrinsic_hash: Mapped[str | None] = mapped_column(Text)
    module: Mapped[str | None] = mapped_column(Text)
    function: Mapped[str | None] = mapped_column(Text)
    signer: Mapped[str | None] = mapped_column(Text)
    success: Mapped[bool | None] = mapped_column(Boolean)
    fee_rao: Mapped[Decimal | None] = mapped_column(RAO)
    tip_rao: Mapped[Decimal | None] = mapped_column(RAO)
    call_json: Mapped[dict | None] = mapped_column(JSONB)
    decode_status: Mapped[str | None] = mapped_column(Text)


class BlockchainEvent(Base):
    __tablename__ = "blockchain_events"
    __table_args__ = (
        PrimaryKeyConstraint("block_number", "event_index", name="pk_blockchain_events"),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_blockchain_events_block_number_blocks",
        ),
        ForeignKeyConstraint(
            ["block_number", "extrinsic_index"],
            ["extrinsics.block_number", "extrinsics.extrinsic_index"],
            ondelete="RESTRICT",
            name="fk_blockchain_events_extrinsic",
        ),
        Index("ix_blockchain_events_module_name", "module", "event_name", "block_number"),
        Index("ix_blockchain_events_extrinsic", "extrinsic_index", "block_number"),
        nonnegative("event_index"),
        CheckConstraint("attribute_shape IN ('tuple', 'named')", name="attribute_shape_known"),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    event_index: Mapped[int] = mapped_column(Integer)
    extrinsic_index: Mapped[int | None] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(Text)
    module: Mapped[str] = mapped_column(Text)
    event_name: Mapped[str] = mapped_column(Text)
    attributes: Mapped[dict | list] = mapped_column(JSONB)
    attribute_shape: Mapped[str] = mapped_column(Text)
    topics: Mapped[dict | list | None] = mapped_column(JSONB)


class SubnetLifecycle(Base):
    __tablename__ = "subnet_lifecycles"
    __table_args__ = (
        Index(
            "uq_subnet_lifecycles_netuid_registered",
            "netuid",
            "registered_at_block",
            unique=True,
        ),
        Index(
            "uq_subnet_lifecycles_open_netuid",
            "netuid",
            unique=True,
            postgresql_where=text("ended_block IS NULL"),
        ),
        nonnegative("netuid"),
        nonnegative("registered_at_block"),
        nonnegative("first_seen_block"),
        nonnegative("ended_block"),
        CheckConstraint("market_kind IN ('root', 'alpha_amm')", name="market_kind_known"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    netuid: Mapped[int] = mapped_column(Integer)
    registered_at_block: Mapped[int] = mapped_column(BigInteger)
    mechanism: Mapped[int | None] = mapped_column(SmallInteger)
    market_kind: Mapped[str] = mapped_column(Text)
    first_seen_block: Mapped[int] = mapped_column(BigInteger)
    ended_block: Mapped[int | None] = mapped_column(BigInteger)
    end_reason: Mapped[str | None] = mapped_column(Text)
    owner_coldkey: Mapped[str | None] = mapped_column(Text)
    owner_hotkey: Mapped[str | None] = mapped_column(Text)


class Subnet(Base):
    __tablename__ = "subnets"
    __table_args__ = (
        nonnegative("netuid"),
        nonnegative("spot_price_rao"),
        nonnegative("tao_reserve_rao"),
        nonnegative("alpha_reserve_rao"),
        nonnegative("as_of_block"),
        CheckConstraint("market_kind IN ('root', 'alpha_amm')", name="market_kind_known"),
    )

    netuid: Mapped[int] = mapped_column(Integer, primary_key=True)
    lifecycle_id: Mapped[int] = mapped_column(
        ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT"), unique=True
    )
    name: Mapped[str | None] = mapped_column(Text)
    symbol: Mapped[str | None] = mapped_column(Text)
    market_kind: Mapped[str] = mapped_column(Text)
    tempo: Mapped[int | None] = mapped_column(Integer)
    neuron_count: Mapped[int | None] = mapped_column(Integer)
    spot_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    tao_reserve_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_reserve_rao: Mapped[Decimal | None] = mapped_column(RAO)
    as_of_block: Mapped[int] = mapped_column(BigInteger)


class SubnetMetadataHistory(Base):
    __tablename__ = "subnet_metadata_history"
    __table_args__ = (
        PrimaryKeyConstraint(
            "lifecycle_id",
            "block_number",
            "field_name",
            name="pk_subnet_metadata_history",
        ),
        nonnegative("block_number"),
    )

    lifecycle_id: Mapped[int] = mapped_column(
        ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT")
    )
    block_number: Mapped[int] = mapped_column(ForeignKey("blocks.block_number", ondelete="RESTRICT"))
    field_name: Mapped[str] = mapped_column(Text)
    old_value: Mapped[dict | list | str | int | None] = mapped_column(JSONB)
    new_value: Mapped[dict | list | str | int | None] = mapped_column(JSONB)


class SubnetSnapshot(Base):
    __tablename__ = "subnet_snapshots"
    __table_args__ = (
        PrimaryKeyConstraint("block_number", "lifecycle_id", name="pk_subnet_snapshots"),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_subnet_snapshots_block_number_blocks",
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_subnet_snapshots_lifecycle_id_subnet_lifecycles",
        ),
        nonnegative("neuron_count"),
        nonnegative("burn_rao"),
        nonnegative("registration_cost_rao"),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    neuron_count: Mapped[int | None] = mapped_column(Integer)
    tempo: Mapped[int | None] = mapped_column(Integer)
    burn_rao: Mapped[Decimal | None] = mapped_column(RAO)
    registration_cost_rao: Mapped[Decimal | None] = mapped_column(RAO)
    emission_enabled: Mapped[bool | None] = mapped_column(Boolean)
    prune_signal: Mapped[int | None] = mapped_column(Integer)
    signal_kind: Mapped[str | None] = mapped_column(Text)
    spec_version: Mapped[int] = mapped_column(Integer)


class SubnetPoolSnapshot(Base):
    __tablename__ = "subnet_pool_snapshots"
    __table_args__ = (
        PrimaryKeyConstraint("block_number", "lifecycle_id", name="pk_subnet_pool_snapshots"),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_subnet_pool_snapshots_block_number_blocks",
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_subnet_pool_snapshots_lifecycle_id_subnet_lifecycles",
        ),
        nonnegative("tao_reserve_rao"),
        nonnegative("alpha_reserve_rao"),
        nonnegative("alpha_outstanding_rao"),
        nonnegative("tao_in_emission_rao"),
        nonnegative("alpha_in_emission_rao"),
        nonnegative("alpha_out_emission_rao"),
        nonnegative("pending_alpha_emission_rao"),
        nonnegative("pending_root_emission_rao"),
        nonnegative("volume_counter"),
        nonnegative("moving_price_bits"),
        nonnegative("gamma_price_bits"),
        nonnegative("quote_weight_bits"),
        nonnegative("fee_rate"),
        nonnegative("spot_price_rao"),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    tao_reserve_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_reserve_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_outstanding_rao: Mapped[Decimal | None] = mapped_column(RAO)
    tao_in_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_in_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_out_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    pending_alpha_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    pending_root_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    volume_counter: Mapped[Decimal | None] = mapped_column(RAO)
    moving_price_bits: Mapped[Decimal | None] = mapped_column(RAO)
    gamma_price_bits: Mapped[Decimal | None] = mapped_column(RAO)
    quote_weight_bits: Mapped[Decimal | None] = mapped_column(RAO)
    fee_rate: Mapped[int | None] = mapped_column(Integer)
    spot_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    dynamic_info: Mapped[dict | None] = mapped_column(JSONB)


class AlphaPriceHistory(Base):
    __tablename__ = "alpha_price_history"
    __table_args__ = (
        PrimaryKeyConstraint("block_number", "lifecycle_id", name="pk_alpha_price_history"),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_alpha_price_history_block_number_blocks",
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_alpha_price_history_lifecycle_id_subnet_lifecycles",
        ),
        nonnegative("price_rao_per_alpha"),
        CheckConstraint(
            "source IS NULL OR source IN ('swap_runtime')",
            name="source_known",
        ),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    price_rao_per_alpha: Mapped[Decimal | None] = mapped_column(RAO)
    price_tao_per_alpha: Mapped[Decimal | None] = mapped_column(
        Numeric(38, 9),
        Computed(f"price_rao_per_alpha / {RAO_PER_TAO}", persisted=True),
        comment="Display helper. Scale constant 1000000000 rao per TAO.",
    )
    source: Mapped[str | None] = mapped_column(Text)


class TaoPriceHistory(Base):
    __tablename__ = "tao_price_history"
    __table_args__ = (
        PrimaryKeyConstraint("provider", "observed_at", name="pk_tao_price_history"),
        nonnegative("price_usd"),
        nonnegative("market_cap_usd"),
        nonnegative("volume_usd"),
    )

    provider: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price_usd: Mapped[Decimal | None] = mapped_column(USD)
    market_cap_usd: Mapped[Decimal | None] = mapped_column(USD)
    volume_usd: Mapped[Decimal | None] = mapped_column(USD)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw: Mapped[dict | None] = mapped_column(JSONB)


class MarketTransaction(Base):
    __tablename__ = "market_transactions"
    __table_args__ = (
        PrimaryKeyConstraint("block_number", "event_index", name="pk_market_transactions"),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_market_transactions_block_number_blocks",
        ),
        ForeignKeyConstraint(
            ["block_number", "event_index"],
            ["blockchain_events.block_number", "blockchain_events.event_index"],
            ondelete="RESTRICT",
            name="fk_market_transactions_event",
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_market_transactions_lifecycle_id_subnet_lifecycles",
        ),
        Index("ix_market_transactions_coldkey", "coldkey", "block_number"),
        Index("ix_market_transactions_hotkey", "hotkey", "block_number"),
        nonnegative("tao_rao"),
        nonnegative("alpha_rao"),
        nonnegative("fee_rao"),
        nonnegative("tao_gross_rao"),
        nonnegative("alpha_gross_rao"),
        nonnegative("spot_price_rao"),
        CheckConstraint(
            "tx_type IN ('alpha_buy', 'alpha_sell', 'root_stake_add', 'root_stake_remove', 'stake_transfer')",
            name="tx_type_known",
        ),
        CheckConstraint(
            "fee_asset IS NULL OR fee_asset IN ('TAO', 'ALPHA')",
            name="fee_asset_known",
        ),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    event_index: Mapped[int] = mapped_column(Integer)
    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    tx_type: Mapped[str] = mapped_column(Text)
    coldkey: Mapped[str | None] = mapped_column(Text)
    hotkey: Mapped[str | None] = mapped_column(Text)
    tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_rao: Mapped[Decimal | None] = mapped_column(RAO)
    fee_rao: Mapped[Decimal | None] = mapped_column(RAO)
    tao_gross_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_gross_rao: Mapped[Decimal | None] = mapped_column(RAO)
    fee_asset: Mapped[str | None] = mapped_column(Text)
    formula_version: Mapped[str | None] = mapped_column(Text)
    spot_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    price_impact: Mapped[Decimal | None] = mapped_column(RATIO)


class MarketCandle(Base):
    __tablename__ = "market_candles"
    __table_args__ = (
        PrimaryKeyConstraint(
            "candle_basis",
            "interval",
            "bucket_start",
            "lifecycle_id",
            name="pk_market_candles",
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_market_candles_lifecycle_id_subnet_lifecycles",
        ),
        _interval_check(),
        nonnegative("open_price_rao"),
        nonnegative("high_price_rao"),
        nonnegative("low_price_rao"),
        nonnegative("close_price_rao"),
        nonnegative("buy_tao_rao"),
        nonnegative("sell_tao_rao"),
        nonnegative("buy_alpha_rao"),
        nonnegative("sell_alpha_rao"),
        nonnegative("trade_count"),
        nonnegative("vwap_numerator_rao"),
        nonnegative("vwap_denominator_rao"),
        CheckConstraint(
            "candle_basis IN ('spot_state', 'executed_trade')",
            name="candle_basis_known",
        ),
        {"postgresql_partition_by": "RANGE (bucket_start)"},
    )

    candle_basis: Mapped[str] = mapped_column(Text)
    interval: Mapped[str] = mapped_column(Text)
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    open_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    high_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    low_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    close_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    buy_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    sell_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    buy_alpha_rao: Mapped[Decimal | None] = mapped_column(RAO)
    sell_alpha_rao: Mapped[Decimal | None] = mapped_column(RAO)
    trade_count: Mapped[int | None] = mapped_column(Integer)
    volume_counter_delta: Mapped[Decimal | None] = mapped_column(RAO)
    vwap_numerator_rao: Mapped[Decimal | None] = mapped_column(RAO)
    vwap_denominator_rao: Mapped[Decimal | None] = mapped_column(RAO)


class WalletAddress(Base):
    __tablename__ = "wallet_addresses"
    __table_args__ = (nonnegative("first_seen_block"), nonnegative("last_seen_block"))

    ss58: Mapped[str] = mapped_column(Text, primary_key=True)
    first_seen_block: Mapped[int | None] = mapped_column(BigInteger)
    last_seen_block: Mapped[int | None] = mapped_column(BigInteger)


class WalletBalanceSnapshot(Base):
    __tablename__ = "wallet_balance_snapshots"
    __table_args__ = (
        PrimaryKeyConstraint("block_number", "ss58", name="pk_wallet_balance_snapshots"),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_wallet_balance_snapshots_block_number_blocks",
        ),
        ForeignKeyConstraint(
            ["ss58"],
            ["wallet_addresses.ss58"],
            ondelete="RESTRICT",
            name="fk_wallet_balance_snapshots_ss58_wallet_addresses",
        ),
        nonnegative("free_tao_rao"),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    ss58: Mapped[str] = mapped_column(Text)
    free_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    source: Mapped[str | None] = mapped_column(Text)


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"
    __table_args__ = (
        PrimaryKeyConstraint("block_number", "event_index", name="pk_wallet_transactions"),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_wallet_transactions_block_number_blocks",
        ),
        ForeignKeyConstraint(
            ["block_number", "event_index"],
            ["blockchain_events.block_number", "blockchain_events.event_index"],
            ondelete="RESTRICT",
            name="fk_wallet_transactions_event",
        ),
        nonnegative("amount_rao"),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    event_index: Mapped[int] = mapped_column(Integer)
    from_ss58: Mapped[str | None] = mapped_column(Text)
    to_ss58: Mapped[str | None] = mapped_column(Text)
    amount_rao: Mapped[Decimal | None] = mapped_column(RAO)
    transfer_kind: Mapped[str | None] = mapped_column(Text)


class WalletStakePosition(Base):
    __tablename__ = "wallet_stake_positions"
    __table_args__ = (
        PrimaryKeyConstraint(
            "block_number",
            "coldkey",
            "hotkey",
            "lifecycle_id",
            name="pk_wallet_stake_positions",
        ),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_wallet_stake_positions_block_number_blocks",
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_wallet_stake_positions_lifecycle_id_subnet_lifecycles",
        ),
        nonnegative("stake_rao"),
        nonnegative("spot_value_rao"),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    coldkey: Mapped[str] = mapped_column(Text)
    hotkey: Mapped[str] = mapped_column(Text)
    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    stake_rao: Mapped[Decimal | None] = mapped_column(RAO)
    spot_value_rao: Mapped[Decimal | None] = mapped_column(RAO)
    is_registered: Mapped[bool | None] = mapped_column(Boolean)


class CapitalFlow(Base):
    __tablename__ = "capital_flows"
    __table_args__ = (
        PrimaryKeyConstraint(
            "lifecycle_id", "interval", "bucket_start", name="pk_capital_flows"
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_capital_flows_lifecycle_id_subnet_lifecycles",
        ),
        _interval_check(),
        nonnegative("user_buy_tao_rao"),
        nonnegative("user_sell_tao_rao"),
        nonnegative("user_buy_alpha_rao"),
        nonnegative("user_sell_alpha_rao"),
        nonnegative("emission_tao_in_rao"),
        nonnegative("emission_alpha_in_rao"),
        nonnegative("emission_alpha_out_rao"),
        nonnegative("rotating_wallet_count"),
        {"postgresql_partition_by": "RANGE (bucket_start)"},
    )

    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    interval: Mapped[str] = mapped_column(Text)
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    user_buy_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    user_sell_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    user_net_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    user_buy_alpha_rao: Mapped[Decimal | None] = mapped_column(RAO)
    user_sell_alpha_rao: Mapped[Decimal | None] = mapped_column(RAO)
    root_stake_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    transfer_tao_equivalent_rao: Mapped[Decimal | None] = mapped_column(RAO)
    reserve_delta_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    protocol_residual_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    emission_tao_in_rao: Mapped[Decimal | None] = mapped_column(RAO)
    emission_alpha_in_rao: Mapped[Decimal | None] = mapped_column(RAO)
    emission_alpha_out_rao: Mapped[Decimal | None] = mapped_column(RAO)
    relative_strength: Mapped[Decimal | None] = mapped_column(RATIO)
    rotating_wallet_count: Mapped[int | None] = mapped_column(Integer)
    formula_version: Mapped[str | None] = mapped_column(Text)


class SubnetEmission(Base):
    __tablename__ = "subnet_emissions"
    __table_args__ = (
        PrimaryKeyConstraint("block_number", "lifecycle_id", name="pk_subnet_emissions"),
        ForeignKeyConstraint(
            ["block_number"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_subnet_emissions_block_number_blocks",
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_subnet_emissions_lifecycle_id_subnet_lifecycles",
        ),
        nonnegative("tao_in_emission_rao"),
        nonnegative("alpha_in_emission_rao"),
        nonnegative("alpha_out_emission_rao"),
        nonnegative("pending_alpha_emission_rao"),
        nonnegative("pending_root_emission_rao"),
        nonnegative("distribution_event_count"),
        {"postgresql_partition_by": "RANGE (block_number)"},
    )

    block_number: Mapped[int] = mapped_column(BigInteger)
    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    tao_in_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_in_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_out_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    pending_alpha_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    pending_root_emission_rao: Mapped[Decimal | None] = mapped_column(RAO)
    distribution_event_count: Mapped[int | None] = mapped_column(Integer)


class TechnicalIndicator(Base):
    __tablename__ = "technical_indicators"
    __table_args__ = (
        PrimaryKeyConstraint(
            "lifecycle_id",
            "interval",
            "bucket_start",
            "indicator",
            "parameter_set",
            name="pk_technical_indicators",
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_technical_indicators_lifecycle_id_subnet_lifecycles",
        ),
        _interval_check(),
        {"postgresql_partition_by": "RANGE (bucket_start)"},
    )

    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    interval: Mapped[str] = mapped_column(Text)
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    indicator: Mapped[str] = mapped_column(Text)
    parameter_set: Mapped[str] = mapped_column(Text)
    value: Mapped[Decimal | None] = mapped_column(Numeric)
    inputs_ready: Mapped[bool | None] = mapped_column(Boolean)
    method_version: Mapped[str | None] = mapped_column(Text)
    as_of_block: Mapped[int | None] = mapped_column(BigInteger)


class WhaleEvent(Base):
    __tablename__ = "whale_events"
    __table_args__ = (
        Index(
            "uq_whale_events_detector_event",
            "detector",
            "block_number",
            "event_index",
            "threshold_name",
            unique=True,
        ),
        nonnegative("block_number"),
        nonnegative("tao_rao"),
        nonnegative("alpha_rao"),
        nonnegative("value_tao_rao"),
        CheckConstraint(
            "event_type IN ('large_transfer', 'large_buy', 'large_sell', 'accumulation', 'distribution', 'subnet_entry', 'subnet_exit', 'owner_activity')",
            name="event_type_known",
        ),
        CheckConstraint(
            "threshold_name IN ('absolute_tao', 'reserve_fraction', 'percentile', 'price_impact')",
            name="threshold_name_known",
        ),
        CheckConstraint(
            "severity IN ('info', 'watch', 'high', 'critical')",
            name="severity_known",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    detector: Mapped[str] = mapped_column(Text)
    wallet: Mapped[str | None] = mapped_column(Text)
    lifecycle_id: Mapped[int | None] = mapped_column(
        ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT")
    )
    block_number: Mapped[int | None] = mapped_column(ForeignKey("blocks.block_number", ondelete="RESTRICT"))
    event_index: Mapped[int | None] = mapped_column(Integer)
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_type: Mapped[str] = mapped_column(Text)
    tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_rao: Mapped[Decimal | None] = mapped_column(RAO)
    value_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    threshold_name: Mapped[str] = mapped_column(Text)
    threshold_value: Mapped[Decimal | None] = mapped_column(Numeric)
    severity: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[dict | None] = mapped_column(JSONB)


class MarketAnomaly(Base):
    __tablename__ = "market_anomalies"
    __table_args__ = (
        Index(
            "uq_market_anomalies_detector_bucket",
            "detector",
            "lifecycle_id",
            "bucket_start",
            "method",
            unique=True,
        ),
        CheckConstraint(
            "method IN ('percent_change', 'zscore', 'mad', 'percentile', 'sma_distance', 'volume_ratio')",
            name="method_known",
        ),
        CheckConstraint("status IN ('open', 'superseded')", name="status_known"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    detector: Mapped[str] = mapped_column(Text)
    lifecycle_id: Mapped[int] = mapped_column(ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT"))
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    method: Mapped[str] = mapped_column(Text)
    parameters: Mapped[dict | None] = mapped_column(JSONB)
    observed_value: Mapped[Decimal | None] = mapped_column(Numeric)
    threshold: Mapped[Decimal | None] = mapped_column(Numeric)
    severity: Mapped[str | None] = mapped_column(Text)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text)


class TradingFeature(Base):
    __tablename__ = "trading_features"
    __table_args__ = (
        PrimaryKeyConstraint(
            "lifecycle_id",
            "interval",
            "bucket_start",
            "as_of_block",
            "feature_version",
            name="pk_trading_features",
        ),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_trading_features_lifecycle_id_subnet_lifecycles",
        ),
        _interval_check(),
        nonnegative("as_of_block"),
        nonnegative("source_max_block"),
        nonnegative("open_rao"),
        nonnegative("high_rao"),
        nonnegative("low_rao"),
        nonnegative("close_rao"),
        nonnegative("buy_volume_rao"),
        nonnegative("sell_volume_rao"),
        nonnegative("total_volume_rao"),
        nonnegative("tao_reserve_rao"),
        nonnegative("alpha_reserve_rao"),
        nonnegative("slippage_rao"),
        nonnegative("executable_buy_price_rao"),
        nonnegative("executable_sell_price_rao"),
        nonnegative("whale_buy_count"),
        nonnegative("whale_sell_count"),
        nonnegative("whale_buy_rao"),
        nonnegative("whale_sell_rao"),
        CheckConstraint(
            "availability_basis IS NULL OR availability_basis IN ('block_time', 'ingest_time')",
            name="availability_basis_known",
        ),
        {"postgresql_partition_by": "RANGE (bucket_start)"},
    )

    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    interval: Mapped[str] = mapped_column(Text)
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    as_of_block: Mapped[int] = mapped_column(BigInteger)
    feature_version: Mapped[str] = mapped_column(Text)
    open_rao: Mapped[Decimal | None] = mapped_column(RAO)
    high_rao: Mapped[Decimal | None] = mapped_column(RAO)
    low_rao: Mapped[Decimal | None] = mapped_column(RAO)
    close_rao: Mapped[Decimal | None] = mapped_column(RAO)
    simple_return: Mapped[Decimal | None] = mapped_column(RATIO)
    log_return: Mapped[Decimal | None] = mapped_column(RATIO)
    momentum: Mapped[Decimal | None] = mapped_column(RATIO)
    volatility: Mapped[Decimal | None] = mapped_column(RATIO)
    relative_performance: Mapped[Decimal | None] = mapped_column(RATIO)
    buy_volume_rao: Mapped[Decimal | None] = mapped_column(RAO)
    sell_volume_rao: Mapped[Decimal | None] = mapped_column(RAO)
    total_volume_rao: Mapped[Decimal | None] = mapped_column(RAO)
    buy_sell_ratio: Mapped[Decimal | None] = mapped_column(RATIO)
    relative_volume: Mapped[Decimal | None] = mapped_column(RATIO)
    volume_momentum: Mapped[Decimal | None] = mapped_column(RATIO)
    tao_reserve_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_reserve_rao: Mapped[Decimal | None] = mapped_column(RAO)
    reserve_growth: Mapped[Decimal | None] = mapped_column(RATIO)
    price_impact: Mapped[Decimal | None] = mapped_column(RATIO)
    slippage_rao: Mapped[Decimal | None] = mapped_column(RAO)
    executable_buy_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    executable_sell_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    net_flow_rao: Mapped[Decimal | None] = mapped_column(RAO)
    flow_momentum: Mapped[Decimal | None] = mapped_column(RATIO)
    flow_acceleration: Mapped[Decimal | None] = mapped_column(RATIO)
    relative_strength: Mapped[Decimal | None] = mapped_column(RATIO)
    sma: Mapped[Decimal | None] = mapped_column(Numeric)
    ema: Mapped[Decimal | None] = mapped_column(Numeric)
    rsi: Mapped[Decimal | None] = mapped_column(Numeric)
    macd: Mapped[Decimal | None] = mapped_column(Numeric)
    bollinger_mid: Mapped[Decimal | None] = mapped_column(Numeric)
    bollinger_upper: Mapped[Decimal | None] = mapped_column(Numeric)
    bollinger_lower: Mapped[Decimal | None] = mapped_column(Numeric)
    atr: Mapped[Decimal | None] = mapped_column(Numeric)
    vwap: Mapped[Decimal | None] = mapped_column(Numeric)
    whale_buy_count: Mapped[int | None] = mapped_column(Integer)
    whale_sell_count: Mapped[int | None] = mapped_column(Integer)
    whale_buy_rao: Mapped[Decimal | None] = mapped_column(RAO)
    whale_sell_rao: Mapped[Decimal | None] = mapped_column(RAO)
    whale_net_rao: Mapped[Decimal | None] = mapped_column(RAO)
    concentration: Mapped[Decimal | None] = mapped_column(RATIO)
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    availability_basis: Mapped[str | None] = mapped_column(Text)
    source_max_block: Mapped[int | None] = mapped_column(BigInteger)
    quality_flags: Mapped[list[str] | None] = mapped_column(ARRAY(Text))


class CollectionCheckpoint(Base):
    __tablename__ = "collection_checkpoints"

    stream: Mapped[str] = mapped_column(Text, primary_key=True)
    last_block: Mapped[int | None] = mapped_column(BigInteger)
    last_hash: Mapped[str | None] = mapped_column(Text)
    spec_version: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RuntimeUpgrade(Base):
    """One runtime upgrade seen in stored blocks. NULL fields were not observed."""

    __tablename__ = "runtime_upgrades"
    __table_args__ = (
        ForeignKeyConstraint(
            ["code_updated_block"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_runtime_upgrades_code_updated_block",
        ),
        ForeignKeyConstraint(
            ["first_block"],
            ["blocks.block_number"],
            ondelete="RESTRICT",
            name="fk_runtime_upgrades_first_block",
        ),
        CheckConstraint("code_updated_block IS NOT NULL OR first_block IS NOT NULL", name="observed"),
        CheckConstraint("(first_block IS NULL) = (to_spec IS NULL)", name="first_block_has_spec"),
        CheckConstraint(
            "code_updated_block IS NULL OR first_block IS NULL OR first_block = code_updated_block + 1",
            name="first_block_follows",
        ),
        CheckConstraint("source IN ('live', 'backfill')", name="source_known"),
        Index("ux_runtime_upgrades_code_updated_block", "code_updated_block", unique=True),
        Index("ux_runtime_upgrades_first_block", "first_block", unique=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    code_updated_block: Mapped[int | None] = mapped_column(BigInteger)
    first_block: Mapped[int | None] = mapped_column(BigInteger)
    from_spec: Mapped[int] = mapped_column(Integer)
    to_spec: Mapped[int | None] = mapped_column(Integer)
    spec_name: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


class RuntimeDecoder(Base):
    """One automatic compatibility decision. A row does not authorize trading."""

    __tablename__ = "runtime_decoders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DISCOVERED', 'METADATA_FETCHED', 'VALIDATING', 'COMPATIBLE', 'INCOMPATIBLE', 'QUARANTINED')",
            name="status_known",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("spec_name = 'node-subtensor'", name="spec_name_known"),
        CheckConstraint("position('://' in evidence) = 0", name="evidence_has_no_url"),
    )

    spec_version: Mapped[int] = mapped_column(Integer, primary_key=True)
    spec_name: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    decoder_id: Mapped[str] = mapped_column(Text)
    readset_hash: Mapped[str] = mapped_column(Text)
    metadata_sha256: Mapped[str | None] = mapped_column(Text)
    first_block: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CollectionJob(Base):
    __tablename__ = "collection_jobs"
    __table_args__ = (
        nonnegative("attempt"),
        CheckConstraint(
            "status IN ('queued', 'running', 'paused', 'completed', 'blocked')",
            name="status_known",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    start_block: Mapped[int | None] = mapped_column(BigInteger)
    end_block: Mapped[int | None] = mapped_column(BigInteger)
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cursor: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    attempt: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    rate_limit: Mapped[dict | None] = mapped_column(JSONB)


class DataQualityReport(Base):
    __tablename__ = "data_quality_reports"
    __table_args__ = (
        nonnegative("missing_count"),
        nonnegative("duplicate_count"),
        nonnegative("stale_count"),
        nonnegative("conflict_count"),
        nonnegative("unsupported_count"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("collection_jobs.id", ondelete="RESTRICT"))
    stream: Mapped[str | None] = mapped_column(Text)
    window_start: Mapped[str | None] = mapped_column(Text)
    window_end: Mapped[str | None] = mapped_column(Text)
    missing_count: Mapped[int | None] = mapped_column(Integer)
    duplicate_count: Mapped[int | None] = mapped_column(Integer)
    stale_count: Mapped[int | None] = mapped_column(Integer)
    conflict_count: Mapped[int | None] = mapped_column(Integer)
    unsupported_count: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class DataQualityIssue(Base):
    __tablename__ = "data_quality_issues"
    __table_args__ = (
        CheckConstraint(
            "status IN ('quarantined', 'resolved', 'ignored')",
            name="status_known",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("data_quality_reports.id", ondelete="RESTRICT")
    )
    block_number: Mapped[int | None] = mapped_column(BigInteger)
    object_type: Mapped[str | None] = mapped_column(Text)
    object_key: Mapped[dict | None] = mapped_column(JSONB)
    issue_code: Mapped[str] = mapped_column(Text)
    severity: Mapped[str | None] = mapped_column(Text)
    raw: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text)
    detail: Mapped[str | None] = mapped_column(Text)


class SystemHealth(Base):
    __tablename__ = "system_health"
    __table_args__ = (
        PrimaryKeyConstraint("process", "sampled_at", name="pk_system_health"),
        nonnegative("rss_bytes"),
        nonnegative("disk_free_bytes"),
    )

    process: Mapped[str] = mapped_column(Text)
    sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    chain_connected: Mapped[bool | None] = mapped_column(Boolean)
    finalized_height: Mapped[int | None] = mapped_column(BigInteger)
    committed_height: Mapped[int | None] = mapped_column(BigInteger)
    lag_blocks: Mapped[int | None] = mapped_column(BigInteger)
    database_ok: Mapped[bool | None] = mapped_column(Boolean)
    cpu_ratio: Mapped[Decimal | None] = mapped_column(RATIO)
    rss_bytes: Mapped[int | None] = mapped_column(BigInteger)
    disk_free_bytes: Mapped[int | None] = mapped_column(BigInteger)
    last_error: Mapped[str | None] = mapped_column(Text)


class OperationalStatus(Base):
    """One computed status. source_at is the stored evidence time. NULL means no sample was stored."""

    __tablename__ = "operational_status"
    __table_args__ = (
        CheckConstraint(
            "status IN ('HEALTHY', 'DEGRADED', 'BLOCKED', 'FAILED', 'UNKNOWN')",
            name="status_known",
        ),
        CheckConstraint(
            "system IN ('BTIS', 'BTAS', 'BTSS', 'BTBS', 'BTRS', 'BTPS', 'BTES')",
            name="system_known",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    system: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    source_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    detail: Mapped[str] = mapped_column(Text)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)


class OperationalIncident(Base):
    """One open cause. A repeated name and evidence updates the open row."""

    __tablename__ = "operational_incidents"
    __table_args__ = (
        CheckConstraint("severity IN ('warning', 'critical')", name="severity_known"),
        CheckConstraint("state IN ('open', 'acknowledged', 'resolved', 'suppressed')", name="state_known"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        Index(
            "uq_operational_incidents_open",
            "name",
            "evidence",
            unique=True,
            postgresql_where=text("state IN ('open', 'acknowledged')"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    first_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    suppressed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
