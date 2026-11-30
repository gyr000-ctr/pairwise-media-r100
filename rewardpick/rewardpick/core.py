"""rewardpick 核心 API（初始未实现，仅标准库）。"""


class RewardPick:
    def __init__(self, weights, seed, unique):
        """构造"""
        raise NotImplementedError

    def pick(self):
        """抽取"""
        raise NotImplementedError

    def remaining(self):
        """剩余"""
        raise NotImplementedError
