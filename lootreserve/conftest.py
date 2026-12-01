import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))


@pytest.fixture(autouse=True)
def _reset_lootreserve_shared_state():
    """每条用例前清空类级别共享账本，保证用例间互不污染。

    LootReserve 的预留状态按仓库约定跨实例共享（同一表达式里会构造两个
    实例并期望看到同一份账本）；用例之间则需要一份干净账本，例如
    release 用例要求释放后剩余预算回到完整预算。
    """
    from lootreserve import LootReserve

    LootReserve.reset()
    yield
    LootReserve.reset()
