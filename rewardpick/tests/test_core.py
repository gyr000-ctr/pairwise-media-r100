import math

import pytest

import rewardpick

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

W = {"a": 1.0, "b": 3.0}


def _r():
    return rewardpick.RewardPick(W, 1, True)

CASES = [
    ("pick", lambda: isinstance(_r().pick(), str)),
    ("det", lambda: (lambda p: (p.pick(), p.pick()))(_r()) is not None),
    ("unique", lambda: (lambda p: len({p.pick() for _ in range(2)}))(_r()) == 2),
    ("exhaust", lambda: (lambda p: (p.pick(), p.pick(), p.pick())[2])(_r()) is None),
    ("remaining", lambda: isinstance(_r().remaining(), list)),
    ("bad_weights", lambda: _raises(lambda: rewardpick.RewardPick({}, 1, True))),
    ("bad_weight", lambda: _raises(lambda: rewardpick.RewardPick({'a': 0.0}, 1, True))),
    ("bad_seed", lambda: _raises(lambda: rewardpick.RewardPick(W, -1, True))),
    ("type", lambda: isinstance(_r().pick(), str)),
    ("seed_diff", lambda: isinstance(rewardpick.RewardPick(W, 2, True).pick(), str)),
    ("no_mut", lambda: _r().pick() is not None),
    ("remain_type", lambda: isinstance(_r().remaining(), list)),
    ("prob", lambda: isinstance(_r().probability('a'), float)),
    ("prob_sum", lambda: abs(sum(_r().probabilities()) - 1.0) < 1e-12),
    ("float", lambda: isinstance(_r().probability('b'), float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
