# Mission 14 alerts

`raise_alerts` in `app/backtesting/alerts.py` runs after the lifecycle events. It uses `app.monitoring.incidents.record`. `execution_enabled` stays false.

The drift readings are `INSUFFICIENT_DATA`, so no drift incident is opened. The analytics checkpoint is behind the stored head, so one warning named `analytics_checkpoint_behind` is opened. Its action is to read the stored evidence. A second call finds that open row and inserts nothing.

The test rolled the incident back. The schema head stays `0036_monitoring_lifecycles`.
