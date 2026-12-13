from fractions import Fraction
from itertools import product
from random import Random
from rank_audit import auc, band_options, minimum, rank2

def windows(bits):
    result = []
    start = None
    for i, bit in enumerate((*bits, 0)):
        if bit and start is None:
            start = i
        elif not bit and start is not None:
            result.append((start, i-1))
            start = None
    return result

def paired_auc(scores, bits):
    pos = [v for v, b in zip(scores, bits) if b]
    neg = [v for v, b in zip(scores, bits) if not b]
    twice_credit = sum(2 * (p > q) + (p == q) for p in pos for q in neg)
    return Fraction(twice_credit, 2 * len(pos) * len(neg))

def allowed(base, trial, radius):
    if len(base) != len(trial):
        return False
    return all(max(abs(a-c), abs(b-d)) <= radius and max(a,c) <= min(b,d)
               for (a,b),(c,d) in zip(base,trial))

rng = Random(42)
checked = 0
for n in range(2, 9):
    a, b = [[rng.randrange(4) for _ in range(n)] for _ in range(2)]
    ra, rb = rank2(a), rank2(b)
    w = [x-y for x, y in zip(ra, rb)]
    reference = []
    for bits in product((0, 1), repeat=n):
        p = sum(bits)
        if p in (0, n):
            continue
        spans = windows(bits)
        da, db = paired_auc(a,bits), paired_auc(b,bits)
        assert da == auc(ra,spans) and db == auc(rb,spans)
        reference.append((spans, 2 * p * (n-p) * (da-db)))
    for base, _ in reference:
        for r in (0, 1, 2):
            opts = band_options(list(range(n)), base, r)
            exact = [v for spans, v in reference if allowed(base, spans, r)]
            for sign in (-1, 1):
                cost, path = minimum([sign * v for v in w], opts)
                assert cost == min(sign * v for v in exact)
                assert allowed(base, path, r)
                p = sum(end-start+1 for start, end in path)
                assert cost == sign * 2 * p * (n-p) * (auc(ra,path)-auc(rb,path))
            checked += 1
print("nominal-mask x radius cases:", checked)
