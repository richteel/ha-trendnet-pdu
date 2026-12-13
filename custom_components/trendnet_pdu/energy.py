"""Turn the PDU's power readings into accumulated energy.

The PDU reports only instantaneous power (W). Energy (kWh) is built up from
successive readings with a left Riemann sum: the power read at one poll is
assumed to hold until the next poll. Gaps longer than ``max_gap_s`` (Home
Assistant was stopped, the PDU was unreachable) are not counted, so a restart
never adds a burst of made-up energy.

No Home Assistant imports, so this can be unit-tested on its own.
"""

from __future__ import annotations

from dataclasses import dataclass

WATT_SECONDS_PER_KWH = 3_600_000


@dataclass(slots=True)
class EnergyAccumulator:
    """Running kWh total built from power samples."""

    energy_kwh: float = 0.0
    last_power_w: float | None = None
    last_time_s: float | None = None

    def add_sample(self, power_w: float | None, time_s: float, max_gap_s: float) -> bool:
        """Record a power reading taken at ``time_s`` (seconds, monotonic or epoch).

        Returns True if the energy total changed.
        """
        changed = False
        if (
            self.last_power_w is not None
            and self.last_time_s is not None
            and 0 < time_s - self.last_time_s <= max_gap_s
        ):
            increment = max(self.last_power_w, 0.0) * (time_s - self.last_time_s) / WATT_SECONDS_PER_KWH
            if increment > 0:
                self.energy_kwh += increment
                changed = True

        if power_w is None:
            self.reset_sample()
        else:
            self.last_power_w = power_w
            self.last_time_s = time_s
        return changed

    def reset_sample(self) -> None:
        """Forget the last reading (data unavailable); keep the total."""
        self.last_power_w = None
        self.last_time_s = None
