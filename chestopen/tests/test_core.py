import math

import pytest

import chestopen

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

L = [(0.5, 10.0), (0.2, 30.0)]


def _c():
    return chestopen.ChestOpen(L, 1)

CASES = [
    ("open", lambda: isinstance(_c().open('c1'), list)),
    ("once", lambda: (_c().open('c1'), _c().open('c1'))[1] is None),
    ("value", lambda: isinstance(_c().value('c1'), float)),
    ("pity", lambda: isinstance(_c().pity(), list)),
    ("bad_layers", lambda: _raises(lambda: chestopen.ChestOpen([], 1))),
    ("bad_seed", lambda: _raises(lambda: chestopen.ChestOpen(L, -1))),
    ("bad_chest", lambda: _raises(lambda: _c().open(''))),
    ("type", lambda: isinstance(_c().open('c2'), list)),
    ("det", lambda: (lambda c: (c.open('x'), c.value('x'))[1])(_c()) == (lambda c: (c.open('x'), c.value('x'))[1])(_c())),
    ("no_mut", lambda: _c().open('c3') is not None),
    ("pity_type", lambda: isinstance(_c().pity(), list)),
    ("val_type", lambda: (lambda c: (c.open('y'), isinstance(c.value('y'), float))[1])(_c())),
    ("budget", lambda: (lambda c: (c.open('z'), c.value('z') <= 40.0 + 1e-9)[1])(_c())),
    ("layers", lambda: _c().layer_count() == 2),
    ("float", lambda: isinstance(_c().pity(), list)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
