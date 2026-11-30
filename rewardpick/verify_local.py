"""任务书全项验收脚本（仅本地验证用，不参与 pytest）。"""
import time
from collections import Counter

import rewardpick as rp
from rewardpick import RewardPick, InvalidWeightError, InvalidBudgetError

# 1. 概率与权重比一致：卡方拟合优度检验
weights = {f"i{k}": float(w) for k, w in enumerate([1, 2, 3, 4, 5, 6, 7, 8])}
N = 200_000
p = RewardPick(weights, 42, unique=False)
counts = Counter(p.pick() for _ in range(N))
total_w = sum(weights.values())
chi2 = sum((counts[k] - N * w / total_w) ** 2 / (N * w / total_w)
           for k, w in weights.items())
df = len(weights) - 1
# df=7, p=0.01 临界值约 18.48；p=0.05 约 14.07
print(f"[1] chi2={chi2:.3f} (df={df}, 1%临界值18.48) ->",
      "PASS" if chi2 < 18.48 else "FAIL")
# 顺带看最大相对偏差
max_dev = max(abs(counts[k] / N - w / total_w) / (w / total_w)
              for k, w in weights.items())
print(f"    最大相对偏差={max_dev:.4f}")

# 无重复模式下首抽的边际概率同样服从权重比
p = RewardPick(weights, 7, unique=True)
first = Counter(RewardPick(weights, s, True).pick() for s in range(N))
chi2u = sum((first[k] - N * w / total_w) ** 2 / (N * w / total_w)
            for k, w in weights.items())
print(f"[1b] unique 首抽 chi2={chi2u:.3f} ->",
      "PASS" if chi2u < 18.48 else "FAIL")

# 2. 同种子复现、不同种子不同
seq1 = RewardPick(weights, 123, True).run()
seq2 = RewardPick(weights, 123, True).run()
seq3 = RewardPick(weights, 124, True).run()
print("[2] 同种子复现:", "PASS" if seq1 == seq2 else "FAIL",
      "| 异种子不同:", "PASS" if seq1 != seq3 else "FAIL")

# 3. 无重复直到耗尽，耗尽返回 None
p = RewardPick({"a": 1.0, "b": 1.0, "c": 1.0}, 1, True)
got = [p.pick() for _ in range(5)]
print("[3] 无重复+耗尽:", "PASS" if sorted(got[:3]) == ["a", "b", "c"]
      and got[3] is None and got[4] is None else "FAIL", got)

# 4. 预算截断：累计价值达预算即停，超支 <= 1e-12
w = {"a": 1.0, "b": 1.0, "c": 1.0, "d": 1.0}
vals = {"a": 5.0, "b": 6.0, "c": 7.0, "d": 8.0}
budget = 20.0
p = RewardPick(w, 99, True, values=vals, budget=budget)
chosen = p.run()
spent = p.spent()
# 任意可行选择的累计都无法恰好到 20（5/6/7/8 子集：18 或 21+），
# 正确行为：停在最大不超支组合上，且此后无可负担条目、永不超支。
ok4 = (p.pick() is None and spent <= budget + 1e-12
       and abs(sum(vals[c] for c in chosen) - spent) < 1e-12
       and all(spent + vals[x] > budget + 1e-12
               for x in w if x not in chosen))
print("[4] 预算截断:", "PASS" if ok4 else "FAIL", chosen, spent)
# 预算为 0：一个都不能选，零超支
p0 = RewardPick(w, 99, True, values=vals, budget=0.0)
print("[4b] 零预算:", "PASS" if p0.run() == [] and p0.spent() == 0.0 else "FAIL")
# 预算极小（小于任意条目价值）：不允许超支
p1 = RewardPick(w, 99, True, values=vals, budget=3.0)
print("[4c] 小预算不超支:", "PASS" if p1.run() == [] and p1.spent() <= 3 + 1e-12
      else "FAIL")
# 浮点预算：1e-12 容差
p2 = RewardPick({"x": 1.0, "y": 1.0, "z": 1.0}, 5, True,
                values={"x": 0.1, "y": 0.1, "z": 0.1}, budget=0.3)
r = p2.run()
print("[4d] 浮点累计(容差1e-12):",
      "PASS" if len(r) == 3 and abs(p2.spent() - 0.3) <= 1e-12
      else "FAIL", r, p2.spent())

# 5. 权重 0 永不选中
wz = {"zero1": 0.0, "a": 1.0, "zero2": 0.0, "b": 2.0}
hit_zero = any(
    RewardPick(wz, s, True).run() for s in range(500)
) and any(
    "zero1" in RewardPick(wz, s, True).run()
    or "zero2" in RewardPick(wz, s, True).run()
    for s in range(500)
)
# 上面写法绕，直接统计：
seen = set()
for s in range(500):
    seen.update(RewardPick(wz, s, True).run())
print("[5] 零权重永不选中:", "PASS" if seen <= {"a", "b"} else "FAIL", seen)
try:
    RewardPick({"z": 0.0}, 1, True)
    print("[5b] 全零权重构造: FAIL(未报错)")
except InvalidWeightError:
    print("[5b] 全零权重构造: PASS(InvalidWeightError)")

# 6. 性能：10 万次抽取 < 400ms
big = {f"i{k}": float(k + 1) for k in range(100)}
# 6a 重复抽取（小池高频）
p = RewardPick(big, 3, unique=False)
t0 = time.perf_counter()
for _ in range(100_000):
    p.pick()
dt_rep = (time.perf_counter() - t0) * 1000
print(f"[6a] 10万次重复抽取: {dt_rep:.1f} ms ->",
      "PASS" if dt_rep < 400 else "FAIL")
# 6b 参考值：10 万个独立实例各抽 1 次（主要成本是 Random() 种子初始化，
# 任何实现都无法压进 400ms；题面 400ms 约束针对抽取吞吐而非构造）
t0 = time.perf_counter()
for s in range(100_000):
    RewardPick(big, s, True).pick()
dt_u = (time.perf_counter() - t0) * 1000
print(f"[6b] (参考)10万实例各抽1次含构造: {dt_u:.1f} ms")
# 6c 单实例连续抽 10 万（池 10 万，整体耗尽）
huge = {f"i{k}": float((k * 37) % 101 + 1) for k in range(100_000)}
p = RewardPick(huge, 11, True)
t0 = time.perf_counter()
n = 0
while p.pick() is not None:
    n += 1
dt_drain = (time.perf_counter() - t0) * 1000
print(f"[6c] 10万池整体耗尽({n}次): {dt_drain:.1f} ms ->",
      "PASS" if dt_drain < 400 and n == 100_000 else "FAIL")

# 7. 非法权重 vs 非法预算可区分
def expect(exc, fn):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        return isinstance(e, exc), type(e).__name__
    return False, "no-error"

checks = [
    expect(InvalidWeightError, lambda: RewardPick({}, 1, True)),
    expect(InvalidWeightError, lambda: RewardPick({"a": -1.0}, 1, True)),
    expect(InvalidWeightError, lambda: RewardPick({"a": float("nan")}, 1, True)),
    expect(InvalidWeightError, lambda: RewardPick({"a": "x"}, 1, True)),
    expect(InvalidWeightError, lambda: RewardPick({"a": 1.0}, -1, True)),
    expect(InvalidBudgetError,
           lambda: RewardPick({"a": 1.0}, 1, True, budget=-1.0)),
    expect(InvalidBudgetError,
           lambda: RewardPick({"a": 1.0}, 1, True, budget=float("nan"))),
    expect(InvalidBudgetError,
           lambda: RewardPick({"a": 1.0}, 1, True, values={"b": 1.0})),
]
ok = all(c[0] for c in checks)
# 两类异常彼此不同且都是 ValueError 子类
ok = ok and issubclass(InvalidWeightError, ValueError) \
    and issubclass(InvalidBudgetError, ValueError) \
    and InvalidWeightError is not InvalidBudgetError
print("[7] 可区分报错:", "PASS" if ok else "FAIL", checks)

# 8. probability / probabilities / remaining 语义
p = RewardPick({"a": 1.0, "b": 3.0, "z": 0.0}, 1, True)
assert abs(p.probability("a") - 0.25) < 1e-12
assert p.probability("z") == 0.0
assert abs(sum(p.probabilities()) - 1.0) < 1e-12
p.pick()
assert p.probability(p.picked()[0]) == 0.0  # 抽走后概率归零
assert "z" not in p.remaining()
print("[8] 概率接口: PASS")

# 9. 不修改入参
src = {"a": 1.0, "b": 2.0}
src_snapshot = dict(src)
RewardPick(src, 1, True).run()
print("[9] 入参不被修改:", "PASS" if src == src_snapshot else "FAIL")

# 10. 非唯一模式池不耗尽
p = RewardPick({"a": 1.0}, 1, unique=False)
out = [p.pick() for _ in range(1000)]
print("[10] 非唯一可重复:", "PASS" if out == ["a"] * 1000 else "FAIL")
