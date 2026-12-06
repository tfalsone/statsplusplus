"""Fitted pitcher arbitration salary (pitcher evaluation step 7 review, C). Built by ``data.arb_fit``."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ArbFit:
    """``salary = minimum * exp(a + b * WAR + c * (arbitration year - 1))``, floored at the minimum. ``n`` is the league's
    contract sample and ``w`` the weight on its own fit (the rest is the pooled prior)."""

    a: float
    b: float
    c: float
    n: int
    w: float

    def salary(self, war: float, arb_year: int, min_sal: float) -> int:
        return int(round(max(float(min_sal), float(min_sal) * math.exp(self.a + self.b * war + self.c * (arb_year - 1)))))
