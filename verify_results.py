"""Independently re-score exported witnesses using direct positive/negative comparisons."""
import csv,hashlib,json
from bisect import bisect_left,bisect_right
from collections import Counter
from fractions import Fraction
from itertools import product
from random import Random
import numpy as np
from audit import ROOT,OUT,signals,sharp_bounds
from rank_audit import rank2, minimum, project, band_options, auc, end_options

def pair_auc(scores,mask):
    positives=np.asarray(scores)[mask]
    negatives=np.sort(np.asarray(scores)[~mask])
    credit=sum(map(int,np.searchsorted(negatives,positives,side="left")+np.searchsorted(negatives,positives,side="right")))
    return Fraction(credit,2*len(positives)*len(negatives))

def examples():
    rng=Random(137)
    grid=[0,1,4,6,7,8,11,12,13]
    checks=0
    for j in range(50):
        a=[rng.randrange(5) for _ in grid]; b=[rng.randrange(5) for _ in grid]
        ra,rb=rank2(a),rank2(b)
        assert rank2([x**3+1 for x in a])==ra
        base=[(1,1),(8,11)];end=[(1,6),(8,13)]
        opts=end_options(grid,base,end)
        brute=[]
        for u,v in product(range(1,7),range(11,14)):
            mask=np.array([1<=t<=u or 8<=t<=v for t in grid])
            aa,bb=pair_auc(a,mask),pair_auc(b,mask)
            brute.append([aa,bb,aa-bb])
        truth=[]
        for col in zip(*brute):truth.extend([min(col),max(col)])
        assert truth==sharp_bounds(ra,rb,opts)
        for r in range(3):
            opts=band_options(grid,base,r)
            paths=[]
            # Generate physical endpoint tuples manually, independently project via masks.
            for l,h,L,H in product(range(1-r,2+r),range(1-r,2+r),range(8-r,9+r),range(11-r,12+r)):
                if not (0<=l<=1<=h and L<=H<=13 and max(L,8)<=min(H,11)):continue
                x=[i for i,t in enumerate(grid) if l<=t<=h];y=[i for i,t in enumerate(grid) if L<=t<=H]
                if not x or not y or x[-1]+1>=y[0]:continue
                mask=np.array([i in x+y for i in range(len(grid))])
                p=sum(mask).item()
                paths.append(2*p*(len(grid)-p)*(pair_auc(a,mask)-pair_auc(b,mask)))
            w=[x-y for x,y in zip(ra,rb)]
            assert minimum(w,opts)[0]==min(paths)
            assert minimum([-x for x in w],opts)[0]==-max(paths)
            checks+=1
    # Independent AUROC bounds may overlap at a strictly stable paired ranking.
    a,b=rank2([0,0,0,0,1]),rank2([1,0,0,0,1])
    opts=band_options(list(range(5)),[(2,3)],1)[0]
    assert min(auc(a,[p]) for p in opts)==Fraction(1,4)
    assert max(auc(b,[p]) for p in opts)==Fraction(7,12)
    assert min(auc(a,[p])-auc(b,[p]) for p in opts)==Fraction(1,8)
    return checks

def main():
    test_cases=examples()
    cache={}; totals=Counter()
    for line in (OUT/"witnesses.jsonl").read_text().splitlines():
        q=json.loads(line)
        key=(q["trace"],q["pair"])
        if key not in cache:
            g,a,b,c=signals(key[0])
            cache[key]=g,a,(c if key[1]=="AC" else b)
        grid,a,b=cache[key]
        assert hashlib.sha256(np.asarray(grid,dtype="<i8").tobytes()).hexdigest()==q["grid_sha256"]
        assert hashlib.sha256(np.asarray([a,b],dtype="<f8").tobytes()).hexdigest()==q["scores_sha256"]
        mask=np.zeros(len(grid),dtype=bool)
        prev=-2
        for ev in q["windows"]:
            l,h=ev["chosen_grid"]
            x,y=ev["root_grid"]
            u,v=bisect_left(grid,l),bisect_right(grid,h)-1
            assert [u,v]==ev["chosen_rows"] and prev+1<u<=v
            assert grid[0]<=l<=h<=grid[-1]
            if q["family"] in ("envelope","endpoints"):
                assert l==x and y<=h<=ev["extended_grid"][1]
                if q["family"]=="endpoints":assert h in [y,ev["extended_grid"][1]]
            else:
                assert max(abs(l-x),abs(h-y))<=q["r"] and max(l,x)<=min(h,y)
                if q["family"]=="translate":assert h-l==y-x
            mask[u:v+1]=True
            prev=v
        aa,bb=pair_auc(a,mask),pair_auc(b,mask)
        assert aa==Fraction(q["auc_a"]) and bb==Fraction(q["auc_b"])
        assert q["p"]==int(mask.sum()) and q["n"]==len(grid)
        assert q["cost"]==q["orient"]*2*q["p"]*(q["n"]-q["p"])*(aa-bb)
        totals[q["family"]]+=1
    tr=list(csv.DictReader((OUT/"traces.csv").open()))
    pilot=next(r for r in tr if r["trace"]=="1_4_1000000_80" and r["pair"]=="AB")
    assert [int(pilot[k]) for k in ["n","root_p","ext_p","envelope_min","symmetric_first_flip"]]==[8648,1046,1115,-251732,1]
    for key,want in {"root_a":.997173,"root_b":.996928,"ext_a":.982912,"ext_b":.997898}.items():assert abs(float(pilot[key])-want)<.00000051
    curves=list(csv.DictReader((OUT/"radii.csv").open()))
    pcurve=[v for v in curves if v["trace"]==pilot["trace"] and v["family"]=="symmetric" and v["r"]=="1"][0]
    assert int(pcurve["min_cost"])==-26901
    for r in tr:
        if r["status"]!="eligible" or r["pair"]!="AB":continue
        s=[int(k["min_cost"]) for k in curves if k["trace"]==r["trace"] and k["family"]=="symmetric"]
        t=[int(k["min_cost"]) for k in curves if k["trace"]==r["trace"] and k["family"]=="translate"]
        assert len(s)==len(t)==17 and all(a<=b for a,b in zip(s,t))
    nabrows={r["series"]:r for r in csv.DictReader((OUT/"nab.csv").open())}
    nabchecks=0
    for q in json.loads((OUT/"nab_witnesses.json").read_text()):
        row=nabrows[q["series"]]
        with np.load(ROOT/"inputs/nab"/(row["key"]+".npz")) as d:
            mask=np.zeros(len(d["a"]),dtype=bool)
            for x,y in q["windows"]:mask[x:y+1]=True
            assert pair_auc(d["a"],mask)==Fraction(q["auc_a"]) and pair_auc(d["b"],mask)==Fraction(q["auc_b"])
            nabchecks+=1
    print(json.dumps(dict(gapped_cases=test_cases,sharp_bound_cases=50,exathlon_witnesses=dict(totals),nab_witnesses=nabchecks,pilot="matched"),indent=2))

if __name__=="__main__":main()

