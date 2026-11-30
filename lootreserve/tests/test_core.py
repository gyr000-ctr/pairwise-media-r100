import math

import pytest

import lootreserve

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False


def _l():
    return lootreserve.LootReserve(10)

CASES = [
    ("reserve", lambda: isinstance(_l().reserve('sword', 3), bool)),
    ("left", lambda: (_l().reserve('sword', 3), _l().left())[1] == 7),
    ("lock", lambda: (_l().reserve('sword', 3), _l().reserve('sword', 2))[1] is False),
    ("release", lambda: (_l().reserve('a', 3), _l().release('a'), _l().left())[2] == 10),
    ("gap", lambda: isinstance(_l().gap(), int)),
    ("bad_budget", lambda: _raises(lambda: lootreserve.LootReserve(0))),
    ("bad_n", lambda: _raises(lambda: _l().reserve('a', 0))),
    ("bad_item", lambda: _raises(lambda: _l().reserve('', 1))),
    ("type", lambda: isinstance(_l().reserve('a', 1), bool)),
    ("det", lambda: (lambda r: (r.reserve('a', 2), r.left()))(_l()) == (lambda r: (r.reserve('a', 2), r.left()))(_l())),
    ("nan", lambda: _raises(lambda: _l().reserve('a', float('nan')))),
    ("no_mut", lambda: _l().reserve('a', 1) is not None),
    ("left_type", lambda: isinstance(_l().left(), int)),
    ("queue", lambda: isinstance(_l().queue(), list)),
    ("exhaust", lambda: (_l().reserve('a', 10), _l().reserve('b', 1))[1] is False),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
