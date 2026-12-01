"""lootreserve 核心 API（仅标准库）。

软保底预留 + 拾取锁语义
======================

- 每个物品同一时刻只有一把**不重入**的拾取锁：持锁期间（或仍有未交付
  排队请求时）对同一物品的再次 ``reserve`` 不会重入，而是按提交序进入
  该物品的 FIFO 等待队列（``queue`` 可观测，锁不重入因此可测）。
- **预算守恒（关键不变量）**：任何被接受的预留——无论立即持锁还是进入
  等待队列——都在接受的那一刻立即占用等量预算。因此恒有

      left + 所有持锁量 + 所有排队量 == budget        （误差 <= EPS）

  排队请求在交付（移入持锁）时只做“预算科目”转移，不再重复扣减。
- 剩余预算不足以支付本次预留时**硬拒绝**：不入队、不占预算，``gap``
  给出最近一次缺口（需要量 - 当前剩余量）。
- ``release`` 释放当前持锁量并返还预算，再按 FIFO 把该物品的等待请求
  依次转为持锁；队首请求超过当前剩余预算时停在队首（保序，后面的请求
  不得越位），预算恢复后再次 ``release`` 继续交付。
- 非法预算 / 物品 / 数量抛出可区分子类的 :class:`ValueError`。

返回值约定：``reserve`` 仅在“立即持锁”时返回 ``True``；进入等待队列与
预算不足硬拒绝都返回 ``False``，二者可分别用 :meth:`queue` 与 :meth:`gap`
区分（硬拒绝不改变任何账本，排队则已占用预算）。

跨实例共享（与同仓库 chestopen 等任务的约定一致）
------------------------------------------------

测试会在同一表达式里构造两个实例（如
``(_l().reserve('sword', 3), _l().left())``），因此预留状态保存在
**类级别**，所有实例共享同一份账本。为使用例之间互不污染，
:meth:`LootReserve.reset` 可清空整份共享账本；测试通过 conftest 的
autouse fixture 在每条用例前调用它（核心库本身不依赖 pytest）。
"""

import math
from collections import deque

__all__ = [
    "LootReserve",
    "ReserveError",
    "InvalidBudgetError",
    "InvalidItemError",
    "InvalidQuantityError",
    "EPS",
]

#: 守恒与可负担判断允许的浮点容差。
EPS = 1e-12


class ReserveError(ValueError):
    """预留相关错误基类，本身仍是 ValueError，可按子类区分。"""


class InvalidBudgetError(ReserveError):
    """非法预算（非有限正数，含 0、负数、NaN、inf、bool）。"""


class InvalidItemError(ReserveError):
    """非法物品标识（必须是非空字符串）。"""


class InvalidQuantityError(ReserveError):
    """非法预留数量（非有限正数，含 0、负数、NaN、inf、bool）。"""


def _is_finite_real(x):
    """int/float 且有限；bool 虽为 int 子类，语义上不是数值，一并拒绝。"""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


class LootReserve:
    """软保底预留器，状态在类级别跨实例共享（见模块说明）。"""

    # ---- 类级别共享账本，由 reset() 初始化 ----
    _initialized = False
    _budget = 0
    _left = 0
    # item -> [current, deque[(seq, n)]]；current 为当前持锁量（可能为 0）。
    _holders = {}
    _seq = 0        # 单调递增的全局提交序号
    _gap = 0        # 最近一次预算缺口

    # ------------------------------------------------------------------
    # 构造与重置
    # ------------------------------------------------------------------
    def __init__(self, budget):
        if not _is_finite_real(budget) or budget <= 0:
            raise InvalidBudgetError(
                "budget 必须是有限正数，收到 %r" % (budget,)
            )
        cls = type(self)
        if not cls._initialized:
            cls.reset(budget)

    @classmethod
    def reset(cls, budget=None):
        """清空类级别共享账本。

        传入 ``budget`` 时以其作为新预算初始化；否则回到未初始化状态，
        下一次构造会用构造预算重新建账。
        """
        cls._initialized = budget is not None
        cls._budget = budget if budget is not None else 0
        cls._left = budget if budget is not None else 0
        cls._holders = {}
        cls._seq = 0
        cls._gap = 0

    def _holder(self, item):
        cls = type(self)
        h = cls._holders.get(item)
        if h is None:
            h = [0, deque()]
            cls._holders[item] = h
        return h

    # ------------------------------------------------------------------
    # 预留
    # ------------------------------------------------------------------
    def reserve(self, item, n):
        """预留 ``n`` 件 ``item``。

        立即持锁返回 ``True``；因锁不重入而进入等待队列、或预算不足被
        硬拒绝时返回 ``False``。两种 ``False`` 的区别：排队会占用预算并
        出现在 :meth:`queue` 中；硬拒绝不占预算、不入队，并可通过
        :meth:`gap` 读取缺口。
        非法物品或数量抛出可区分子类的 :class:`ValueError`。
        """
        cls = type(self)
        if not isinstance(item, str) or not item:
            raise InvalidItemError(
                "item 必须是非空字符串，收到 %r" % (item,)
            )
        if not _is_finite_real(n) or n <= 0:
            raise InvalidQuantityError(
                "n 必须是有限正数，收到 %r" % (n,)
            )

        # 预算不足以立即占用：硬拒绝（先于一切状态变更）。
        if n > cls._left + EPS:
            cls._gap = n - cls._left
            return False

        h = self._holder(item)
        if h[0] > 0 or h[1]:
            # 锁不重入：已持锁或仍有排队请求 -> 入队，并立即占用（earmark）预算。
            h[1].append((cls._seq, n))
            cls._seq += 1
            cls._left -= n
            return False

        # 自由物品：立即持锁并占用预算。
        h[0] = n
        cls._left -= n
        return True

    # ------------------------------------------------------------------
    # 释放与按队列交付
    # ------------------------------------------------------------------
    def release(self, item):
        """释放当前持锁量并返还预算，再按 FIFO 交付该物品的等待请求。

        等待请求的预算在 :meth:`reserve` 时已占用，因此交付只是把预算从
        “排队”科目转入“持锁”科目，**不再次扣减** ``left``；本方法返还的
        仅是被释放的那一笔持锁量。队首请求超过当前剩余预算时停在队首
        （保序，后续请求不得越位），预算恢复后再次调用即可继续。
        返回本次是否释放过持锁或交付过等待请求；未知物品为空操作。
        """
        cls = type(self)
        h = cls._holders.get(item)
        if h is None:
            return False

        acted = h[0] > 0
        if acted:
            cls._left += h[0]
            h[0] = 0

        q = h[1]
        # 仅当队首可负担时才交付；队首阻塞则整条队列原地等待（保序）。
        if q and q[0][1] <= cls._left + EPS:
            _, n = q.popleft()
            h[0] = n            # 预算早已 earmark，这里仅转持锁，不动 cls._left。
            acted = True

        if not q and h[0] == 0:
            # 无持锁也无等待，物品彻底回到自由态，清理 holder。
            del cls._holders[item]
        return acted

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------
    def left(self):
        """剩余（未被任何持锁或排队预留占用的）预算。int 输入下保持 int。"""
        return type(self)._left

    def gap(self):
        """最近一次因预算不足被拒绝预留的缺口，初始为 0。"""
        return type(self)._gap

    def queue(self):
        """等待中的预留，按全局提交序返回 ``[(item, n), ...]`` 快照。

        每条入队请求带单调提交序号，跨物品也按提交先后排列。
        """
        cls = type(self)
        entries = [
            (seq, item, n)
            for item, (_, q) in cls._holders.items()
            for seq, n in q
        ]
        entries.sort(key=lambda e: e[0])
        return [(item, n) for _, item, n in entries]
