"""Recompute upstream PATE 0.1.1 for each trace, parallelizing independent traces."""
import argparse
import csv
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from importlib.metadata import version
import numpy as np
from pate.PATE_metric import PATE
from audit import ROOT, OUT, signals, windows, write_csv

def score_trace(item):
    trace, events = item
    grid, a, b, _ = signals(trace)
    g = np.asarray(grid)
    row = {"trace": trace}
    previous_mask = None
    for label, spans in zip(("root", "ext"), windows(events)):
        mask = np.zeros(len(g), dtype=int)
        for left, right in spans:
            mask[(g >= left) & (g <= right)] = 1
        if not 0 < mask.sum() < len(g):
            raise ValueError(f"Only one class for {trace} {label}")
        for model, scores in (("a", a), ("b", b)):
            if previous_mask is not None and np.array_equal(mask, previous_mask):
                value = row["root_" + model]
            else:
                value = PATE(mask, np.asarray(scores), e_buffer=4, d_buffer=4, n_jobs=1,
                             num_desired_thresholds=100, num_splits_MaxBuffer=1,
                             include_zero=False, Big_Data=True)
            if not np.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"Invalid PATE for {trace}")
            row[label + "_" + model] = float(value)
        row[label + "_delta"] = row[label + "_a"] - row[label + "_b"]
        previous_mask = mask
    return row

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    assert version("pate") == "0.1.1"
    grouped = defaultdict(list)
    with (ROOT/"inputs/events.csv").open(encoding="utf-8") as f:
        for event in csv.DictReader(f):
            grouped[event["trace_name"]].append(event)
    OUT.mkdir(exist_ok=True)
    results = []
    with ProcessPoolExecutor(max_workers=args.jobs) as ex:
        jobs = [ex.submit(score_trace, item) for item in sorted(grouped.items(),key=lambda x:-len(x[1]))]
        for job in as_completed(jobs):
            row = job.result()
            results.append(row)
            print(row["trace"], len(results), "/", len(jobs), flush=True)
            write_csv(OUT/"pate-progress.csv", sorted(results, key=lambda r:r["trace"]))
    write_csv(OUT/"pate.csv", sorted(results, key=lambda r:r["trace"]))
    (OUT/"pate-progress.csv").unlink(missing_ok=True)
if __name__=="__main__":
    main()
