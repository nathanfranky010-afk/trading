"""Dashboard labels and charts. No database and no synthetic market rows."""

from decimal import Decimal

from app.api.layout import candle_svg, series_svg, tao, volume_svg


def test_null_amounts_keep_distinct_labels() -> None:
    assert "withheld" in tao(None)
    assert "no trades" in tao(None, missing="no trades")
    assert ">0<" in tao(0)
    assert "5000025" in tao(5_000_025)


def test_charts_skip_missing_points_and_draw_stored_zeros() -> None:
    line = series_svg([Decimal(1), None, Decimal(3)])
    assert line.count("M") == 2
    assert "L" not in line
    assert "#14b8a6" in line
    assert "#ef4444" in series_svg([Decimal(3), Decimal(1)])
    flat = candle_svg([(Decimal(5), Decimal(5), Decimal(5), Decimal(5))])
    assert "<rect" in flat
    volume = volume_svg([None, Decimal(0)], [Decimal(4), None])
    assert volume.count("<rect") == 2
    assert volume_svg([None], [None]) == ""
