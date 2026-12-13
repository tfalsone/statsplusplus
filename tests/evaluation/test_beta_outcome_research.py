"""The Beta-model distribution and its math live in ``scripts/research`` (moved out of the package, review §7a R1#6).
These checks keep the research scripts that import them honest."""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "research"))
from beta_math import beta_cdf, beta_ppf  # noqa: E402
from beta_outcome import OutcomeDist  # noqa: E402


def test_beta_cdf_known_values():
    assert beta_cdf(0.3, 1, 1) == pytest.approx(0.3)
    assert beta_cdf(0.5, 2, 2) == pytest.approx(0.5)
    assert beta_cdf(0.25, 2, 2) == pytest.approx(0.15625)      # 3x^2 - 2x^3
    assert beta_cdf(0.5, 0.5, 0.5) == pytest.approx(0.5)
    assert beta_cdf(0.7, 3.5, 1) == pytest.approx(0.7 ** 3.5)
    assert beta_cdf(0.2, 0.5, 0.5) == pytest.approx(2 / math.pi * math.asin(math.sqrt(0.2)))


def test_beta_ppf_inverts_cdf():
    for a, b in ((1.5, 2.5), (0.2, 3.8)):
        for q in (0.05, 0.3, 0.5, 0.9):
            assert beta_cdf(beta_ppf(q, a, b), a, b) == pytest.approx(q, abs=1e-9)


def test_floored_mean_matches_a_numeric_integral_of_the_distribution():
    for floor_war, ceil_war, bust, mean in ((-1.2, 3.0, 0.3, 0.45), (-0.4, 1.5, 0.0, 0.6), (0.3, 2.0, 0.2, 0.5), (-2.0, -0.5, 0.1, 0.5)):
        d = OutcomeDist(floor_war, ceil_war, bust, mean, 4.0, 0.5, 2.0, 4.2)
        numeric = sum(w * max(v, 0.0) for w, v in d.points(4000))
        assert d.mean_war_floored(0.0) == pytest.approx(numeric, abs=2e-3)
        assert d.mean_war_floored(-9.0) == pytest.approx(d.mean_war)
