from bisect import bisect_left, bisect_right
from fractions import Fraction
from itertools import accumulate
from math import isfinite

def rank2(scores):
    """从小到大排名；并列取中秩，返回两倍秩的整数。"""
    if not all(isfinite(x) for x in scores):
        raise ValueError("scores must be finite")
    order = sorted(range(len(scores)), key=scores.__getitem__)
    out = [0] * len(order)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and scores[order[j]] == scores[order[i]]:
            j += 1
        for t in order[i:j]:
            out[t] = (i + 1) + j
        i = j
    return out

def auc(ranks2, windows):
    """输入已对齐、排序、互不相交的闭区间，用有理数复分。"""
    n = len(ranks2)
    p = sum(b - a + 1 for a, b in windows)
    if not 0 < p < n:
        raise ValueError("AUROC requires both classes")
    total = sum(sum(ranks2[a:b+1]) for a, b in windows)
    return Fraction(total - p * (p + 1), 2 * p * (n - p))

def project(grid, start, end):
    """grid 是参与评分的有效观测格号。把物理格闭区间映为表内行号。"""
    a = bisect_left(grid, start)
    b = bisect_right(grid, end) - 1
    return (a, b) if a <= b else None

def band_options(grid, windows, radius):
    """每个事件的可行行号区间 -> 一份物理格见证。窗口须在轨迹内。"""
    if not grid or any(b <= a for a, b in zip(grid, grid[1:])):
        raise ValueError("grid must be nonempty and strictly increasing")
    if radius < 0:
        raise ValueError("radius must be nonnegative")
    rows = []
    for left, right in windows:
        if not grid[0] <= left <= right <= grid[-1]:
            raise ValueError("window outside observation span")
        alternatives = {}
        for a in range(max(grid[0], left-radius), min(grid[-1], left+radius, right)+1):
            for b in range(max(a, left, right-radius), min(grid[-1], right+radius)+1):
                key = project(grid, a, b)
                if key is not None:
                    alternatives.setdefault(key, (a, b))
        rows.append(alternatives)
    return rows

def end_options(grid, core, extended):
    """固定左端，右端可在两个已记录结束格之间取整数。"""
    if len(core) != len(extended):
        raise ValueError("event lists must correspond")
    result = []
    for (a, b), (a2, e) in zip(core, extended):
        if a != a2 or not grid[0] <= a <= b <= e <= grid[-1]:
            raise ValueError("unmatched or censored interval")
        row = {}
        for end in range(b, e + 1):
            key = project(grid, a, end)
            if key is not None:
                row.setdefault(key, (a, end))
        result.append(row)
    return result

def minimum(weights, options):
    """最小权重和与一份行号见证。相邻事件间至少一个有效背景点。"""
    if not options:
        raise ValueError("at least one event is required")
    n = len(weights)
    sums = [0, *accumulate(weights)]
    prev = {-2: 0}
    backtrack = []
    for choices in options:
        ends = sorted(prev)
        prefix_best = []
        for end in ends:
            item = (prev[end], end)
            prefix_best.append(min(prefix_best[-1], item) if prefix_best else item)
        next_state = {}
        before = {}
        for a, b in choices:
            if not 0 <= a <= b < n:
                raise ValueError("invalid candidate interval")
            if a == 0 and b == n - 1:
                continue
            if a not in before:
                j = bisect_right(ends, a - 2) - 1
                before[a] = prefix_best[j] if j >= 0 else None
            if before[a] is None:
                continue
            cost, prev_end = before[a]
            item = (cost + sums[b+1] - sums[a], a, prev_end)
            if b not in next_state or item < next_state[b]:
                next_state[b] = item
        if not next_state:
            raise ValueError("no jointly feasible labeling")
        backtrack.append({b: (a, e) for b, (_, a, e) in next_state.items()})
        prev = {b: item[0] for b, item in next_state.items()}
    cost, end = min((v, b) for b, v in prev.items())
    path = []
    for parents in reversed(backtrack):
        start, prior_end = parents[end]
        path.append((start, end))
        end = prior_end
    return cost, list(reversed(path))

if __name__ == "__main__":
    grid = list(range(9))
    ra = rank2([int(t in (3, 4)) for t in grid])
    rb = rank2([int(t in (6, 7)) for t in grid])
    w = [x-y for x, y in zip(ra, rb)]
    for r in (0, 1, 2):
        choices = band_options(grid, [(3, 5)], r)
        cost, path = minimum(w, choices)
        physical = [row[key] for row, key in zip(choices, path)]
        print(r, cost, physical, auc(ra, path), auc(rb, path))
        assert cost == (18, 0, -18)[r]
