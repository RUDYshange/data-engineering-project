"""Unit tests for M2 billing formulas, data units, and FX conversions."""

import pytest

from hvs.billing import (
    GIB_BYTES,
    calculate_data_cost_zar,
    calculate_mid_price,
    calculate_voice_cost_zar,
    convert_zar_to_wak,
)


def test_one_gib_data_vector_is_49_zar() -> None:
    # 1,073,741,824 bytes (1 GiB) must cost 49 ZAR (not 4 ZAR)
    half_gib = GIB_BYTES // 2
    cost = calculate_data_cost_zar(half_gib, GIB_BYTES - half_gib)
    assert cost == pytest.approx(49.0)


def test_voice_cost_per_second() -> None:
    assert calculate_voice_cost_zar(60) == pytest.approx(1.0)
    assert calculate_voice_cost_zar(90) == pytest.approx(1.5)
    assert calculate_voice_cost_zar(0) == pytest.approx(0.0)


def test_mid_price_calculation() -> None:
    assert calculate_mid_price(2.00, 2.02) == pytest.approx(2.01)


def test_zar_to_wak_conversion_vector() -> None:
    # Plan vector: 12 ZAR at MRVZAR=2 and WAKMRV=3 -> 2 WAK
    wak = convert_zar_to_wak(12.0, mrv_zar=2.0, wak_mrv=3.0)
    assert wak == pytest.approx(2.0)


def test_end_to_end_gib_to_wak() -> None:
    cost_zar = calculate_data_cost_zar(GIB_BYTES, 0)
    wak = convert_zar_to_wak(cost_zar, mrv_zar=2.0, wak_mrv=3.5)
    assert wak == pytest.approx(7.0)


def test_invalid_rates_and_negative_inputs_raise() -> None:
    with pytest.raises(ValueError):
        convert_zar_to_wak(10.0, mrv_zar=0.0, wak_mrv=3.0)
    with pytest.raises(ValueError):
        convert_zar_to_wak(10.0, mrv_zar=2.0, wak_mrv=-1.0)
    with pytest.raises(ValueError):
        calculate_mid_price(2.05, 2.00)
    with pytest.raises(ValueError):
        calculate_data_cost_zar(-1, 100)
    with pytest.raises(ValueError):
        calculate_voice_cost_zar(-5)
