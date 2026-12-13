"""Rebuild in an empty directory and compare every deterministic result field."""
import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROGRAMS = ("rank_audit.py", "verify_small.py", "fetch.py", "prepare.py", "audit.py",
            "nab.py", "summarize.py", "verify_results.py", "pate_run.py", "protocol.json")
TABLES = ("traces.csv", "radii.csv", "baselines.csv", "groups.csv", "nab.csv",
          "witnesses.jsonl", "nab_witnesses.json")

def hash_file(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()

def deterministic(path):
    if path.suffix == ".csv":
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        return [{k: v for k, v in r.items()
                 if not k.endswith(("_build_s", "_solve_s")) and k not in ("build_s", "solve_s", "random_seconds")}
                for r in rows]
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return json.loads(path.read_text(encoding="utf-8"))

def checked_count(expected, observed):
    x, y = deterministic(expected), deterministic(observed)
    if x != y:
        if len(x) == len(y):
            i = next(i for i, (a, b) in enumerate(zip(x,y)) if a != b)
            raise ValueError(f"{expected.name}: first different record {i+1}")
        raise ValueError(f"{expected.name}: {len(x)} reference / {len(y)} rebuilt")
    return len(y)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, help="New or empty directory; defaults to a fresh temporary folder.")
    parser.add_argument("--raw-cache", type=Path, help="Original Exathlon cache created by fetch.py.")
    parser.add_argument("--nab-archive", type=Path, help="Original NAB commit ZIP; used with --raw-cache.")
    parser.add_argument("--pate-python",type=Path,help="Separate Python 3.11 executable with PATE 0.1.1.")
    parser.add_argument("--jobs",type=int,default=4)
    args=parser.parse_args()
    if bool(args.raw_cache) != bool(args.nab_archive):
        parser.error("--raw-cache and --nab-archive are used together")
    dest = args.directory.resolve() if args.directory else Path(tempfile.mkdtemp(prefix="boundary-replay-"))
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        parser.error("Choose a new or empty --directory")
    logs = dest/"logs"
    logs.mkdir()
    for program in PROGRAMS:
        shutil.copy2(ROOT/program, dest/program)
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONUTF8="1")
    def run(script, *arguments, python=sys.executable):
        print(script, flush=True)
        with (logs/(Path(script).stem+".log")).open("w",encoding="utf-8") as log:
            subprocess.run([str(python),"-u",script,*map(str,arguments)],cwd=dest,env=env,
                           stdout=log,stderr=subprocess.STDOUT,check=True)
    report={"input_mode":"raw_archives" if args.raw_cache else "compact_inputs",
            "python":sys.version.split()[0],"comparison":{}}
    run("rank_audit.py")
    run("verify_small.py")
    if args.raw_cache:
        inputs=dest/"inputs"
        inputs.mkdir()
        raw=args.raw_cache.resolve()
        archive=args.nab_archive.resolve()
        manifest=json.loads((ROOT/"inputs/source_manifest.json").read_text(encoding="utf-8"))
        for e in manifest:
            if hash_file(raw/e["path"])!=e["sha256"]:
                raise ValueError("Source mismatch: "+e["path"])
        report["verified_exathlon_blobs"]=len(manifest)
        with zipfile.ZipFile(raw/"data/raw/ground_truth.zip") as z, z.open("data/raw/ground_truth.csv") as f:
            rec=list(csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")))
        with (inputs/"events.csv").open("w",encoding="utf-8",newline="") as f:
            wr=csv.DictWriter(f,fieldnames=rec[0])
            wr.writeheader()
            wr.writerows(rec)
        run("prepare.py","--cache",raw)
        run("nab.py","--extract","--archive",archive)
        for name in ("events.csv","coverage.csv","nab_manifest.csv"):
            report["comparison"]["inputs/"+name] = checked_count(ROOT/"inputs"/name,inputs/name)
        import numpy as np
        for name in ("cpu","nab"):
            originals=sorted(p.name for p in (ROOT/"inputs"/name).glob("*.npz"))
            rebuilt=sorted(p.name for p in (inputs/name).glob("*.npz"))
            assert rebuilt==originals
            for filename in rebuilt:
                with np.load(ROOT/"inputs"/name/filename) as a,np.load(inputs/name/filename) as b:
                    assert a.files==b.files and all(np.array_equal(a[k],b[k],equal_nan=True) for k in a.files),filename
            report["comparison"]["inputs/"+name]=len(rebuilt)
    else:
        shutil.copytree(ROOT/"inputs",dest/"inputs")
        run("nab.py")
    run("audit.py")
    run("summarize.py")
    run("verify_results.py")
    for name in TABLES:
        report["comparison"][name] = checked_count(ROOT/"results"/name,dest/"results"/name)
    if args.pate_python:
        interpreter=args.pate_python.resolve()
        run("pate_run.py","--jobs",args.jobs,python=interpreter)
        report["comparison"]["pate.csv"] = checked_count(ROOT/"results/pate.csv",dest/"results/pate.csv")
    report["small_masks_x_radii"]=1482
    assert "1482" in (logs/"verify_small.log").read_text()
    report["independent_checks"]=json.loads((logs/"verify_results.log").read_text(encoding="utf-8"))
    (dest/"replay-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print("PASS",dest,flush=True)

if __name__=="__main__":
    main()
