import pytest
from pyefis.common import bounds, non_finite


def test_bounds_below_min():
    assert bounds(0, 10, -5) == 0


def test_bounds_above_max():
    assert bounds(0, 10, 15) == 10


def test_bounds_within_range():
    assert bounds(0, 10, 5) == 5


def test_bounds_on_min():
    assert bounds(0, 10, 0) == 0


def test_bounds_on_max():
    assert bounds(0, 10, 10) == 10


if __name__ == "__main__":
    pytest.main()


@pytest.mark.parametrize("value", [float("nan"), -float("nan"),
                                   float("inf"), -float("inf")])
def test_non_finite_floats(value):
    assert non_finite(value)


@pytest.mark.parametrize("value", [0.0, -1.5, 1e308, 0, 7, True, False,
                                   "nan", "", None, b"x", [float("nan")]])
def test_non_finite_is_false_for_everything_else(value):
    """Total over every type: BugBinding serves int, bool and str keys too."""
    assert not non_finite(value)
