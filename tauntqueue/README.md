# tauntqueue

## 题面（可直接粘贴）

嘲讽队列（强制目标 + 切换保护）。约束：嘲讽期间强制目标与逐帧查询一致（≤1e-12）；嘲讽结束到恢复原目标之间不得有空帧（可测）；同一目标重复提交按剩余时长取大（≤1e-12）；队列长度上限生效且超出丢弃最早到期；10 万次更新不超过 300 ms；非法时长与非法目标可区分报错。 工作目录为仓库内的 tauntqueue/。 验收：cd tauntqueue && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd tauntqueue && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
