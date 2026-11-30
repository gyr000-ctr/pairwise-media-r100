# rewardpick

## 题面（可直接粘贴）

奖励挑选（加权轮盘 + 无重复 + 预算截断）。约束：抽取概率与权重比一致，大样本卡方检验通过；同种子可复现、不同种子序列不同；不允许重复直到池耗尽，耗尽返回 None；必须支持按预算截断——当累计价值已达预算时停止并返回已选集合（≤1e-12 超支）；权重为 0 的条目永不选中（可测）；10 万次抽取不超过 400 ms；非法权重与非法预算可区分报错。 工作目录为仓库内的 rewardpick/。 验收：cd rewardpick && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd rewardpick && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
