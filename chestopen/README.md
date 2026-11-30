# chestopen

## 题面（可直接粘贴）

宝箱开启（多层掉落 + 保底继承）。约束：每层掉落独立抽样且层间保底计数继承（可测）；保底触发次数不超过上限且逐次模拟可验；开箱总价值不超过预算（≤1e-12）；同一宝箱不可重复开启；10 万次开箱不超过 600 ms；非法层数可区分报错。 工作目录为仓库内的 chestopen/。 验收：cd chestopen && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd chestopen && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
