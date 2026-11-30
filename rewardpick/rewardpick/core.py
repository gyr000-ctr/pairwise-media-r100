"""rewardpick 核心 API（仅使用 Python 标准库）。

加权轮盘抽取，支持：

- 抽取概率与权重比一致（大样本卡方检验可通过）
- 同种子可复现、不同种子产生不同序列（基于 :class:`random.Random`）
- 无重复抽取：条目抽中后即移出活动池，池耗尽后 :meth:`pick` 返回 ``None``
- 预算截断：累计价值达到预算即停止，保证超支不超过 1e-12
- 权重为 0 的条目允许存在但永不选中（至少需一个正权重）
- 非法权重与非法预算抛出可区分的异常类型
"""

import bisect
import math
import random

__all__ = [
    "RewardPick",
    "RewardPickError",
    "InvalidWeightError",
    "InvalidBudgetError",
    "select",
]

# 累计价值相对预算允许的浮点偏差。
_BUDGET_EPS = 1e-12


class RewardPickError(ValueError):
    """rewardpick 参数错误基类（仍是 :class:`ValueError` 的子类）。"""


class InvalidWeightError(RewardPickError):
    """权重非法（非数值、NaN、负数、池为空或全部为 0）。"""


class InvalidBudgetError(RewardPickError):
    """预算或价值非法（非数值、NaN、负数或引用未知条目）。"""


def _is_real_number(x):
    """int/float 且排除 bool（bool 不应被当作合法数值参数）。"""
    return isinstance(x, (int, float)) and not isinstance(x, bool)


class RewardPick:
    def __init__(self, weights, seed, unique, values=None, budget=None):
        """加权轮盘抽取器。

        :param weights: ``{条目: 权重}`` 映射。权重必须是有限的非负数值，
            且至少有一个正权重；权重为 0 的条目永不被抽中。
        :param seed: :class:`random.Random` 可接受的种子；负整数种子非法，
            同种子构造的实例产生完全相同的抽取序列。
        :param unique: 为真时每条目至多抽中一次，池耗尽后 :meth:`pick` 返回
            ``None``；为假时允许重复抽取。
        :param values: 可选的 ``{条目: 价值}`` 映射，用于预算截断；
            未列出的条目价值视为 0。
        :param budget: 可选预算。累计价值一旦达到预算即停止抽取，
            且 ``累计价值 <= 预算 + 1e-12`` 恒成立。
        """
        if not isinstance(weights, dict) or len(weights) == 0:
            raise InvalidWeightError("weights 必须是非空 dict")
        if seed is None:
            raise InvalidWeightError("seed 不能为 None（无法保证可复现）")
        if isinstance(seed, bool) or (isinstance(seed, int) and seed < 0):
            raise InvalidWeightError("seed 不能为负整数: %r" % (seed,))
        if isinstance(seed, float) and not math.isfinite(seed):
            raise InvalidWeightError("seed 必须为有限数值: %r" % (seed,))

        self._unique = bool(unique)
        self._weights = {}
        self._positive_items = []
        total = 0.0
        for item, w in weights.items():
            if not _is_real_number(w):
                raise InvalidWeightError("条目 %r 的权重不是数值: %r" % (item, w))
            w = float(w)
            if not math.isfinite(w):
                raise InvalidWeightError("条目 %r 的权重必须有限: %r" % (item, w))
            if w < 0.0:
                raise InvalidWeightError("条目 %r 的权重不能为负: %r" % (item, w))
            self._weights[item] = w
            if w > 0.0:
                self._positive_items.append(item)
                total += w
        if total <= 0.0:
            raise InvalidWeightError("至少需要一个正权重（权重 0 的条目永不选中）")
        self._total = total

        self._values = self._validate_values(values)
        self._budget = self._validate_budget(budget)

        self._rng = random.Random(seed)
        self._picked = []
        self._spent = 0.0
        self._stopped = False
        self._consumed = set()

        if self._unique:
            # 指数时钟法：key = -ln(U)/w。按 key 升序得到的加权随机排列，
            # 其每一步的边际分布与“在剩余池上重新做加权轮盘”完全一致，
            # 且构造一次后每次 pick 为 O(1)，适合大规模无重复抽取。
            self._order = self._weighted_permutation()
            self._cursor = 0
            self._cum = None
        else:
            # 允许重复：活动池固定，预建累计权重表，每次 pick 走二分轮盘。
            self._order = None
            self._cum = self._build_cum(self._positive_items)

    # ------------------------------------------------------------------
    # 参数校验
    # ------------------------------------------------------------------
    def _validate_values(self, values):
        if values is None:
            return {}
        if not isinstance(values, dict):
            raise InvalidBudgetError("values 必须是 dict")
        clean = {}
        for item, v in values.items():
            if item not in self._weights:
                raise InvalidBudgetError("values 引用了未知条目: %r" % (item,))
            if not _is_real_number(v):
                raise InvalidBudgetError("条目 %r 的价值不是数值: %r" % (item, v))
            v = float(v)
            if not math.isfinite(v):
                raise InvalidBudgetError("条目 %r 的价值必须有限: %r" % (item, v))
            clean[item] = v
        return clean

    def _validate_budget(self, budget):
        if budget is None:
            return None
        if not _is_real_number(budget):
            raise InvalidBudgetError("预算不是数值: %r" % (budget,))
        budget = float(budget)
        if not math.isfinite(budget) or budget < 0.0:
            raise InvalidBudgetError("预算必须是非负有限数值: %r" % (budget,))
        return budget

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    def _weighted_permutation(self):
        """指数时钟加权随机排列，返回按抽取顺序排列的条目列表。"""
        keys = []
        weights = self._weights
        rng = self._rng
        for item in self._positive_items:
            u = rng.random()
            while u <= 0.0:  # -ln(0) 无定义，概率极低仍做保护
                u = rng.random()
            keys.append((-math.log(u) / weights[item], item))
        keys.sort(key=lambda pair: pair[0])  # 平手时保持稳定顺序
        return [item for _, item in keys]

    def _build_cum(self, items):
        cum = []
        acc = 0.0
        for item in items:
            acc += self._weights[item]
            cum.append(acc)
        return cum

    def _affordable(self, item):
        """该条目加入后是否不超预算。

        允许不超过 1e-12 的浮点漂移（例如 0.1+0.1+0.1 相对 0.3），
        真实超支（超出预算超过容差）仍被拒绝。
        """
        if self._budget is None:
            return True
        return self._spent + self._values.get(item, 0.0) <= self._budget + _BUDGET_EPS

    def _roulette(self, items, cum):
        """在给定池及其累计权重表上做一次加权轮盘。"""
        r = self._rng.random() * cum[-1]
        idx = bisect.bisect_right(cum, r)
        if idx >= len(items):  # 浮点边界保护
            idx = len(items) - 1
        return items[idx]

    # ------------------------------------------------------------------
    # 抽取
    # ------------------------------------------------------------------
    def pick(self):
        """抽取一个条目；池耗尽或预算截断生效后返回 ``None``。"""
        if self._stopped:
            return None

        if self._unique:
            item = self._pick_unique()
        else:
            item = self._pick_repeatable()

        if item is None:
            self._stopped = True
            return None

        self._picked.append(item)
        self._spent += self._values.get(item, 0.0)
        return item

    def _pick_unique(self):
        order = self._order
        n = len(order)
        while self._cursor < n:
            item = order[self._cursor]
            self._cursor += 1
            self._consumed.add(item)
            if self._affordable(item):
                return item
            # 累计价值只增不减，当前不可负担的条目以后也不会可负担，直接跳过。
        return None

    def _pick_repeatable(self):
        if self._budget is None:
            return self._roulette(self._positive_items, self._cum)
        eligible = [item for item in self._positive_items if self._affordable(item)]
        if not eligible:
            return None
        return self._roulette(eligible, self._build_cum(eligible))

    def run(self):
        """持续抽取直至 :meth:`pick` 返回 ``None``，返回已选条目列表。"""
        while self.pick() is not None:
            pass
        return self.picked()

    # ------------------------------------------------------------------
    # 状态与概率查询
    # ------------------------------------------------------------------
    def remaining(self):
        """返回仍可抽取的条目列表（按初始顺序，不含权重 0 与已消耗条目）。"""
        if self._unique:
            return [
                item
                for item in self._positive_items
                if item not in self._consumed
            ]
        return list(self._positive_items)

    def picked(self):
        """返回已抽中的条目序列（按抽取顺序）。"""
        return list(self._picked)

    def spent(self):
        """返回已选集合的累计价值。"""
        return self._spent

    def probability(self, item):
        """返回条目在当前可抽池中的单次抽取概率；不可抽时为 0.0。"""
        if item not in self._weights:
            raise InvalidWeightError("未知条目: %r" % (item,))
        if self._weights[item] <= 0.0:
            return 0.0
        if self._unique and item in self._consumed:
            return 0.0
        remaining_total = sum(
            self._weights[item]
            for item in self._positive_items
            if not (self._unique and item in self._consumed)
        )
        if remaining_total <= 0.0:
            return 0.0
        return self._weights[item] / remaining_total

    def probabilities(self):
        """返回当前可抽池的概率列表（与 :meth:`remaining` 同序，和严格归一为 1）。"""
        items = self.remaining()
        if not items:
            return []
        total = sum(self._weights[item] for item in items)
        probs = [self._weights[item] / total for item in items]
        # 消除逐项除法的累计浮点误差，保证求和恰好为 1。
        probs[-1] = 1.0 - sum(probs[:-1])
        return probs


def select(weights, seed, unique=True, values=None, budget=None):
    """便捷函数：构造抽取器并抽至耗尽/预算截断，返回已选条目列表。"""
    return RewardPick(weights, seed, unique, values=values, budget=budget).run()
