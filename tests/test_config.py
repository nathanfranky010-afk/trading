from decimal import Decimal
from pathlib import Path

import pytest

from app.config.loader import load_config, project_root
from app.core.errors import ConfigError

BASE = project_root() / "config" / "base.yaml"
MISSING_ENV = Path("/tmp/btis-no-such-env-file")


def _write_config(directory: Path, body: str) -> Path:
    path = directory / "config.yaml"
    path.write_text(body, encoding="utf-8")
    return path


MINIMAL = """
chain:
  network: finney
  endpoint: wss://entrypoint-finney.opentensor.ai:443
  fallback_endpoints: []
  archive_endpoints: []
api:
  host: 127.0.0.1
  port: 8080
"""


def test_project_config_loads_without_database() -> None:
    settings = load_config(
        BASE,
        require_database=False,
        environ={},
        env_file=MISSING_ENV,
    )
    assert settings.database_url is None
    assert settings.chain.network == "finney"
    assert settings.chain.endpoint == "wss://entrypoint-finney.opentensor.ai:443"
    assert settings.chain.retry_forever is False
    assert settings.api.host == "127.0.0.1"
    assert settings.snapshots.interval_blocks == 1
    assert settings.quotes.sizes_tao == [1, 10, 100, 1000]
    assert settings.whales.absolute_tao == Decimal("1000")
    assert settings.btas.score_weights_pct["capital_flow"] == 25
    assert sum(settings.btas.score_weights_pct.values()) == 100
    assert settings.btas.quote_sizes_tao == [Decimal(1), Decimal(10), Decimal(100), Decimal(1000)]
    assert settings.btas.quote_sizes_tao == [Decimal(size) for size in settings.quotes.sizes_tao]
    assert settings.btas.scoring.lookback_buckets == 288
    assert settings.btas.correlation.windows == {"24h": "5m", "7d": "1h", "30d": "1h"}
    assert settings.btas.regime.t_trend == Decimal("2.0")
    assert settings.anomalies.min_active_returns == 10
    assert settings.taostats_enabled is False
    assert settings.collection.live_concurrency == 4
    assert settings.collection.live_request_interval_seconds == 0.25
    assert settings.collection.live_limit_backoff_seconds == 2


def test_live_concurrency_can_be_set_from_the_environment() -> None:
    settings = load_config(
        BASE,
        require_database=False,
        environ={"BTIS_LIVE_CONCURRENCY": "2", "BTIS_LIVE_REQUEST_INTERVAL": "0.5"},
        env_file=MISSING_ENV,
    )
    assert settings.collection.live_concurrency == 2
    assert settings.collection.live_request_interval_seconds == 0.5
    with pytest.raises(ConfigError, match="BTIS_LIVE_CONCURRENCY"):
        load_config(
            BASE,
            require_database=False,
            environ={"BTIS_LIVE_CONCURRENCY": "nope"},
            env_file=MISSING_ENV,
        )


def test_worker_requires_database_url(tmp_path: Path) -> None:
    path = _write_config(tmp_path, MINIMAL)
    with pytest.raises(ConfigError, match="BTIS_DATABASE_URL"):
        load_config(path, require_database=True, environ={}, env_file=MISSING_ENV)


def test_database_url_comes_from_the_environment(tmp_path: Path) -> None:
    path = _write_config(tmp_path, MINIMAL)
    settings = load_config(
        path,
        require_database=True,
        environ={"BTIS_DATABASE_URL": "postgresql://btis_writer@127.0.0.1:5432/btis"},
        env_file=MISSING_ENV,
    )
    assert settings.database_url == "postgresql://btis_writer@127.0.0.1:5432/btis"


def test_database_url_scheme_is_checked(tmp_path: Path) -> None:
    path = _write_config(tmp_path, MINIMAL)
    with pytest.raises(ConfigError, match="postgresql"):
        load_config(
            path,
            require_database=True,
            environ={"BTIS_DATABASE_URL": "mysql://btis@127.0.0.1/btis"},
            env_file=MISSING_ENV,
        )


def test_yaml_rejects_secrets(tmp_path: Path) -> None:
    path = _write_config(tmp_path, MINIMAL + "\nprivate_key: abc\n")
    with pytest.raises(ConfigError, match="private_key"):
        load_config(path, require_database=False, environ={}, env_file=MISSING_ENV)


def test_env_file_rejects_wallet_material(tmp_path: Path) -> None:
    path = _write_config(tmp_path, MINIMAL)
    env_file = tmp_path / ".env"
    env_file.write_text("BT_WALLET_PASSWORD=nope\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="BT_WALLET_PASSWORD"):
        load_config(path, require_database=False, environ={}, env_file=env_file)


def test_inherited_wallet_name_is_not_a_btis_secret(tmp_path: Path) -> None:
    path = _write_config(tmp_path, MINIMAL)
    settings = load_config(
        path,
        require_database=False,
        environ={"BT_WALLET": "validator", "BT_WALLET_HOTKEY": "miner"},
        env_file=MISSING_ENV,
    )
    assert settings.chain.network == "finney"


def test_public_bind_is_rejected(tmp_path: Path) -> None:
    path = _write_config(tmp_path, MINIMAL.replace("127.0.0.1", "0.0.0.0"))
    with pytest.raises(ConfigError, match="127.0.0.1"):
        load_config(path, require_database=False, environ={}, env_file=MISSING_ENV)


def test_retry_forever_is_rejected(tmp_path: Path) -> None:
    body = MINIMAL.replace("fallback_endpoints: []", "fallback_endpoints: []\n  retry_forever: true")
    path = _write_config(tmp_path, body)
    with pytest.raises(ConfigError, match="retry_forever"):
        load_config(path, require_database=False, environ={}, env_file=MISSING_ENV)


def test_log_level_override(tmp_path: Path) -> None:
    path = _write_config(tmp_path, MINIMAL)
    settings = load_config(
        path,
        require_database=False,
        environ={"BTIS_LOG_LEVEL": "debug"},
        env_file=MISSING_ENV,
    )
    assert settings.log.level == "DEBUG"


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(
            tmp_path / "absent.yaml",
            require_database=False,
            environ={},
            env_file=MISSING_ENV,
        )
