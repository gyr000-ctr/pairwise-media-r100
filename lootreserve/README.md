# lootreserve

## 题面（可直接粘贴）

掉落预留（软保底分配 + 拾取锁）。约束：预留量不超过预算且剩余量守恒（≤1e-12）；同一物品被多次预留时按提交序排队且锁不重入（可测）；释放后按队列顺序交付（≤1e-12）；预算耗尽后预留被拒绝并给出缺口；10 万次操作不超过 400 ms；非法数量可区分报错。 工作目录为仓库内的 lootreserve/。 验收：cd lootreserve && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd lootreserve && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
