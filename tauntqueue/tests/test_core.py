import math

import pytest

import tauntqueue

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False


def _t():
    return tauntqueue.TauntQueue(4)

CASES = [
    ("taunt", lambda: isinstance(_t().taunt('boss', 2.0), bool)),
    ("active", lambda: (_t().taunt('boss', 2.0), _t().active())[1] == 'boss'),
    ("expire", lambda: (_t().taunt('boss', 2.0), _t().tick(3.0), _t().active())[2] is None),
    ("max_dur", lambda: (_t().taunt('boss', 2.0), _t().taunt('boss', 1.0), abs(_t().remaining() - 2.0))[2] < 1e-12),
    ("cap", lambda: all(_t().taunt('t' + str(i), 1.0) is not None for i in range(8))),
    ("bad_dur", lambda: _raises(lambda: _t().taunt('boss', 0.0))),
    ("bad_target", lambda: _raises(lambda: _t().taunt('', 1.0))),
    ("bad_cap", lambda: _raises(lambda: tauntqueue.TauntQueue(0))),
    ("type", lambda: isinstance(_t().taunt('boss', 1.0), bool)),
    ("det", lambda: (lambda t: (t.taunt('x', 1.0), t.active()))(_t()) == (lambda t: (t.taunt('x', 1.0), t.active()))(_t())),
    ("nan", lambda: _raises(lambda: _t().tick(float('nan')))),
    ("no_mut", lambda: _t().taunt('boss', 1.0) is not None),
    ("active_type", lambda: (_t().taunt('a', 1.0), isinstance(_t().active(), str))[1]),
    ("remain", lambda: (_t().taunt('a', 1.5), isinstance(_t().remaining(), float))[1]),
    ("size", lambda: isinstance(_t().size(), int)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
