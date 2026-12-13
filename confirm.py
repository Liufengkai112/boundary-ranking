import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
from contextlib import contextmanager
from itertools import groupby
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

import pandas as pd
from rank_audit import auc, band_options, end_options, minimum, project, rank2

REV = "4101f6087f902fa150e392b65c957976faa84e40"
REPO = "exathlonbenchmark/exathlon"
BASE = f"https://raw.githubusercontent.com/{REPO}/{REV}/"
ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "raw-cache"
IDLE = [f"node{i}_CPU_ALL_Idle%" for i in range(5, 9)]

def request(url):
    return urlopen(Request(url, headers={"User-Agent": "boundary-audit"}), timeout=180)

def repo_tree():
    url = f"https://api.github.com/repos/{REPO}/git/trees/{REV}?recursive=1"
    with request(url) as f:
        tree = json.load(f)
    assert not tree["truncated"]
    return {e["path"]: e for e in tree["tree"] if e["type"] == "blob"}

def fetch(key, entries):
    entry = entries[key]
    path = CACHE / key
    path.parent.mkdir(parents=True, exist_ok=True)
    def verified(p):
        if not p.is_file() or p.stat().st_size != entry["size"]:
            return False
        h = hashlib.sha1(f"blob {entry['size']}\0".encode())
        with p.open("rb") as f:
            while block := f.read(1024 * 1024):
                h.update(block)
        return h.hexdigest() == entry["sha"]
    if verified(path):
        return path
    part = path.with_suffix(path.suffix + ".part")
    with request(BASE + key) as source, part.open("wb") as target:
        shutil.copyfileobj(source, target)
    if not verified(part):
        raise ValueError("Source checksum mismatch: " + key)
    os.replace(part, path)
    return path

@contextmanager
def csv_stream(trace, entries):
    stem = f"data/raw/app{trace.split('_')[0]}/{trace}"
    if stem + ".zip" in entries:
        archive = fetch(stem + ".zip", entries)
        with ZipFile(archive) as z, z.open(trace + ".csv") as f:
            yield f
        return
    for key in sorted(k for k in entries if k.startswith(stem + "/")):
        fetch(key, entries)
    archive = CACHE / stem / (trace + ".zip")
    exe = shutil.which("7z") or shutil.which("7zz") or r"C:\Program Files\7-Zip\7z.exe"
    with subprocess.Popen([exe, "x", "-so", str(archive), trace + ".csv"],
                          stdout=subprocess.PIPE) as proc:
        yield proc.stdout
        if proc.wait():
            raise RuntimeError("7-Zip failed: " + trace)

def scores(trace, entries):
    with csv_stream(trace, entries) as f:
        df = pd.read_csv(f, usecols=lambda c: c == "t" or c in IDLE)
    idle = df.reindex(columns=IDLE)
    per_second = idle.where((idle >= 0) & (idle <= 100)).groupby(df.t).mean()
    bins = per_second.groupby(per_second.index // 5).mean()
    bins = bins[bins.count(axis=1) >= 2]
    grid = list(map(int, bins.index))
    a = (100 - bins.min(axis=1)).tolist()
    b = []
    for i, x in enumerate(a):
        gap = 5 * (grid[i] - grid[i-1]) if i else 0
        if not i or gap > 60:
            b.append(x)
        else:
            beta = 2 ** (-gap / 20)
            b.append(beta * b[-1] + (1-beta) * x)
    return grid, rank2(a), rank2(b)

def root_and_extended(records):
    def grid_id(value):
        return int(float(value)) // 5
    ordered = sorted(records, key=lambda e: float(e["root_cause_start"]))
    return [[(grid_id(e["root_cause_start"]), grid_id(e[key] or e["root_cause_end"]))
             for e in ordered] for key in ("root_cause_end", "extended_effect_end")]

def legal(grid, physical):
    if any(not grid[0] <= l <= h <= grid[-1] for l, h in physical):
        return False
    rows = [project(grid, l, h) for l, h in physical]
    return (None not in rows and all(j[1]+1 < k[0] for j,k in zip(rows,rows[1:]))
            and 0 < sum(h-l+1 for l,h in rows) < len(grid))

def audit(trace, records, entries):
    grid, a, b = scores(trace, entries)
    core, extended = root_and_extended(records)
    if not any(e["extended_effect_end"] for e in records):
        return {"trace": trace, "status": "no_recorded_extension"}
    if not legal(grid, core) or not legal(grid, extended):
        return {"trace": trace, "status": "ineligible_intervals"}
    p0 = [project(grid,*v) for v in core]
    p1 = [project(grid,*v) for v in extended]
    d0 = auc(a,p0) - auc(b,p0)
    d1 = auc(a,p1) - auc(b,p1)
    if not d0:
        return {"trace": trace, "status": "nominal_tie"}
    direction = 1 if d0 > 0 else -1
    weights = [direction*(x-y) for x,y in zip(a,b)]
    opts = end_options(grid,core,extended)
    low, path = minimum(weights,opts)
    choices = [{project(grid,*v):v for v in (c,e)} for c,e in zip(core,extended)]
    either_low, _ = minimum(weights, choices)
    r_loss = r_flip = ">16"
    for r in range(17):
        cost, _ = minimum(weights,band_options(grid,core,r))
        if cost <= 0 and r_loss == ">16":
            r_loss = r
        if cost < 0:
            r_flip = r
            break
    aa,bb = auc(a,path),auc(b,path)
    p = sum(y-x+1 for x,y in path)
    assert low == direction*2*p*(len(grid)-p)*(aa-bb)
    return {"trace":trace, "status":"eligible", "n":len(grid), "events":len(core),
            "root_A":float(auc(a,p0)), "root_B":float(auc(b,p0)),
            "extended_A":float(auc(a,p1)), "extended_B":float(auc(b,p1)),
            "root_delta":float(d0), "extended_delta":float(d1),
            "two_choice_min":either_low, "envelope_min":low,
            "outcome":"strict" if low>0 else "tie_only" if low==0 else "flip",
            "first_nonstrict":r_loss, "first_strict_flip":r_flip,
            "nominal_grid":core, "extended_grid":extended,
            "chosen_grid":[o[v] for o,v in zip(opts,path)], "chosen_rows":path,
            "witness_A":str(aa), "witness_B":str(bb), "witness_P":p}

if __name__ == "__main__":
    entries = repo_tree()
    with ZipFile(fetch("data/raw/ground_truth.zip",entries)) as z:
        with z.open("data/raw/ground_truth.csv") as f:
            labels = list(csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")))
    groups = groupby(sorted(labels,key=lambda x:x["trace_name"]),key=lambda x:x["trace_name"])
    rows = []
    for trace, events in groups:
        if int(trace.split("_")[0]) < 4:
            continue
        rows.append(audit(trace,list(events),entries))
        print(trace, rows[-1]["status"], flush=True)
    (ROOT/"confirmatory-witnesses.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")
    good = [r for r in rows if r["status"] == "eligible"]
    result = (len(rows), len(good), sum(r["outcome"]=="strict" for r in good),
              sum(r["outcome"]=="tie_only" for r in good), sum(r["outcome"]=="flip" for r in good),
              sum(r["root_delta"]*r["extended_delta"]<0 for r in good))
    print("raw, eligible, stable, tie-only, reversible, observed flips:", result)
    assert result == (23, 19, 12, 0, 7, 6)
