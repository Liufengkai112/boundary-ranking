"""Exactly compare fixed scores under shared event intervals."""
import csv, hashlib, json, math, random, time
from collections import defaultdict, deque
from fractions import Fraction
from itertools import accumulate
from pathlib import Path
from statistics import median

import numpy as np
from rank_audit import auc, band_options, end_options, minimum, project, rank2

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"results"

def write_csv(path, records):
    if not records:
        path.write_text("",encoding="utf-8")
        return
    fields=list(dict.fromkeys(key for row in records for key in row))
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(records)

def signals(trace):
    with np.load(ROOT/"inputs/cpu"/(trace+".npz")) as data:
        grid=data["grid"].tolist()
        a=(100-np.nanmin(data["idle"],axis=1)).tolist()
    b,c=[],[]
    past=deque(maxlen=12)
    for i,x in enumerate(a):
        gap=5*(grid[i]-grid[i-1]) if i else 0
        if not i or gap>60:
            past.clear()
            smooth=x
        else:
            beta=2**(-gap/20)
            smooth=beta*b[-1]+(1-beta)*x
        b.append(smooth)
        c.append(abs(x-median(past)) if past else 0.)
        past.append(x)
    return grid,a,b,c

def windows(events):
    def g(e,k): return int(float(e[k] or e["root_cause_end"]))//5
    return [[(g(e,"root_cause_start"),g(e,k)) for e in events] for k in ("root_cause_end","extended_effect_end")]

def merged(wins):
    result=[]
    for a,b in sorted(w for w in wins if w is not None):
        if result and a<=result[-1][1]+1:
            result[-1]=(result[-1][0],max(b,result[-1][1]))
        else:
            result.append((a,b))
    return result

def eligibility(grid, wins):
    if not wins: return "no_events"
    if any(not grid[0]<=a<=b<=grid[-1] for a,b in wins):return "outside_span"
    rows=[project(grid,*w) for w in wins]
    if None in rows:return "empty_event"
    if any(x[1]+1>=y[0] for x,y in zip(rows,rows[1:])):return "no_background_between_events"
    if sum(b-a+1 for a,b in rows)==len(grid):return "no_background_class"
    return "ok"

def translations(grid,core,r):
    choices=[]
    for a,b in core:
        opts={}
        for d in range(-r,r+1):
            lo,hi=a+d,b+d
            if grid[0]<=lo<=hi<=grid[-1] and max(a,lo)<=min(b,hi):
                key=project(grid,lo,hi)
                if key:opts.setdefault(key,(lo,hi))
        choices.append(opts)
    return choices

def endpoints(grid,core,ext):
    return [{project(grid,*w):w for w in (c,e)} for c,e in zip(core,ext)]

def classify(lo):
    return "strict" if lo>0 else "tie_only" if lo==0 else "flip"

def weight_sum(prefix,path):
    return sum(prefix[b+1]-prefix[a] for a,b in path)

def physical_min(weights,opts):
    cost,path=minimum(weights,opts)
    return cost,path,[choices[w] for choices,w in zip(opts,path)]

def poscount(path):
    return sum(b-a+1 for a,b in path)

def valid(path,n):
    return (bool(path) and None not in path and all(x[1]+1<y[0] for x,y in zip(path,path[1:]))
            and 0<poscount(path)<n)

def baselines(weights,opts,base,grid,core,token,r=None):
    prefix=[0,*accumulate(weights)]
    n=len(weights)
    locked=weight_sum(prefix,base)
    single=locked
    for i,choices in enumerate(opts):
        a,b=base[i]
        prior=base[i-1][1] if i else -2
        later=base[i+1][0] if i+1<len(base) else n+1
        for x,y in choices:
            if x>=prior+2 and y<=later-2 and y-x+1<n:
                single=min(single,locked-(prefix[b+1]-prefix[a])+prefix[y+1]-prefix[x])
    common=locked
    if r is not None:
        for shift in range(-r,r+1):
            for expand in (False,True):
                physical=[(a-shift,b+shift) if expand else (a+shift,b+shift) for a,b in core]
                if any(not(grid[0]<=x<=y<=grid[-1] and max(a,x)<=min(b,y)) for (x,y),(a,b) in zip(physical,core)):continue
                p=[project(grid,*v) for v in physical]
                if valid(p,n):common=min(common,weight_sum(prefix,p))
    rng=random.Random("20261123/"+token)
    arrays=[sorted(x) for x in opts]
    t=time.perf_counter()
    rejected=0
    hits=[]
    while len(hits)<1000:
        p=[rng.choice(arr) for arr in arrays]
        if valid(p,n):
            hits.append(weight_sum(prefix,p)<0)
        else:rejected+=1
    return dict(single_min=single,global_min=common if r is not None else "",random_flip_100=sum(hits[:100]),
                random_flip_1000=sum(hits),random_rejected=rejected,random_seconds=time.perf_counter()-t)

def sharp_bounds(ra,rb,opts):
    """Exact extrema by positive count on event-separated, fixed-start end envelopes."""
    assert all(max(b for a,b in x)+1 < min(a for a,b in y) for x,y in zip(opts,opts[1:]))
    n=len(ra)
    summaries=[]
    for weights,paired in [(ra,False),(rb,False),([a-b for a,b in zip(ra,rb)],True)]:
        prefix=[0,*accumulate(weights)]
        states={0:(0,0)}
        for alternatives in opts:
            next_states={}
            for a,b in alternatives:
                count=b-a+1
                extra=prefix[b+1]-prefix[a]
                for p,(lo,hi) in states.items():
                    key=p+count
                    old=next_states.get(key)
                    u,v=lo+extra,hi+extra
                    next_states[key]=(min(old[0],u),max(old[1],v)) if old else (u,v)
            states=next_states
        lows=[]; highs=[]
        for p,(lo,hi) in states.items():
            if not 0<p<n:continue
            corr=0 if paired else p*(p+1)
            lows.append(Fraction(lo-corr,2*p*(n-p)))
            highs.append(Fraction(hi-corr,2*p*(n-p)))
        summaries.extend((min(lows),max(highs)))
    return summaries

def work(trace,events,grid,a,b,tag,full,sinks):
    summary, curves, witnesses, baseline_rows=sinks
    n=len(grid)
    core,ext=windows(events)
    ra,rb=rank2(a),rank2(b)
    w0=[x-y for x,y in zip(ra,rb)]
    row=dict(trace=trace,app=int(trace.split("_")[0]),role="dev" if int(trace.split("_")[0])<=3 else "confirm",
             pair=tag,n=n,events=len(events),extended=sum(bool(e["extended_effect_end"]) for e in events))
    mask_hash=hashlib.sha256(np.asarray(grid,dtype="<i8").tobytes()).hexdigest()
    score_hash=hashlib.sha256(np.asarray([a,b],dtype="<f8").tobytes()).hexdigest()
    path0=[project(grid,*v) for v in core]
    for label,wins in [("root",core),("ext",ext)]:
        union=merged([project(grid,*v) for v in wins])
        p=poscount(union)
        row[label+"_check"]=eligibility(grid,wins)
        row[label+"_p"]=p
        if 0<p<n:
            aa,bb=auc(ra,union),auc(rb,union)
            row.update({label+"_a":float(aa),label+"_b":float(bb),label+"_delta":float(aa-bb),label+"_sign":(aa>bb)-(aa<bb)})
    orient=row.get("root_sign",0)
    issues=[]
    if not row["extended"]:issues.append("no_recorded_extension")
    for k in ("root","ext"):
        if row[k+"_check"]!="ok":issues.append(k+"_"+row[k+"_check"])
    if not orient:issues.append("nominal_tie_or_undefined")
    row["status"]="|".join(issues) or "eligible"
    summary.append(row)
    if issues:return
    w=[orient*v for v in w0]
    def record(family,r,side,opts,path,cost):
        aa,bb=auc(ra,path),auc(rb,path)
        p=poscount(path)
        assert cost==orient*2*p*(n-p)*(aa-bb)
        ww=[]
        for i,(ev,c,e,sub,obs) in enumerate(zip(events,core,ext,opts,path)):
            (l,u)=sub[obs]
            ww.append(dict(event=i+1,type=ev["anomaly_type"],source_start=ev["root_cause_start"],source_end=ev["root_cause_end"],
                source_ext=ev["extended_effect_end"],root_grid=c,extended_grid=e,chosen_grid=[l,u],chosen_rows=obs,
                delta_grid=[l-c[0],u-c[1]]))
        witnesses.append(dict(trace=trace,pair=tag,family=family,r=r,side=side,n=n,p=p,orient=orient,
            cost=cost,auc_a=str(aa),auc_b=str(bb),a_minus_b=float(aa-bb),grid_sha256=mask_hash,scores_sha256=score_hash,windows=ww))
    for family,fn in [("endpoints",endpoints),("envelope",end_options)]:
        start=time.perf_counter()
        opts=fn(grid,core,ext)
        built=time.perf_counter()
        low,path,_=physical_min(w,opts)
        neg,highpath=minimum([-x for x in w],opts)
        finished=time.perf_counter()
        row.update({family+"_min":low,family+"_max":-neg,family+"_result":classify(low),family+"_candidates":sum(map(len,opts)),
                    family+"_build_s":built-start,family+"_solve_s":finished-built})
        record(family,None,"min",opts,path,low)
        record(family,None,"max",opts,highpath,-neg)
    assert row["envelope_min"]<=row["endpoints_min"] and row["envelope_max"]>=row["endpoints_max"]
    assert row["root_sign"]*row["ext_sign"]>=0 or row["endpoints_min"]<0
    if not full:return
    result=baselines(w,opts,path0,grid,core,trace+"/end")
    baseline_rows.append(dict(trace=trace,family="envelope",r="",exact=classify(low),**result))
    vals=sharp_bounds(ra,rb,opts)
    for key,v in zip(["a_min","a_max","b_min","b_max","sharp_delta_min","sharp_delta_max"],vals):row[key]=float(v)
    row["marginal_cert"]=int(vals[0]>vals[3] or vals[2]>vals[1])
    assert (vals[4]*orient<0 if orient==1 else vals[5]*orient<0)==(low<0)
    k=math.ceil(.01*n)
    ia=set(sorted(range(n),key=lambda i:(-a[i],i))[:k])
    ib=set(sorted(range(n),key=lambda i:(-b[i],i))[:k])
    kw=[int(i in ia)-int(i in ib) for i in range(n)]
    row["k"]=k
    row["precision_k_root_count"]=weight_sum([0,*accumulate(kw)],path0)
    row["precision_k_min_count"]=minimum(kw,opts)[0]
    row["precision_k_max_count"]=-minimum([-v for v in kw],opts)[0]
    for family,fn in [("symmetric",band_options),("translate",translations)]:
        previous=None
        lost=flipped=False
        for r in range(17):
            start=time.perf_counter()
            opt=fn(grid,core,r)
            built=time.perf_counter()
            lo,ph,_=physical_min(w,opt)
            solved=time.perf_counter()
            assert previous is None or lo<=previous
            previous=lo
            curves.append(dict(trace=trace,app=row["app"],role=row["role"],family=family,r=r,min_cost=lo,result=classify(lo),
                n=n,events=len(core),candidates=sum(map(len,opt)),build_s=built-start,solve_s=solved-built))
            if (lo<=0 and not lost) or (lo<0 and not flipped) or r==16:
                record(family,r,"min",opt,ph,lo)
            if lo<=0 and not lost:
                row[family+"_first_nonstrict"]=r
                lost=True
            if family=="symmetric" and ((lo<0 and not flipped) or r==16):
                baseline_rows.append(dict(trace=trace,family=family,r=r,exact=classify(lo),**baselines(w,opt,path0,grid,core,trace+f"/sym/{r}",r)))
            if lo<0 and not flipped:
                row[family+"_first_flip"]=r
                flipped=True
        row.setdefault(family+"_first_nonstrict",">16")
        row.setdefault(family+"_first_flip",">16")

def main():
    OUT.mkdir(exist_ok=True)
    grouped=defaultdict(list)
    with (ROOT/"inputs/events.csv").open(encoding="utf-8") as f:
        for e in csv.DictReader(f):grouped[e["trace_name"]].append(e)
    sinks=([],[],[],[])
    for trace in sorted(grouped,key=lambda k:(int(k.split("_")[0]),k)):
        ev=sorted(grouped[trace],key=lambda e:float(e["root_cause_start"]))
        grid,a,b,c=signals(trace)
        for tag,events,second in [("AB",ev,b),("AC",ev,c),("AB_known",[e for e in ev if e["anomaly_type"]!="unknown"],b)]:
            work(trace,events,grid,a,second,tag,tag=="AB",sinks)
        print(trace,sinks[0][-3]["status"],flush=True)
    for key,rows in zip(["traces","radii","witnesses","baselines"],sinks):
        if key=="witnesses":
            with (OUT/"witnesses.jsonl").open("w",encoding="utf-8") as f:
                for row in rows:f.write(json.dumps(row,separators=(",",":"))+"\n")
        else:write_csv(OUT/(key+".csv"),rows)
if __name__=="__main__":
    main()

