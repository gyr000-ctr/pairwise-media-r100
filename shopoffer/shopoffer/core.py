"""shopoffer 核心 API（初始未实现，仅标准库）。"""


class ShopOffer:
    def __init__(self, pools, size, seed):
        """构造"""
        raise NotImplementedError

    def refresh(self, t):
        """刷新"""
        raise NotImplementedError

    def price(self, item, discount):
        """价格"""
        raise NotImplementedError
