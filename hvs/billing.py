"""Billing and FX conversion formulas for Member 2 (HVS Stream Worker)."""

from __future__ import annotations

GIB_BYTES: int = 1024**3  # 1,073,741,824 bytes (Decision #17)
DATA_RATE_ZAR_PER_GIB: float = 49.0
VOICE_RATE_ZAR_PER_MINUTE: float = 1.0


def calculate_data_cost_zar(up_bytes: int, down_bytes: int) -> float:
    """Calculate mobile data cost in ZAR (49 ZAR per GiB, per byte)."""
    if up_bytes < 0 or down_bytes < 0:
        raise ValueError("Byte counts cannot be negative.")
    total_bytes = up_bytes + down_bytes
    return (total_bytes * DATA_RATE_ZAR_PER_GIB) / GIB_BYTES


def calculate_voice_cost_zar(call_duration_sec: int) -> float:
    """Calculate voice/video call cost in ZAR (1 ZAR/min, per second)."""
    if call_duration_sec < 0:
        raise ValueError("Call duration cannot be negative.")
    return call_duration_sec * (VOICE_RATE_ZAR_PER_MINUTE / 60.0)


def calculate_mid_price(bid_price: float, ask_price: float) -> float:
    """Calculate FX mid-price from bid and ask prices."""
    if bid_price <= 0 or ask_price <= 0 or ask_price < bid_price:
        raise ValueError("Invalid bid/ask prices for mid-price calculation.")
    return (bid_price + ask_price) / 2.0


def convert_zar_to_wak(
    cost_zar: float, mrv_zar: float, wak_mrv: float
) -> float:
    """Convert ZAR to WAK using latest MRVZAR and WAKMRV mid-prices."""
    if mrv_zar <= 0 or wak_mrv <= 0:
        raise ValueError("Exchange rates MRVZAR and WAKMRV must be positive.")
    return cost_zar / (mrv_zar * wak_mrv)
