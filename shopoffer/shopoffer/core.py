"""shopoffer 核心 API（仅 Python 标准库）。

商店刷新模型
============

``ShopOffer(pools, size, seed)`` 构造商店：

* ``pools`` 描述若干"池"（通常对应品质/稀有度）。每个池带抽样权重、
  条目列表与"同品质上限"（``cap``，默认 1）。
* 每次刷新最多产出 ``size`` 个槽位。每个槽位按**池权重**在仍有空位且
  仍有未购条目的池中抽样，再在池内未出现过的条目中均匀抽一条。
  因此一开始单槽位命中某池的概率正比于该池权重；同一池在一次刷新中
  出现的次数不超过 ``cap``；同一条目在一次刷新中至多出现一次。
* 已购买条目被永久移出可用列表，之后的刷新不再出现。

池条目支持以下写法（池名称唯一、条目 id 全局唯一）::

    ("common", 0.7)                       # 单条目池，条目 id 即池名，cap=1
    ("common", 0.7, ["potion", "gem"])    # 多条目池，cap=1
    ("common", 0.7, ["potion", "gem"], 2) # 多条目池，cap=2
    ("common", 0.7, 2)                    # 单条目池，cap=2
    {"name": "common", "weight": 0.7,
     "items": ["potion"], "cap": 1}       # 字典写法

``pools`` 也可以是 ``{name: weight}`` 形式的映射。

``refresh(t)`` 是 ``(seed, t, 已购集合)`` 的纯函数：同一构造参数下重复
调用结果一致；不同 ``t`` 得到不同的抽样序列；不同 ``seed`` 得到不同的
序列。返回当前可购买的条目 id 列表，长度不超过 ``size``。

``price(base, discount)`` 返回 ``max(MIN_PRICE, base * (1 - discount))``，
不做任何舍入，与解析式误差不超过浮点运算本身（远小于 1e-9）。

所有非法输入抛出 :class:`ShopError` 的对应子类（同时也是 ``ValueError``），
不同类别的非法输入可由异常子类区分。
"""

from __future__ import annotations

import bisect
import math
import struct
from collections.abc import Mapping

__all__ = [
    "ShopOffer",
    "ShopError",
    "InvalidPoolError",
    "InvalidSizeError",
    "InvalidSeedError",
    "InvalidTimeError",
    "InvalidPriceError",
    "InvalidDiscountError",
    "MIN_PRICE",
]

#: 折后价格下限。
MIN_PRICE = 1.0

_MASK = (1 << 64) - 1
_GOLDEN = 0x9E3779B97F4A7C15
# 已归一化到 64 位的 64 位浮点位模式，用于从浮点数取稳定整数位。
_PACK_DOUBLE = struct.Struct("<d").pack
_UNPACK_U64 = struct.Struct("<Q").unpack
_DOUBLE_SCALE = 1.0 / (1 << 53)


class ShopError(ValueError):
    """shopoffer 所有非法输入错误的基类。"""


class InvalidPoolError(ShopError):
    """池定义非法（空池、权重非有限/为负、名称或条目重复等）。"""


class InvalidSizeError(ShopError):
    """商店槽位数量非法。"""


class InvalidSeedError(ShopError):
    """随机种子非法。"""


class InvalidTimeError(ShopError):
    """刷新时间戳非法。"""


class InvalidPriceError(ShopError):
    """商品基础价格非法。"""


class InvalidDiscountError(ShopError):
    """折扣率非法。"""


def _is_real(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_uint(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _derive_seed(seed, t):
    """由 ``(seed, t)`` 派生 RNG 种子，跨进程稳定。"""
    t = t + 0.0  # 把 -0.0 归一化为 0.0
    bits = _UNPACK_U64(_PACK_DOUBLE(t))[0]
    mixed = ((seed & _MASK) * _GOLDEN) ^ (bits * 0xBF58476D1CE4E5B9) ^ 0x94D049BB133111EB
    return mixed & _MASK


def _validate_finite_time(t):
    """热路径版本的时间校验：只接受 int/float（含 bool 以外的数字）。"""
    if type(t) is float:
        if t - t == 0.0:  # 有限（NaN 与 ±inf 均不满足）
            return t
    elif type(t) is int:
        try:
            value = float(t)
        except OverflowError:
            raise InvalidTimeError("刷新时间 t 必须是有限数，实际 %r" % (t,)) from None
        if value - value == 0.0:
            return value
    return _validate_time(t)


def _normalise_items(name, raw_items, index):
    if raw_items is None:
        items = (name,)
    elif isinstance(raw_items, str):
        items = (raw_items,)
    else:
        try:
            items = tuple(raw_items)
        except TypeError:
            raise InvalidPoolError(
                "pool #%d (%r): items 必须是字符串或可迭代的条目序列" % (index, name)
            ) from None
    if not items:
        raise InvalidPoolError("pool #%d (%r): items 不能为空" % (index, name))
    seen = set()
    for item in items:
        if item is None:
            raise InvalidPoolError("pool #%d (%r): 条目 id 不能为 None" % (index, name))
        try:
            hash(item)
        except TypeError:
            raise InvalidPoolError(
                "pool #%d (%r): 条目 id 必须可哈希: %r" % (index, name, item)
            ) from None
        if isinstance(item, str) and not item:
            raise InvalidPoolError("pool #%d (%r): 条目 id 不能为空字符串" % (index, name))
        if item in seen:
            raise InvalidPoolError(
                "pool #%d (%r): 条目 id 重复: %r" % (index, name, item)
            )
        seen.add(item)
    return items


def _parse_pool_entry(entry, index):
    """把一条池定义解析为 ``(name, weight, items, cap)``。"""
    if isinstance(entry, Mapping):
        unknown = set(entry) - {"name", "weight", "items", "cap"}
        if unknown:
            raise InvalidPoolError(
                "pool #%d: 未知字段 %s" % (index, ", ".join(map(repr, sorted(unknown, key=repr))))
            )
        if "name" not in entry or "weight" not in entry:
            raise InvalidPoolError("pool #%d: name 与 weight 为必填字段" % index)
        name = entry["name"]
        weight = entry["weight"]
        items = _normalise_items(name, entry.get("items"), index)
        cap = entry.get("cap")
    elif isinstance(entry, (tuple, list)):
        n = len(entry)
        if n == 2:
            name, weight = entry
            items = _normalise_items(name, None, index)
            cap = None
        elif n == 3:
            name, weight, third = entry
            if _is_uint(third):
                items = _normalise_items(name, None, index)
                cap = third
            else:
                items = _normalise_items(name, third, index)
                cap = None
        elif n == 4:
            name, weight, raw_items, cap = entry
            items = _normalise_items(name, raw_items, index)
        else:
            raise InvalidPoolError(
                "pool #%d: 元组长度必须为 2~4，实际 %d" % (index, n)
            )
    else:
        raise InvalidPoolError(
            "pool #%d: 池定义必须是元组/列表/字典，实际 %r" % (index, type(entry).__name__)
        )

    if not isinstance(name, str) or not name:
        raise InvalidPoolError("pool #%d: 名称必须是非空字符串，实际 %r" % (index, name))
    if not _is_real(weight):
        raise InvalidPoolError("pool #%d (%r): 权重必须是数字，实际 %r" % (index, name, weight))
    weight = float(weight)
    if not math.isfinite(weight) or weight < 0.0:
        raise InvalidPoolError(
            "pool #%d (%r): 权重必须是有限非负数，实际 %r" % (index, name, weight)
        )
    if cap is None:
        cap = 1
    elif not _is_uint(cap):
        raise InvalidPoolError(
            "pool #%d (%r): cap 必须是正整数，实际 %r" % (index, name, cap)
        )
    if cap < 1:
        raise InvalidPoolError(
            "pool #%d (%r): cap 必须 >= 1，实际 %d" % (index, name, cap)
        )
    return name, weight, items, cap


def _parse_pools(pools):
    if pools is None:
        raise InvalidPoolError("pools 不能为 None")
    if isinstance(pools, (str, bytes, bytearray)):
        raise InvalidPoolError("pools 必须是池定义的序列，不能是字符串")
    if isinstance(pools, Mapping):
        entries = list(pools.items())
    else:
        try:
            entries = list(pools)
        except TypeError:
            raise InvalidPoolError("pools 必须是可迭代的池定义序列") from None
    if not entries:
        raise InvalidPoolError("pools 不能为空")

    parsed = []
    names = set()
    item_owner = {}
    for index, entry in enumerate(entries):
        name, weight, items, cap = _parse_pool_entry(entry, index)
        if name in names:
            raise InvalidPoolError("pool #%d: 池名称重复: %r" % (index, name))
        names.add(name)
        for item in items:
            owner = item_owner.get(item)
            if owner is not None:
                raise InvalidPoolError(
                    "pool #%d (%r): 条目 %r 已属于池 %r"
                    % (index, name, item, owner)
                )
            item_owner[item] = name
        parsed.append((name, weight, items, cap))
    if not any(weight > 0.0 for _, weight, _, _ in parsed):
        raise InvalidPoolError("至少需要一个权重为正的池")
    return parsed


def _validate_size(size):
    if not _is_uint(size):
        raise InvalidSizeError("size 必须是整数，实际 %r" % (size,))
    if size < 1:
        raise InvalidSizeError("size 必须 >= 1，实际 %d" % size)
    return size


def _validate_seed(seed):
    if not _is_uint(seed):
        raise InvalidSeedError("seed 必须是整数，实际 %r" % (seed,))
    return seed


def _validate_time(t):
    if not _is_real(t):
        raise InvalidTimeError("刷新时间 t 必须是数字，实际 %r" % (t,))
    value = float(t)
    if not math.isfinite(value):
        raise InvalidTimeError("刷新时间 t 必须是有限数，实际 %r" % (t,))
    return value


def _validate_base_price(item):
    if not _is_real(item):
        raise InvalidPriceError("基础价格必须是数字，实际 %r" % (item,))
    value = float(item)
    if not math.isfinite(value) or value < 0.0:
        raise InvalidPriceError("基础价格必须是有限非负数，实际 %r" % (item,))
    return value


def _validate_discount(discount):
    if not _is_real(discount):
        raise InvalidDiscountError("折扣必须是数字，实际 %r" % (discount,))
    value = float(discount)
    if not math.isfinite(value) or value < 0.0 or value > 1.0:
        raise InvalidDiscountError("折扣必须在 [0, 1] 内，实际 %r" % (discount,))
    return value


class ShopOffer:
    """商店：按池权重分槽刷新，支持去重、同池上限、购买状态与折后价格。"""

    __slots__ = (
        "size",
        "seed",
        "_weights",
        "_caps",
        "_ids",
        "_item_pool",
        "_avail",
        "_pos",
        "_catalog",
        "_bought",
        "_stamp",
        "_epoch",
        "_offer",
        "_active",
        "_cumulative",
        "_total",
        "_room",
    )

    def __init__(self, pools, size, seed):
        """构造商店。

        ``pools`` 为池定义序列或 ``{name: weight}`` 映射；``size`` 为每次
        刷新的槽位上限（>= 1）；``seed`` 为整数随机种子。非法输入抛出
        :class:`ShopError` 的对应子类。
        """
        parsed = _parse_pools(pools)
        self.size = _validate_size(size)
        self.seed = _validate_seed(seed)

        self._weights = tuple(float(weight) for _, weight, _, _ in parsed)
        self._caps = tuple(cap for _, _, _, cap in parsed)
        self._ids = []
        self._item_pool = []
        self._avail = [[] for _ in parsed]
        self._pos = []
        self._catalog = {}
        for pool_index, (_, _, items, _) in enumerate(parsed):
            for item in items:
                item_index = len(self._ids)
                self._ids.append(item)
                self._item_pool.append(pool_index)
                self._pos.append(len(self._avail[pool_index]))
                self._avail[pool_index].append(item_index)
                self._catalog[item] = item_index

        self._bought = set()          # 已购条目下标
        self._stamp = [0] * len(self._ids)  # 本次刷新已出现标记
        self._epoch = 0
        self._offer = []
        self._rebuild_pool_weights()

    def _rebuild_pool_weights(self):
        """重建"仍可出货的池"及其累积权重（构造与每次购买后调用）。"""
        weights = self._weights
        avail = self._avail
        active = tuple(
            p for p in range(len(weights)) if weights[p] > 0.0 and avail[p]
        )
        cumulative = []
        total = 0.0
        for p in active:
            total += weights[p]
            cumulative.append(total)
        self._active = active
        self._cumulative = cumulative
        self._total = total
        caps = self._caps
        self._room = [
            caps[p] if caps[p] < len(avail[p]) else len(avail[p])
            for p in active
        ]

    # ------------------------------------------------------------------
    def refresh(self, t):
        """刷新商店并返回条目 id 列表（长度 <= ``size``）。

        ``(seed, t, 已购集合)`` 相同则结果相同；同一条目在一次刷新中至多
        出现一次、同一池不超过其上限；已购买条目不会出现。
        """
        t = _validate_finite_time(t)

        self._epoch += 1
        epoch = self._epoch
        stamp = self._stamp
        avail = self._avail
        ids = self._ids
        active = self._active
        cumulative = self._cumulative
        total = self._total
        size = self.size

        if not active:
            self._offer = []
            return []

        # 每个池本槽位可再出的条数：min(上限, 未购条目数)。room 只在购买
        # 时变化，这里整体复制一份供本次刷新消费。
        room = self._room[:]
        n_active = len(active)
        open_pools = 0
        for value in room:
            if value > 0:
                open_pools += 1
        # 抽样时抽到"本刷新已满"的池则重抽；重抽过多时退化为线性扫描。
        # 拒绝采样按权重条件化后仍是按池权重的精确抽样。
        miss_limit = n_active + 4

        # 内联 SplitMix64 状态与双精度换算，热路径上避免方法调用开销。
        state = _derive_seed(self.seed, t)
        golden = _GOLDEN
        mask = _MASK
        scale = _DOUBLE_SCALE
        shift = 11
        bias = 0x94D049BB133111EB

        offer = []
        offer_len = 0
        biased = False
        while offer_len < size and open_pools > 0:
            chosen_pos = -1
            if not biased:
                for _ in range(miss_limit):
                    # r = random() * total
                    state = (state + golden) & mask
                    z = state
                    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
                    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
                    r = ((z ^ (z >> 31)) >> shift) * scale * total
                    j = bisect.bisect_right(cumulative, r)
                    if j >= n_active:
                        j = n_active - 1
                    if room[j] > 0:
                        chosen_pos = j
                        break

            if chosen_pos < 0:
                # 退化路径：在仍有空位的池上按权重线性抽取；本刷新后续
                # 槽位都走这条路径，避免反复做无效拒绝。
                biased = True
                scan_total = 0.0
                for j in range(n_active):
                    if room[j] > 0:
                        scan_total += self._weights[active[j]]
                state = (state + golden) & mask
                z = state
                z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
                z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
                r = ((z ^ (z >> 31)) >> shift) * scale * scan_total
                acc = 0.0
                for j in range(n_active):
                    if room[j] > 0:
                        acc += self._weights[active[j]]
                        if r < acc:
                            chosen_pos = j
                            break
                if chosen_pos < 0:  # pragma: no cover - 浮点误差兜底
                    for j in range(n_active - 1, -1, -1):
                        if room[j] > 0:
                            chosen_pos = j
                            break
                    if chosen_pos < 0:
                        break

            pool_avail = avail[active[chosen_pos]]
            item_index = -1
            if biased:
                # 退化路径下池内条目可能已被本刷新抽去大半，先过滤。
                candidates = [
                    idx for idx in pool_avail if stamp[idx] != epoch
                ]
                if candidates:
                    state = (state + golden) & mask
                    z = state
                    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
                    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
                    item_index = candidates[((z ^ (z >> 31)) * len(candidates)) >> 64]
            else:
                length = len(pool_avail)
                for _ in range(8):
                    state = (state + golden) & mask
                    z = state
                    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
                    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
                    idx = pool_avail[((z ^ (z >> 31)) * length) >> 64]
                    if stamp[idx] != epoch:
                        item_index = idx
                        break
                if item_index < 0:
                    for idx in pool_avail:
                        if stamp[idx] != epoch:
                            item_index = idx
                            break
            if item_index < 0:  # pragma: no cover - room > 0 时必有未出现条目
                room[chosen_pos] = 0
                open_pools -= 1
                continue
            stamp[item_index] = epoch
            room[chosen_pos] -= 1
            if room[chosen_pos] == 0:
                open_pools -= 1
            offer.append(ids[item_index])
            offer_len += 1

        self._offer = offer
        return list(offer)

    # ------------------------------------------------------------------
    def buy(self, item):
        """购买条目。

        条目须为目录中的已知 id 且尚未购买：成功时标记为已购、从可用列表
        摘除（之后的刷新不再出现）并返回 ``True``；否则返回 ``False``
        （不抛异常）。
        """
        if item not in self._catalog:
            return False
        item_index = self._catalog[item]
        if item_index in self._bought:
            return False
        self._bought.add(item_index)

        pool_index = self._item_pool[item_index]
        pool_avail = self._avail[pool_index]
        position = self._pos[item_index]
        last = pool_avail[-1]
        pool_avail[position] = last
        self._pos[last] = position
        pool_avail.pop()

        # 池可能被买空，重建参与抽样的池与累积权重。
        self._rebuild_pool_weights()

        if item in self._offer:
            self._offer = [entry for entry in self._offer if entry != item]
        return True

    # ------------------------------------------------------------------
    def price(self, item, discount):
        """返回折后价格 ``max(MIN_PRICE, item * (1 - discount))``（浮点）。

        ``item`` 为基础价格（有限非负数），``discount`` 为 [0, 1] 内的
        折扣率；不做舍入。非法输入抛出 :class:`ShopError` 子类。
        """
        base = _validate_base_price(item)
        rate = _validate_discount(discount)
        value = base * (1.0 - rate)
        return float(value if value >= MIN_PRICE else MIN_PRICE)
