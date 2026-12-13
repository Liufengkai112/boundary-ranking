"""Derive compact detector-independent CPU inputs from the authenticated ZIPs."""
import argparse, csv, hashlib, io, json, os, shutil, subprocess, zipfile
from contextlib import contextmanager
from pathlib import Path
import numpy as np
import pandas as pd
from fetch import ROOT

IDLE = [f"node{i}_CPU_ALL_Idle%" for i in range(5,9)]

@contextmanager
def csv_source(cache, name):
    folder = cache / f"data/raw/app{name.split('_')[0]}"
    if (folder/(name+".zip")).exists():
        with zipfile.ZipFile(folder/(name+".zip")) as z, z.open(name+".csv") as f:
            yield f
    else:
        exe = shutil.which("7z") or shutil.which("7zz") or r"C:\Program Files\7-Zip\7z.exe"
        with subprocess.Popen([exe,"x","-so",str(folder/name/(name+".zip")),name+".csv"],stdout=subprocess.PIPE) as proc:
            yield proc.stdout
            if proc.wait():
                raise RuntimeError("7-Zip failed on "+name)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--cache", type=Path,default=ROOT/"cache")
    args=p.parse_args()
    names=sorted({r["trace_name"] for r in csv.DictReader((ROOT/"inputs/events.csv").open())})
    folder=ROOT/"inputs"/"cpu"
    folder.mkdir(exist_ok=True,parents=True)
    info=[]
    for name in names:
        with csv_source(args.cache,name) as f:
            df=pd.read_csv(f,usecols=lambda c:c=="t" or c in IDLE)
        actual=[c for c in IDLE if c in df]
        data=df.reindex(columns=IDLE)
        data=data.where((data>=0)&(data<=100))
        seconds=data.groupby(df.t).mean()
        bins=seconds.groupby(seconds.index//5).mean()
        rows=bins.loc[bins.count(axis=1)>=2]
        path=folder/(name+".npz")
        np.savez_compressed(path,grid=rows.index.to_numpy(dtype=np.int64),idle=rows.to_numpy(dtype=np.float64))
        info.append(dict(trace=name,raw_rows=len(df),unique_seconds=len(seconds),observed_bins=len(bins),
                         calendar_bins=int(bins.index[-1]-bins.index[0]+1),valid_bins=len(rows),raw_start=int(df.t.min()),
                         raw_end=int(df.t.max()),present_columns="|".join(actual),
                         valid_rows_sha256=hashlib.sha256(rows.index.to_numpy(dtype="<i8").tobytes()+rows.to_numpy(dtype="<f8").tobytes()).hexdigest()))
        print(name,len(rows),flush=True)
    pd.DataFrame(info).to_csv(ROOT/"inputs/coverage.csv",index=False)
if __name__=="__main__":
    main()

