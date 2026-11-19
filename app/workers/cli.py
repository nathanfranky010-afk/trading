"""Shared command-line handling for the worker modules."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from app.config.loader import load_config
from app.config.settings import Settings
from app.core.logging import configure_logging


def build_parser(program: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=program)
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="YAML config file (default: config/base.yaml)",
    )
    return parser


def load_worker_settings(program: str, argv: list[str] | None, process: str) -> Settings:
    """Parse arguments, then require a database URL. `--help` exits first."""
    parser = build_parser(program)
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, process)
    logging.getLogger("btis.workers").info(
        "configuration accepted; this phase does not open the chain or the database"
    )
    return settings
