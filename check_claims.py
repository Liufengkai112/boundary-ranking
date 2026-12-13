"""Validate the published counts and the two printed per-trace tables."""
import csv
import json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def rows(name):
    with (ROOT/"results"/name).open(encoding="utf-8",newline="") as f:
        return list(csv.DictReader(f))
def table_numbers(s):
    return [line.strip().strip("|").split("|") for line in s.splitlines()[2:]]
def agree(printed,value):
    assert abs(float(printed.strip().replace("−","-"))-float(value)) <= .00000050001,(printed,value)
def main():
    all_rows=rows("traces.csv")
    confirm=[r for r in all_rows if r["role"]=="confirm" and r["pair"]=="AB"]
    chosen={r["trace"]:r for r in confirm if r["status"]=="eligible"}
    assert (len(confirm),sum(int(r["extended"])>0 for r in confirm),len(chosen))==(23,20,19)
    assert Counter(r["envelope_result"] for r in chosen.values())=={"strict":12,"flip":7}
    actual={k for k,r in chosen.items() if int(r["root_sign"])*int(r["ext_sign"])<0}
    assert len(actual)==6
    assert len([r for r in chosen.values() if r["endpoints_result"]=="flip"])==6
    text=json.loads((ROOT/"paper-content.json").read_text(encoding="utf-8"))
    seen=set()
    for trace,*v in table_numbers(text["appendix"][2]):
        trace=trace.strip(); r=chosen[trace]; seen.add(trace)
        for a,k in zip(v[:4],["root_delta","ext_delta","sharp_delta_min","sharp_delta_max"]):
            agree(a,r[k])
        assert [x.strip() for x in v[4:]]==[r["symmetric_first_flip"],r["translate_first_flip"]]
    assert seen==set(chosen)
    seen=set()
    for trace,*v in table_numbers(text["blocks"][24]):
        trace=trace.strip();r=chosen[trace];seen.add(trace)
        for a,k in zip(v,["root_a","root_b","ext_a","ext_b","root_delta","ext_delta"]):agree(a,r[k])
    assert seen==actual
    pate=rows("pate.csv")
    assert len(pate)==len({r["trace"] for r in pate})==34
    p={r["trace"] for r in pate if r["trace"] in chosen and float(r["root_delta"])*float(r["ext_delta"])<0}
    assert (len(p),len(p&actual),len(p-actual),len(actual-p))==(5,4,1,2)
    case="5_5_1000000_91"
    assert p-actual=={case}
    q=next(x for x in map(json.loads,(ROOT/"results/witnesses.jsonl").read_text().splitlines())
           if (x["trace"],x["pair"],x["family"],x["side"])==(case,"AB","envelope","min"))
    assert (q["p"],q["n"],q["cost"],[x["delta_grid"] for x in q["windows"]])==(13,8647,-24566,[[0,0],[0,10],[0,0]])
    assert round(q["a_minus_b"],5)==.10943
    nab=[r for r in rows("nab.csv") if r["status"]=="eligible"]
    assert len(nab)==21 and sum(r["first_flip"]!=">16" for r in nab)==7
    base=[r for r in rows("baselines.csv") if r["trace"] in chosen]
    first=[r for r in base if r["family"]=="symmetric" and r["r"]==chosen[r["trace"]]["symmetric_first_flip"]]
    assert (len(first),sum(int(r["single_min"])<0 for r in first),sum(int(r["global_min"])<0 for r in first),
            sum(int(r["random_flip_100"])>0 for r in first),sum(int(r["random_flip_1000"])>0 for r in first))==(11,6,3,7,8)
    print(json.dumps({"confirm":len(confirm),"eligible":len(chosen),"strict":12,"reversible":7,"actual_AUROC":len(actual),
        "actual_PATE":len(p),"both":len(p&actual),"PATE_only":sorted(p-actual),"AUROC_only":sorted(actual-p),
        "case_witness_delta":q["a_minus_b"],"NAB_reversible":7,"NAB_eligible":len(nab)},indent=2))
if __name__=="__main__":main()
