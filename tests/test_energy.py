"""Tests for the power-to-energy accumulator (no Home Assistant needed)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import pytest

_PATH = Path(__file__).parents[1] / "custom_components" / "trendnet_pdu" / "energy.py"
_spec = importlib.util.spec_from_file_location("trendnet_pdu_energy", _PATH)
assert _spec and _spec.loader
energy = importlib.util.module_from_spec(_spec)
sys.modules["trendnet_pdu_energy"] = energy  # dataclasses look the module up
_spec.loader.exec_module(energy)

GAP = 120.0


def test_first_sample_adds_nothing() -> None:
    acc = energy.EnergyAccumulator()
    assert acc.add_sample(100.0, 0.0, GAP) is False
    assert acc.energy_kwh == 0.0


def test_left_riemann_sum() -> None:
    acc = energy.EnergyAccumulator()
    acc.add_sample(1000.0, 0.0, GAP)
    # 1000 W held for 36 s = 0.01 kWh, even though the next reading is 0 W.
    assert acc.add_sample(0.0, 36.0, GAP) is True
    assert acc.energy_kwh == pytest.approx(0.01)
    # 0 W for the next interval adds nothing.
    assert acc.add_sample(500.0, 72.0, GAP) is False
    assert acc.energy_kwh == pytest.approx(0.01)


def test_one_hour_of_polls() -> None:
    acc = energy.EnergyAccumulator()
    for i in range(241):  # 15 s polls for one hour
        acc.add_sample(60.0, i * 15.0, GAP)
    assert acc.energy_kwh == pytest.approx(0.06)


def test_long_gap_is_not_counted() -> None:
    acc = energy.EnergyAccumulator(energy_kwh=1.5)
    acc.add_sample(1000.0, 0.0, GAP)
    assert acc.add_sample(1000.0, 3600.0, GAP) is False
    assert acc.energy_kwh == 1.5
    # Counting resumes from the reading after the gap.
    acc.add_sample(1000.0, 3636.0, GAP)
    assert acc.energy_kwh == pytest.approx(1.51)


def test_unavailable_reading_breaks_the_chain() -> None:
    acc = energy.EnergyAccumulator()
    acc.add_sample(1000.0, 0.0, GAP)
    acc.add_sample(None, 15.0, GAP)  # counts the 15 s before it went unavailable
    assert acc.energy_kwh == pytest.approx(1000 * 15 / 3_600_000)
    before = acc.energy_kwh
    acc.add_sample(1000.0, 30.0, GAP)  # no previous reading: nothing added
    assert acc.energy_kwh == before


def test_negative_or_backwards_values_add_nothing() -> None:
    acc = energy.EnergyAccumulator()
    acc.add_sample(-5.0, 0.0, GAP)
    assert acc.add_sample(100.0, 15.0, GAP) is False
    assert acc.add_sample(100.0, 10.0, GAP) is False  # clock went backwards
    assert acc.energy_kwh == 0.0
