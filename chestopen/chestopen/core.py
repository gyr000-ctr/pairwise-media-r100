"""chestopen 核心 API（多层掉落 + 保底继承，仅使用标准库）。"""

import math
import random

__all__ = ["ChestOpen"]

# 每层保底上限：某层连续未命中达到该次数后，下一次抽样强制命中。
PITY_LIMIT = 10

# 预算截断允许的浮点误差。
_BUDGET_EPS = 1e-12


class ChestOpen:
    """多层宝箱开箱器。

    - ``layers`` 为若干 ``(概率, 价值)`` 层，每层掉落独立抽样；
    - 每层维护独立的保底计数，跨宝箱、跨实例继承（层间计数互不影响），
      自然命中或保底命中后清零；计数达到 :data:`PITY_LIMIT` 时下一次
      抽样强制命中，因此保底触发次数天然受限于开箱次数；
    - 单次开箱累计价值不超过 ``budget``（允许 1e-12 浮点容差），
      放不下的层直接跳过，后续层继续抽样；
    - 同一宝箱只能开启一次，重复开启返回 ``None``；
    - 相同 ``seed`` 下抽样序列确定可复现。
    """

    # 跨实例共享的可变状态（与同仓库其他任务的约定一致）：
    # 已开启的宝箱、各宝箱累计价值、各层保底计数。
    _opened = set()
    _values = {}
    _pity = []

    def __init__(self, layers, seed, budget=40.0):
        self.layers = self._validate_layers(layers)
        if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise ValueError("seed 非法：必须为非负整数")
        if isinstance(budget, bool) or not isinstance(budget, (int, float)):
            raise ValueError("budget 非法：必须为正数")
        budget = float(budget)
        if not math.isfinite(budget) or budget <= 0.0:
            raise ValueError("budget 非法：必须为正数")

        self.seed = seed
        self.budget = budget
        # 每实例独立 RNG，保证同 seed 的抽样序列确定可复现。
        self._rng = random.Random(seed)

        # 保底计数按层对齐；层数一致时保留共享计数（继承的关键）。
        need = len(self.layers)
        if len(ChestOpen._pity) != need:
            ChestOpen._pity = [0] * need

    @staticmethod
    def _validate_layers(layers):
        if layers is None or isinstance(layers, (str, bytes)):
            raise ValueError("layers 非法：必须为 (概率, 价值) 序列")
        try:
            normalized = list(layers)
        except TypeError:
            raise ValueError("layers 非法：必须为 (概率, 价值) 序列")
        if not normalized:
            raise ValueError("layers 非法：层数必须 >= 1")

        result = []
        for i, layer in enumerate(normalized):
            if isinstance(layer, (str, bytes)) or not hasattr(layer, "__len__"):
                raise ValueError("第 %d 层非法：必须为 (概率, 价值)" % i)
            if len(layer) != 2:
                raise ValueError("第 %d 层非法：必须恰好包含概率与价值" % i)
            p, v = layer
            if isinstance(p, bool) or not isinstance(p, (int, float)):
                raise ValueError("第 %d 层概率非法：必须为数值" % i)
            p = float(p)
            if not math.isfinite(p) or not 0.0 <= p <= 1.0:
                raise ValueError("第 %d 层概率非法：必须落在 [0, 1]" % i)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError("第 %d 层价值非法：必须为数值" % i)
            v = float(v)
            if not math.isfinite(v) or v < 0.0:
                raise ValueError("第 %d 层价值非法：必须为非负有限数" % i)
            result.append((p, v))
        return result

    @staticmethod
    def _check_chest(chest):
        if not isinstance(chest, str) or not chest:
            raise ValueError("chest 非法：宝箱标识必须为非空字符串")

    def open(self, chest):
        """开启宝箱，返回各层掉落 ``[(层下标, 价值), ...]``；重复开启返回 None。"""
        self._check_chest(chest)
        if chest in ChestOpen._opened:
            return None
        ChestOpen._opened.add(chest)

        pity = ChestOpen._pity
        budget = self.budget
        rng_random = self._rng.random
        drops = []
        total = 0.0

        for i, (p, v) in enumerate(self.layers):
            # 每层恰好消耗一次随机数，与保底/预算分支无关，抽样彼此独立。
            roll = rng_random()
            if pity[i] >= PITY_LIMIT:
                hit = True  # 保底强制命中
            else:
                hit = roll < p

            if hit:
                # 任意命中（自然或保底）都会清零该层保底计数。
                pity[i] = 0
                # 预算截断：放不下则跳过本层，后续层继续独立抽样。
                if total + v <= budget + _BUDGET_EPS:
                    drops.append((i, v))
                    total += v
            else:
                pity[i] += 1

        ChestOpen._values[chest] = total
        return drops

    def value(self, chest):
        """返回指定宝箱本次开启的累计掉落价值；未开启返回 0.0。"""
        self._check_chest(chest)
        return float(ChestOpen._values.get(chest, 0.0))

    def pity(self):
        """返回各层当前保底计数的快照（层间独立、跨宝箱继承）。"""
        return list(ChestOpen._pity)

    def layer_count(self):
        """返回层数。"""
        return len(self.layers)
