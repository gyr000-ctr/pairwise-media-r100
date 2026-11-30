"""lootreserve 核心 API（初始未实现，仅标准库）。"""


class LootReserve:
    def __init__(self, budget):
        """构造"""
        raise NotImplementedError

    def reserve(self, item, n):
        """预留"""
        raise NotImplementedError

    def release(self, item):
        """释放"""
        raise NotImplementedError

    def left(self):
        """剩余预算"""
        raise NotImplementedError
