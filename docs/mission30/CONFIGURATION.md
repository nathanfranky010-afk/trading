# Mission 30 configuration

Configuration is `m30-config-v1` and `NOT_EVALUATED`. Production approval defaults to false. The example file keeps `BTIS_PRODUCTION_APPROVED=no`. `/etc/btis/btis.env` is absent and was not opened. Drift stays empty. Execution stays disabled.

The table is `btbs.release_configurations`, revision `0192_release_configurations`. `tests/test_mission30_configuration.py` passed and rolled the row back.
