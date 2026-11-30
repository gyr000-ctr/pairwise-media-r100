"""任务书全项验收脚本（仅本地验证用，不参与 pytest）。"""
import time

from tauntqueue import (
    TauntQueue,
    TauntError,
    InvalidDurationError,
    InvalidTargetError,
)


def check(name, ok, extra=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {extra}")
    if not ok:
        check.failed += 1


check.failed = 0

# 1. 强制目标与逐帧查询一致（绝对时间，无累计舍入分歧，<=1e-12）
TauntQueue.reset()
q = TauntQueue(4)
q.taunt("boss", 2.0)
ok = True
for i in range(1, 20):  # now = 0.1 .. 1.9，boss 仍存活
    q.tick(0.1)
    if q.active() != "boss":
        ok = False
    r = q.remaining()
    # 重复查询绝不产生漂移（remaining 由绝对到期时间重算，不做累计减法）
    if q.remaining() != r or q.active() != "boss":
        ok = False
    # 与解析式 2.0 - elapsed 的偏差必须 <=1e-12
    if abs(r - (2.0 - 0.1 * i)) > 1e-12:
        ok = False
check("强制目标逐帧一致+剩余时长<=1e-12", ok, f"remaining={q.remaining()!r}")

# 2. 嘲讽结束到恢复原目标之间无空帧；切换保护（排队不抢占）
# 约定：now 到达绝对到期时间当时帧即结束（remaining()==0.0 必然已失效），
# 到期清理与目标切换/恢复在同一个 tick 内完成，任何帧都不会出现空目标。
TauntQueue.reset(target="hero")
q = TauntQueue(4)
q.taunt("a", 1.0)
q.taunt("b", 2.0)
frames = [q.active()]          # 帧0：a 生效
q.tick(0.5)
frames.append(q.active())      # 帧1：仍 a（b 排队，不抢占）
q.tick(0.5)                    # now=1：a 当帧到期，同帧接棒 b
frames.append(q.active())      # 帧2：b（无 None 空帧），剩余恰为 1.0
handoff_remaining = q.remaining()
q.tick(1.0)                    # now=2：b 当帧到期，同帧恢复 hero
frames.append(q.active())      # 帧3：hero
check("切换保护+无空帧+到期恢复原目标",
      frames == ["a", "a", "b", "hero"] and abs(handoff_remaining - 1.0) < 1e-12,
      str(frames))

# 非整点 tick：交接与恢复同样无空帧
TauntQueue.reset(target="hero")
q = TauntQueue(4)
q.taunt("a", 1.0)
q.taunt("b", 3.0)
seq = []
for _ in range(5):
    seq.append(q.active())
    q.tick(0.75)
# now=.75 a；1.5 b；2.25 b；3.0 b 到期->hero；再 .75 仍 hero
check("非整点 tick 交接无空帧",
      seq == ["a", "a", "b", "b", "hero"], str(seq))

# b 在 a 到期瞬间的剩余时长 = 2.0 - 1.0，绝对时间记账
TauntQueue.reset()
q = TauntQueue(4)
q.taunt("a", 1.0)
q.taunt("b", 2.0)
q.tick(1.0)
check("接棒目标剩余时长按绝对时间结算",
      q.active() == "b" and abs(q.remaining() - 1.0) <= 1e-12,
      f"active={q.active()} remaining={q.remaining()}")

# 3. 同一目标重复提交按剩余时长取大（<=1e-12）
TauntQueue.reset()
q = TauntQueue(4)
q.taunt("boss", 2.0)
q.taunt("boss", 1.0)                       # 更短：忽略
ok = q.size() == 1 and abs(q.remaining() - 2.0) < 1e-12
q.taunt("boss", 3.0)                       # 更长：刷新到 3.0
ok = ok and abs(q.remaining() - 3.0) < 1e-12
q.tick(0.5)
q.taunt("boss", 1.0)                       # 新剩余 1.0 < 现剩余 2.5：忽略
ok = ok and abs(q.remaining() - 2.5) < 1e-12 and q.size() == 1
check("重复提交按剩余时长取大", ok, f"remaining={q.remaining()} size={q.size()}")

# 刷新不改变队列位置（切换保护不被重复提交打破）：
# a 刷新后仍在队首；若实现错误地重新入队，队首会变成 b。
TauntQueue.reset()
q = TauntQueue(4)
q.taunt("a", 1.0)
q.taunt("b", 20.0)
q.taunt("a", 10.0)                         # a 刷新：到期时间变为 10，仍在队首
q.tick(1.5)
check("刷新后续期生效且仍占队首", q.active() == "a"
      and abs(q.remaining() - 8.5) < 1e-12, f"active={q.active()}")
q.tick(8.5)                                # now=10：a 当帧到期，b 仍存活
check("原队首到期后才轮到下一个", q.active() == "b", f"active={q.active()}")

# 4. 队列上限：超出丢弃最早到期条目（取非队首受害者以观察 FIFO 接棒）
TauntQueue.reset()
q = TauntQueue(2)
q.taunt("a", 3.0)    # 到期 now=3
q.taunt("b", 2.0)    # 到期 now=2  <- 存活条目中最早到期
q.taunt("c", 10.0)   # 满员：b 被丢弃，队列变为 a -> c
seq = []
for _ in range(5):
    seq.append(q.active())
    q.tick(1.0)
# now=0..2：a；now=3 当帧 a 到期、同帧接棒 c（无空帧）；now=3..4：c
expected = ["a", "a", "a", "c", "c"]
check("上限驱逐最早到期者", seq == expected and "b" not in seq, str(seq))

# 最早到期者是队首时，驱逐后同帧即可切到下一个目标
TauntQueue.reset()
q = TauntQueue(2)
q.taunt("a", 1.0)
q.taunt("b", 5.0)
q.taunt("c", 10.0)                         # a（最早到期）被丢弃
check("驱逐队首后同帧切换", q.active() == "b" and q.size() == 2,
      f"active={q.active()} size={q.size()}")

# 跨实例共享状态（同仓库约定：不同实例看到同一队列）
TauntQueue.reset()
TauntQueue(4).taunt("boss", 2.0)
check("跨实例共享队列", TauntQueue(4).active() == "boss"
      and abs(TauntQueue(4).remaining() - 2.0) < 1e-12)

# 5. 性能：10 万次更新 < 300ms
TauntQueue.reset()
q = TauntQueue(4)
for i in range(4):
    q.taunt(f"t{i}", 1000.0)
t0 = time.perf_counter()
for _ in range(100_000):
    q.tick(0.001)
    q.active()
    q.remaining()
dt_ms = (time.perf_counter() - t0) * 1000
check("10万次更新<300ms", dt_ms < 300, f"{dt_ms:.1f} ms")

# 高负载混合场景：10 万次 taunt/tick（cap=4，持续驱逐）
TauntQueue.reset()
q = TauntQueue(4)
t0 = time.perf_counter()
for i in range(100_000):
    q.taunt(f"x{i % 8}", 1.0 + (i % 5))
    q.tick(0.5)
dt_ms = (time.perf_counter() - t0) * 1000
check("10万次混合提交+推进<300ms", dt_ms < 300, f"{dt_ms:.1f} ms")

# 6. 非法时长与非法目标可区分报错
def expect(exc, fn):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        return isinstance(e, exc), type(e).__name__
    return False, "no-error"


duration_cases = [
    lambda: TauntQueue(4).taunt("a", 0.0),
    lambda: TauntQueue(4).taunt("a", -1.0),
    lambda: TauntQueue(4).taunt("a", float("nan")),
    lambda: TauntQueue(4).taunt("a", float("inf")),
    lambda: TauntQueue(4).taunt("a", "1.0"),
    lambda: TauntQueue(4).taunt("a", True),
    lambda: TauntQueue(4).tick(float("nan")),
    lambda: TauntQueue(4).tick(-0.1),
]
target_cases = [
    lambda: TauntQueue(4).taunt("", 1.0),
    lambda: TauntQueue(4).taunt(None, 1.0),
    lambda: TauntQueue(4).taunt(123, 1.0),
]
ok_dur = all(expect(InvalidDurationError, fn)[0] for fn in duration_cases)
ok_tgt = all(expect(InvalidTargetError, fn)[0] for fn in target_cases)
# 两类异常彼此可区分，且都属于 ValueError
ok_distinct = (
    not issubclass(InvalidDurationError, InvalidTargetError)
    and not issubclass(InvalidTargetError, InvalidDurationError)
    and issubclass(TauntError, ValueError)
    and expect(InvalidTargetError, lambda: TauntQueue(4).taunt("", 1.0))[0]
    and expect(InvalidDurationError, lambda: TauntQueue(4).taunt("a", 0.0))[0]
)
check("非法时长报 InvalidDurationError", ok_dur)
check("非法目标报 InvalidTargetError", ok_tgt)
check("两类异常可区分且均为 ValueError", ok_distinct)
ok_cap, name = expect(ValueError, lambda: TauntQueue(0))
check("cap=0 报 ValueError", ok_cap, name)

# 7. 确定性：相同调用序列产生完全一致的状态流
def run_stream():
    TauntQueue.reset()
    q = TauntQueue(4)
    out = []
    for i in range(20):
        q.taunt(f"t{i % 6}", 1.0 + (i % 3) * 0.5)
        q.tick(0.4)
        out.append((q.active(), round(q.remaining(), 12), q.size()))
    return out


check("同序列确定性可复现", run_stream() == run_stream())

# 8. 边界类型与空队列行为
TauntQueue.reset()
q = TauntQueue(4)
check("空队列 active/remaining/size",
      q.active() is None and q.remaining() == 0.0
      and isinstance(q.remaining(), float) and isinstance(q.size(), int)
      and q.taunt("a", 1.0) is True)

print()
print("RESULT:", "ALL PASS" if check.failed == 0 else f"{check.failed} FAILED")
raise SystemExit(1 if check.failed else 0)
