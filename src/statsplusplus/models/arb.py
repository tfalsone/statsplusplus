"""Fitted pitcher arbitration salary (pitcher evaluation step 7 review, C). Built by ``data.arb_fit``."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ArbFit:
    """``salary = minimum * smear * exp(a + b * WAR + c * (arbitration year - 1))``, floored at the minimum. ``n`` is the
    league's contract sample and ``w`` the weight on its own fit (the rest is the pooled prior). ``smear_sp`` /
    ``smear_rp`` are Duan's retransformation factors (the mean of exp(residual) of the league's contracts on this fit),
    because exp of a log fit is near the median award, below the mean; one value for both roles unless their residual
    variances differ (``data.arb_fit``)."""

    a: float
    b: float
    c: float
    n: int
    w: float
    smear_sp: float = 1.0
    smear_rp: float = 1.0

    def salary(self, war: float, arb_year: int, min_sal: float, bucket: str = "RP") -> int:
        smear = self.smear_sp if bucket == "SP" else self.smear_rp
        return int(round(max(float(min_sal),
                             float(min_sal) * smear * math.exp(self.a + self.b * war + self.c * (arb_year - 1)))))
