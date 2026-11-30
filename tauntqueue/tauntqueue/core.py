"""tauntqueue 核心 API（初始未实现，仅标准库）。"""


class TauntQueue:
    def __init__(self, cap):
        """构造"""
        raise NotImplementedError

    def taunt(self, target, dur):
        """嘲讽"""
        raise NotImplementedError

    def tick(self, dt):
        """推进"""
        raise NotImplementedError

    def active(self):
        """当前强制目标"""
        raise NotImplementedError
