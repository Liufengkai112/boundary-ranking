"""Print and rescore one saved common-label witness from compact input observations."""
import argparse,json
from fractions import Fraction
import numpy as np
from audit import OUT,signals
from verify_results import pair_auc

p=argparse.ArgumentParser()
p.add_argument("--trace",default="1_4_1000000_80")
p.add_argument("--family",choices=["envelope","endpoints","symmetric","translate"],default="symmetric")
p.add_argument("--radius",type=int,default=1)
args=p.parse_args()
matches=(json.loads(s) for s in (OUT/"witnesses.jsonl").read_text().splitlines())
q=next((x for x in matches if x["trace"]==args.trace and x["pair"]=="AB" and x["family"]==args.family
        and x["side"]=="min" and (x["r"] is None or x["r"]==args.radius)),None)
if q is None:p.error("No saved witness for this combination. See results/traces.csv and results/witnesses.jsonl.")
grid,a,b,_=signals(args.trace)
g=np.array(grid)
print("trace",args.trace,"family",args.family,"radius",q["r"])
for event in q["windows"]:
    print("event",event["event"],"root",event["root_grid"],"chosen",event["chosen_grid"],"shift",event["delta_grid"])
for k in ["root_grid","chosen_grid"]:
    mask=np.zeros(len(g),dtype=bool)
    for e in q["windows"]:
        l,h=e[k]
        mask|=(g>=l)&(g<=h)
    aa,bb=pair_auc(a,mask),pair_auc(b,mask)
    print(k,"P",mask.sum(),"A",round(float(aa),8),"B",round(float(bb),8),"A-B",round(float(aa-bb),8))
    if k=="chosen_grid":assert aa==Fraction(q["auc_a"]) and bb==Fraction(q["auc_b"])

