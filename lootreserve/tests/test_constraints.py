"""题目约束的补充测试：守恒、排队、锁、缺口、性能与错误区分。"""

import time

import pytest

from lootreserve import core
from lootreserve.core import (
    EPS,
    InvalidBudgetError,
    InvalidItemError,
    InvalidQuantityError,
    LootReserve,
)


def _committed(r):
    """已被占用的预算 = 全部持锁量 + 全部排队量（排队在 reserve 时已 earmark）。"""
    held = sum(h[0] for h in r._holders.values())
    queued = sum(n for _, q in r._holders.values() for _, n in q)
    return held + queued


def _assert_invariant(r, budget):
    assert abs(r.left() + _committed(r) - budget) <= EPS


def test_conservation_invariant_holds_through_reserve_and_release():
    r = LootReserve(10)
    assert r.reserve("sword", 3) is True
    assert r.reserve("shield", 2.5) is True
    _assert_invariant(r, 10)
    assert abs((10 - r.left()) - (3 + 2.5)) <= EPS
    r.release("sword")
    r.release("shield")
    _assert_invariant(r, 10)
    assert abs(r.left() - 10) <= EPS


def test_queued_reservation_also_earmarks_budget():
    r = LootReserve(10)
    r.reserve("sword", 3)        # 持锁 3
    r.reserve("sword", 2)        # 排队，立即占用 2
    r.reserve("sword", 1)        # 排队，立即占用 1
    _assert_invariant(r, 10)
    assert r.queue() == [("sword", 2), ("sword", 1)]
    assert r.left() == 4         # 10 - 3 - 2 - 1


def test_lock_is_non_reentrant_and_requests_queue_in_submission_order():
    r = LootReserve(10)
    assert r.reserve("sword", 3) is True
    assert r.reserve("sword", 2) is False   # 锁不重入 -> 排队
    assert r.reserve("sword", 1) is False   # 继续排队
    assert r.queue() == [("sword", 2), ("sword", 1)]


def test_release_delivers_queue_head_in_fifo_order():
    r = LootReserve(10)
    r.reserve("sword", 3)         # 持锁 3，left 7
    r.reserve("sword", 2)         # 排队，left 5
    r.reserve("sword", 1)         # 排队，left 4
    assert r.release("sword") is True
    # 释放返还 3（left 7），队首 2 转持锁（不重复扣预算），队尾 1 仍排队。
    assert r.queue() == [("sword", 1)]
    assert r.left() == 7
    _assert_invariant(r, 10)
    # 再释放：返还 2（left 9），队尾 1 转持锁。
    assert r.release("sword") is True
    assert r.queue() == []
    assert r.left() == 9
    _assert_invariant(r, 10)


def test_release_delivers_one_head_per_call_with_refund():
    r = LootReserve(10)
    r.reserve("b", 3)             # b 持锁 3，left 7
    r.reserve("x", 5)             # x 持锁 5，left 2
    r.reserve("x", 2)             # x 排队（earmark 2），left 0
    r.release("x")                # 返还 5 -> left 5；队首 2 转持锁（不重复扣）
    assert r.queue() == []
    assert r.left() == 5
    _assert_invariant(r, 10)


def test_queue_head_blocks_tail_from_overtaking():
    # 释放后队首仍买不起时，队尾（更小）也不得越位。
    r = LootReserve(10)
    r.reserve("a", 2)             # a 持锁 2，left 8
    r.reserve("a", 9)             # 9 > left 8 -> 硬拒绝，不入队、不占预算
    assert r.queue() == []
    assert r.gap() == 1
    r.reserve("a", 7)             # 7 <= 8 -> 排队 earmark，left 1
    r.reserve("a", 1)             # 1 <= 1 -> 排队 earmark，left 0
    assert r.queue() == [("a", 7), ("a", 1)]
    r.release("a")                # 返还 2 -> left 2；队首 7 > 2，阻塞，队尾 1 不越位
    assert r.queue() == [("a", 7), ("a", 1)]
    assert r.left() == 2
    _assert_invariant(r, 10)


def test_global_queue_order_follows_submission_sequence_across_items():
    r = LootReserve(100)
    r.reserve("a", 1)
    r.reserve("a", 2)            # seq0
    r.reserve("b", 3)
    r.reserve("b", 4)            # seq1
    r.reserve("a", 5)            # seq2
    assert r.queue() == [("a", 2), ("b", 4), ("a", 5)]


def test_exhausted_budget_is_rejected_with_gap():
    r = LootReserve(10)
    assert r.reserve("a", 10) is True
    assert r.reserve("b", 3) is False
    assert r.gap() == 3
    _assert_invariant(r, 10)
    r.release("a")
    assert r.reserve("b", 3) is True
    assert abs(r.left() - 7) <= EPS


def test_gap_reflects_partial_remaining_budget():
    r = LootReserve(10)
    r.reserve("a", 6)
    assert r.reserve("b", 9) is False
    assert r.gap() == 5


def test_invalid_quantity_errors_are_distinguishable():
    r = LootReserve(10)
    with pytest.raises(InvalidQuantityError):
        r.reserve("a", 0)
    with pytest.raises(InvalidQuantityError):
        r.reserve("a", -1)
    with pytest.raises(InvalidQuantityError):
        r.reserve("a", float("nan"))
    with pytest.raises(InvalidQuantityError):
        r.reserve("a", float("inf"))
    with pytest.raises(InvalidQuantityError):
        r.reserve("a", True)
    assert issubclass(InvalidQuantityError, ValueError)


def test_invalid_budget_and_item_errors():
    with pytest.raises(InvalidBudgetError):
        LootReserve(0)
    with pytest.raises(InvalidBudgetError):
        LootReserve(-1)
    with pytest.raises(InvalidBudgetError):
        LootReserve(float("nan"))
    with pytest.raises(InvalidItemError):
        LootReserve(10).reserve("", 1)
    with pytest.raises(InvalidItemError):
        LootReserve(10).reserve(None, 1)
    assert issubclass(InvalidBudgetError, ValueError)
    assert issubclass(InvalidItemError, ValueError)


def test_release_unknown_item_is_noop():
    r = LootReserve(10)
    assert r.release("ghost") is False
    assert r.left() == 10
    assert r.queue() == []


def test_determinism_across_fresh_shared_states():
    r1 = LootReserve(10)
    first = (r1.reserve("a", 2), r1.left())
    LootReserve.reset()
    r2 = LootReserve(10)
    second = (r2.reserve("a", 2), r2.left())
    assert first == second == (True, 8)


def test_100k_operations_under_400ms_and_full_conservation():
    r = LootReserve(1_000_000)
    n_items = 500
    start = time.perf_counter()
    for i in range(100_000):
        item = "item%d" % (i % n_items)
        r.reserve(item, 1)
        if i % 3 == 0:
            r.release(item)
    elapsed = time.perf_counter() - start
    assert elapsed < 0.4, "100k ops took %.3fs" % elapsed

    # 运行过程中守恒始终成立。
    _assert_invariant(r, 1_000_000)

    # 全部释放后预算还原、队列清空。
    moved = True
    while moved:
        moved = False
        for i in range(n_items):
            if r.release("item%d" % i):
                moved = True
    assert abs(r.left() - 1_000_000) <= EPS
    assert r.queue() == []


def test_eps_boundary_tolerance():
    r = LootReserve(1.0)
    assert r.reserve("a", 1.0 - EPS / 2) is True
    r.reserve("a", EPS)              # 排队 earmark
    assert r.release("a") is True    # 队首 EPS 在误差范围内可交付
    assert r.queue() == []


def test_eps_constant_matches_spec():
    assert core.EPS <= 1e-12
