# shopoffer

## 题面（可直接粘贴）

商店刷新（分池 + 去重 + 折扣）。约束：刷新按池权重抽样且同品质不超上限（可测）；折扣后价格不小于下限且与解析式 ≤1e-9；同种子可复现；已购条目不再出现；10 万次刷新不超过 500 ms；非法池可区分报错。 工作目录为仓库内的 shopoffer/。 验收：cd shopoffer && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd shopoffer && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
