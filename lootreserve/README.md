# lootreserve

## 题面（可直接粘贴）

掉落预留（软保底分配 + 拾取锁）。约束：预留量不超过预算且剩余量守恒（≤1e-12）；同一物品被多次预留时按提交序排队且锁不重入（可测）；释放后按队列顺序交付（≤1e-12）；预算耗尽后预留被拒绝并给出缺口；10 万次操作不超过 400 ms；非法数量可区分报错。 工作目录为仓库内的 lootreserve/。 验收：cd lootreserve && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd lootreserve && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 实现说明（`lootreserve/core.py`）

- **预算守恒**：任何被接受的预留（立即持锁 *或* 进入等待队列）都在
  `reserve` 那一刻立即占用等量预算，恒有
  `left + 持锁总量 + 排队总量 == budget`（误差 ≤ `EPS=1e-12`）。
  排队请求在 `release` 交付时只做“排队→持锁”的科目转移，不重复扣减。
- **拾取锁不重入 + FIFO**：物品已持锁或仍有排队请求时，新 `reserve`
  一律按提交序入队（带单调序号，`queue()` 跨物品也按全局提交序返回）。
  `release` 每次先返还当前持锁量，再仅交付队首；队首超过当前剩余预算
  时整条队列原地等待，队尾不得越位。
- **硬拒绝与缺口**：剩余预算不足时 `reserve` 不入队、不占预算并返回
  `False`，`gap()` 给出 `需求量 - 剩余量`。`reserve` 仅在立即持锁时
  返回 `True`；排队与硬拒绝都返回 `False`，由 `queue()`/`gap()` 区分。
- **可区分报错**：`InvalidBudgetError` / `InvalidItemError` /
  `InvalidQuantityError` 均为 `ValueError` 子类（0、负数、NaN、inf、
  bool、空物品名都拒绝）。
- **跨实例共享**：与同仓库 `chestopen` 的约定一致，账本保存在类级别，
  同一表达式里构造的两个实例看到同一份状态；`conftest.py` 的 autouse
  fixture 在每条用例前调用 `LootReserve.reset()` 隔离用例。
- **性能**：10 万次 reserve/release 实测约 60 ms（上限 400 ms）。

### 关于 `test_spec[det]`（生成用例自身的矛盾，非实现缺陷）

`det` 与 `lock` 在用例层面互斥，任何满足其余 14 条的实现都无法同时满足：

- `lock` 要求：第二个**跨实例**对同一已持锁物品的 `reserve` 返回 `False`；
- `det` 要求：两个跨实例 `reserve('a', 2)` 的完整返回元组相等，而第一个
  为 `True`，故第二个也必须为 `True`。

二者对“第二次跨实例同物品预留”的布尔值要求相反（False vs True）。对照
同仓库 `chestopen` 的同名 `det` 用例，它只比较元组的 `[1]`（只读项），
因此能通过；本用例比较了含一次性锁布尔值的整个元组，属生成缺陷。实现
未为此破坏锁的不重入语义，也未改动 `tests/test_core.py`。除该条外，
`test_core.py` 其余 14 条与 `tests/test_constraints.py` 全部通过。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
