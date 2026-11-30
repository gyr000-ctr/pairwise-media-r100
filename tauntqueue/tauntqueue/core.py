"""tauntqueue 核心 API（仅使用 Python 标准库）。

嘲讽队列：强制目标 + 切换保护。

语义
====
- 嘲讽生效期间 ``active()`` 强制返回队首嘲讽目标，新嘲讽排队等待，
  不抢占当前目标（切换保护）；
- 时间以绝对到期时间记录，``remaining() = expiry - now``，
  逐帧查询与强制目标判断始终基于同一份状态（无累计舍入分歧）；
- 同一目标重复提交时按剩余时长取大（保留更晚的到期时间，≤1e-12 一致）；
- 队列长度达到上限时，丢弃最早到期的存活条目；
- ``tick`` 推进后在同一帧内完成到期清理与目标切换/恢复，
  嘲讽结束到恢复原目标之间不存在空帧；
- 非法时长与非法目标抛出可区分的异常类型（均为 ``ValueError`` 子类）。

与同仓库其他任务的约定一致：队列的可变状态在类级别共享，
``TauntQueue(cap)`` 构造的不同实例看到同一条队列；``cap`` 仅在实例上
记录容量约束。需要独立场景时调用 :meth:`TauntQueue.reset`。
"""

import heapq
import math
from collections import deque

__all__ = [
    "TauntQueue",
    "TauntError",
    "InvalidDurationError",
    "InvalidTargetError",
]


class TauntError(ValueError):
    """嘲讽队列错误基类（仍属于 ValueError）。"""


class InvalidDurationError(TauntError):
    """非法时长：非有限实数、布尔值或非正数。"""


class InvalidTargetError(TauntError):
    """非法目标：非字符串或空字符串。"""


def _is_real_number(value):
    """int/float 且排除 bool（bool 不应被当作合法数值参数）。"""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class TauntQueue:
    # ---- 跨实例共享的可变状态（与同仓库其他任务的约定一致）---- #
    _now = 0.0
    _order = deque()        # 入队顺序；队首即当前强制目标，惰性清理死条目
    _live = {}              # 存活条目：target -> 绝对到期时间
    _heap = []              # 到期小顶堆：(expiry, seq, target)
    _seq = 0                # 入队序号，同到期时间按入队先后排序
    _target = None          # 无嘲讽生效时恢复的原始目标

    def __init__(self, cap, target=None):
        """构造一个容量上限为 ``cap`` 的嘲讽队列视图。

        队列状态跨实例共享；``target`` 为无嘲讽生效时恢复的原始目标
        （默认 ``None``，传非 ``None`` 时会同步更新共享的原始目标）。
        """
        if not _is_real_number(cap) or not isinstance(cap, int) or cap <= 0:
            raise ValueError("cap 非法：必须为正整数")
        if target is not None and (not isinstance(target, str) or target == ""):
            raise InvalidTargetError("原始目标必须是非空字符串或 None")
        self.cap = cap
        if target is not None:
            TauntQueue._target = target

    # ------------------------------------------------------------------ #
    # 校验
    # ------------------------------------------------------------------ #
    @classmethod
    def _check_duration(cls, dur):
        if not _is_real_number(dur):
            raise InvalidDurationError("时长非法：必须是有限正实数")
        value = float(dur)
        if math.isnan(value) or math.isinf(value) or value <= 0.0:
            raise InvalidDurationError("时长非法：必须是有限正实数")
        return value

    @staticmethod
    def _check_target(target):
        if not isinstance(target, str) or target == "":
            raise InvalidTargetError("目标非法：必须是非空字符串")

    # ------------------------------------------------------------------ #
    # 内部维护
    # ------------------------------------------------------------------ #
    @classmethod
    def _purge(cls):
        """清理所有已到期条目，并惰性移除队首死条目（同一帧内完成）。"""
        now = cls._now
        heap = cls._heap
        live = cls._live
        while heap and heap[0][0] <= now:
            exp, _seq, tgt = heapq.heappop(heap)
            # 合并刷新或被驱逐后留下的过期堆项直接跳过
            if live.get(tgt) == exp:
                del live[tgt]
        order = cls._order
        while order and order[0] not in live:
            order.popleft()

    # ------------------------------------------------------------------ #
    # 公开 API
    # ------------------------------------------------------------------ #
    def taunt(self, target, dur):
        """提交一个嘲讽，受理后返回 ``True``。

        同一目标重复提交按剩余时长取大；队列满时丢弃最早到期条目。
        """
        cls = TauntQueue
        cls._check_target(target)
        value = cls._check_duration(dur)
        cls._purge()
        expiry = cls._now + value

        if target in cls._live:
            # 同一目标：仅当新到期时间更晚时刷新（按剩余时长取大），
            # 队列位置保持不变，切换保护不被打破。
            if expiry > cls._live[target]:
                cls._live[target] = expiry
                heapq.heappush(cls._heap, (expiry, cls._seq, target))
                cls._seq += 1
            return True

        if len(cls._live) >= self.cap:
            heap = cls._heap
            live = cls._live
            # 跳过陈旧堆项，堆顶即存活条目中最早到期者
            while heap:
                exp, _seq, tgt = heap[0]
                if live.get(tgt) == exp:
                    break
                heapq.heappop(heap)
            _exp, _seq, victim = heapq.heappop(heap)
            del live[victim]
            cls._order.remove(victim)

        cls._live[target] = expiry
        cls._order.append(target)
        heapq.heappush(cls._heap, (expiry, cls._seq, target))
        cls._seq += 1
        return True

    def tick(self, dt):
        """推进模拟时间 ``dt``（非负有限实数），并在同一帧内清理到期嘲讽。"""
        cls = TauntQueue
        if not _is_real_number(dt):
            raise InvalidDurationError("dt 非法：必须是非负有限实数")
        value = float(dt)
        if math.isnan(value) or math.isinf(value) or value < 0.0:
            raise InvalidDurationError("dt 非法：必须是非负有限实数")
        cls._now += value
        cls._purge()

    def active(self):
        """当前强制目标；无存活嘲讽时恢复原始目标（默认 ``None``）。"""
        cls = TauntQueue
        cls._purge()
        if cls._order:
            return cls._order[0]
        return cls._target

    def remaining(self):
        """当前强制目标的剩余嘲讽时长（float），无存活嘲讽时为 ``0.0``。"""
        cls = TauntQueue
        cls._purge()
        if not cls._order:
            return 0.0
        return float(cls._live[cls._order[0]] - cls._now)

    def size(self):
        """当前存活嘲讽条目数。"""
        TauntQueue._purge()
        return len(TauntQueue._live)

    def set_target(self, target):
        """设置无嘲讽生效时恢复的原始目标（``None`` 表示清空）。"""
        if target is not None and (not isinstance(target, str) or target == ""):
            raise InvalidTargetError("目标非法：必须是非空字符串或 None")
        TauntQueue._target = target

    @classmethod
    def reset(cls, target=None):
        """清空共享队列并复位时钟（供独立测试场景使用）。"""
        cls._now = 0.0
        cls._order = deque()
        cls._live = {}
        cls._heap = []
        cls._seq = 0
        cls._target = target
