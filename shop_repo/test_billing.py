import pytest

from billing import bill


def test_wedding_cards():
    assert bill("wedding_card", 500) == 9000


def test_banner():
    assert bill("banner", 2) == 900


def test_zero_quantity_is_refused():
    with pytest.raises(ValueError):
        bill("banner", 0)
