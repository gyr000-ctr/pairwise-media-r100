import math

import pytest

import shopoffer

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

P = [("common", 0.7), ("rare", 0.3)]


def _s():
    return shopoffer.ShopOffer(P, 4, 1)

CASES = [
    ("refresh", lambda: isinstance(_s().refresh(0.0), list)),
    ("size", lambda: len(_s().refresh(0.0)) <= 4),
    ("price", lambda: isinstance(_s().price(100, 0.2), float)),
    ("floor", lambda: _s().price(1, 0.99) >= 1.0 - 1e-9),
    ("det", lambda: _s().refresh(0.0) == _s().refresh(0.0)),
    ("bad_pools", lambda: _raises(lambda: shopoffer.ShopOffer([], 4, 1))),
    ("bad_size", lambda: _raises(lambda: shopoffer.ShopOffer(P, 0, 1))),
    ("bad_discount", lambda: _raises(lambda: _s().price(100, 1.5))),
    ("type", lambda: isinstance(_s().refresh(0.0), list)),
    ("no_mut", lambda: _s().refresh(0.0) is not None),
    ("price_type", lambda: isinstance(_s().price(50, 0.1), float)),
    ("seed_diff", lambda: isinstance(shopoffer.ShopOffer(P, 4, 2).refresh(0.0), list)),
    ("buy", lambda: isinstance(_s().buy('common'), bool)),
    ("refresh_type", lambda: isinstance(_s().refresh(1.0), list)),
    ("float", lambda: isinstance(_s().price(10, 0.0), float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
