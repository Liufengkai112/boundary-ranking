"""External archival check on all real* NAB folders with strictly regular observations."""
import argparse, csv, hashlib, io, json, zipfile
from bisect import bisect_left,bisect_right
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen
import numpy as np
from audit import ROOT, OUT, write_csv, valid, classify
from rank_audit import rank2, auc, minimum, band_options

REV="ea702d75cc2258d9d7dd35ca8e5e2539d71f3140"
ARCHIVE_SHA="5b6aa09704d0cc844c07c881ca2b0eafd47a9f2f3c439e85f928ad50eae5d89d"
MODELS=("windowedGaussian","numenta")

def extract(path):
    if not path.exists():
        path.parent.mkdir(exist_ok=True,parents=True)
        with urlopen(f"https://codeload.github.com/numenta/NAB/zip/{REV}",timeout=120) as src:
            path.write_bytes(src.read())
    assert hashlib.sha256(path.read_bytes()).hexdigest()==ARCHIVE_SHA
    folder=ROOT/"inputs/nab"
    folder.mkdir(parents=True,exist_ok=True)
    rows=[]
    with zipfile.ZipFile(path) as z:
        prefix=f"NAB-{REV}/"
        allpaths=set(z.namelist())
        def read_csv(key):
            with z.open(prefix+key) as f:return list(csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")))
        labels=json.loads(z.read(prefix+"labels/combined_windows.json"))
        for key,wins in sorted(labels.items()):
            if not key.startswith("real"):continue
            cat,file=key.split("/")
            row=dict(series=key,status="eligible",events=len(wins))
            rows.append(row)
            if not wins:
                row["status"]="no_windows"
                continue
            raw=read_csv("data/"+key)
            t=[datetime.fromisoformat(x["timestamp"]) for x in raw]
            row["n"]=len(t)
            diffs={(u-v).total_seconds() for v,u in zip(t,t[1:])}
            if len(diffs)!=1 or min(diffs)<=0:
                row["status"]="irregular_or_nonincreasing"
                continue
            row["step_s"]=diffs.pop()
            scores=[]
            for model in MODELS:
                fn=f"results/{model}/{cat}/{model}_{file}"
                if prefix+fn not in allpaths:
                    row["status"]="unavailable_scores"
                    break
                scored=read_csv(fn)
                if len(scored)!=len(raw) or any(datetime.fromisoformat(x["timestamp"])!=v or not np.isclose(float(x["value"]),float(y["value"]),rtol=1e-12,atol=1e-12) for x,y,v in zip(scored,raw,t)):
                    row["status"]="alignment_difference"
                    break
                vals=np.array([float(x["anomaly_score"]) for x in scored])
                if not np.isfinite(vals).all():row["status"]="nonfinite";break
                scores.append(vals)
            if row["status"]!="eligible":continue
            spans=[(bisect_left(t,datetime.fromisoformat(a)),bisect_right(t,datetime.fromisoformat(b))-1) for a,b in wins]
            if any(a>b for a,b in spans) or not valid(spans,len(t)):
                row["status"]="invalid_windows"
                continue
            code=cat+"__"+file[:-4]
            row["key"]=code
            np.savez_compressed(folder/(code+".npz"),a=scores[0],b=scores[1],spans=spans)
    write_csv(ROOT/"inputs/nab_manifest.csv",rows)

def evaluate():
    OUT.mkdir(exist_ok=True)
    rows=[]; witnesses=[]
    for info in csv.DictReader((ROOT/"inputs/nab_manifest.csv").open(encoding="utf-8")):
        row=dict(info)
        rows.append(row)
        if row["status"]!="eligible":continue
        with np.load(ROOT/"inputs/nab"/(info["key"]+".npz")) as d:
            ra,rb=rank2(d["a"].tolist()),rank2(d["b"].tolist())
            base=list(map(tuple,d["spans"].tolist()))
        grid=list(range(len(ra)))
        delta=auc(ra,base)-auc(rb,base)
        row["root_delta"]=float(delta)
        orient=(delta>0)-(delta<0)
        if not orient:
            row["status"]="nominal_tie"
            continue
        w=[orient*(a-b) for a,b in zip(ra,rb)]
        row["first_nonstrict"]=row["first_flip"]=">16"
        for r in range(17):
            opts=band_options(grid,base,r)
            lo,path=minimum(w,opts)
            row[f"r{r}"]=classify(lo)
            if lo<=0 and row["first_nonstrict"]==">16":row["first_nonstrict"]=r
            if lo<0 and row["first_flip"]==">16":
                row["first_flip"]=r
                witnesses.append(dict(series=info["series"],r=r,windows=path,nominal=base,auc_a=str(auc(ra,path)),auc_b=str(auc(rb,path))))
    write_csv(OUT/"nab.csv",rows)
    (OUT/"nab_witnesses.json").write_text(json.dumps(witnesses,indent=2),encoding="utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--extract",action="store_true")
    p.add_argument("--archive",type=Path,default=ROOT/"cache"/(REV+".zip"))
    args=p.parse_args()
    if args.extract:extract(args.archive)
    evaluate()

