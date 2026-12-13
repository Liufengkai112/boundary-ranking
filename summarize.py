"""Tabulate prespecified finite-cohort contrasts and application-level sensitivity."""
from pathlib import Path
import numpy as np
import pandas as pd
from audit import ROOT, OUT

def counts(frame):
    result=dict(n=len(frame),strict=(frame.envelope_result=="strict").sum(),tie=(frame.envelope_result=="tie_only").sum(),
                flip=(frame.envelope_result=="flip").sum(),actual=(frame.root_sign*frame.ext_sign<0).sum(),
                mixed=(frame.endpoints_result=="flip").sum())
    return {k:int(v) for k,v in result.items()}

def main():
    t=pd.read_csv(OUT/"traces.csv"); base=t[t.pair=="AB"]; confirm=base[base.role=="confirm"]; m=confirm[confirm.status=="eligible"]
    print("screening",confirm.status.value_counts().to_dict())
    print("all convention flips",confirm[confirm.root_sign*confirm.ext_sign<0][["trace","status","root_delta","ext_delta"]].to_string(index=False))
    print("main",counts(m),"dev",counts(base.query("role=='dev' and status=='eligible'")))
    print("traces",m[["trace","root_delta","ext_delta","envelope_result","sharp_delta_min","sharp_delta_max","symmetric_first_flip","translate_first_flip"]].to_string(index=False))
    groups=[]
    def add(label,group):groups.append(dict(group=label,**counts(group)))
    for a,g in m.groupby("app"):
        add("app_"+str(a),g); add("leave_out_"+str(a),m[m.app!=a])
    for a in [4,5,6,7,8,9,10]:
        if not (m.app==a).any():add("app_"+str(a),m.iloc[0:0]);add("leave_out_"+str(a),m)
    add("near",m[m.root_delta.abs()<.005]);add("larger",m[m.root_delta.abs()>=.005])
    add("B_nominal",m[m.root_sign<0]);add("A_nominal",m[m.root_sign>0])
    ev=pd.read_csv(ROOT/"inputs/events.csv");lengths=ev.extended_effect_end-ev.root_cause_end
    longest=lengths[ev.trace_name.isin(m.trace)].max()
    dropped=ev.loc[ev.trace_name.isin(m.trace)&(lengths==longest),"trace_name"].unique()
    add("omit_longest_"+"__".join(dropped),m[~m.trace.isin(dropped)])
    for tag in ["AB_known","AC"]:add(tag,t[(t.pair==tag)&(t.role=="confirm")&(t.status=="eligible")])
    pd.DataFrame(groups).to_csv(OUT/"groups.csv",index=False)
    print(pd.DataFrame(groups).to_string(index=False))
    print("longest eligible",longest,"marginal certs",m.marginal_cert.sum())
    k0=np.sign(m.precision_k_root_count)
    print("K nominal, strictly flips, ties",k0.value_counts().to_dict(),sum(((k0>0)&(m.precision_k_min_count<0))|((k0<0)&(m.precision_k_max_count>0))),sum((k0!=0)&(((k0>0)&(m.precision_k_min_count==0))|((k0<0)&(m.precision_k_max_count==0)))))
    rad=pd.read_csv(OUT/"radii.csv").query("role=='confirm'")
    print(rad[rad.r.isin([0,1,2,4,8,16])].groupby(["family","r","result"]).size().to_string())
    bl=pd.read_csv(OUT/"baselines.csv");bl=bl[bl.trace.isin(m.trace)].copy()
    first=m.set_index("trace").symmetric_first_flip
    for k,g in [("envelope",bl[bl.family=="envelope"]),("first",bl[(bl.family=="symmetric")&(bl.r.astype("Int64").astype(str)==bl.trace.map(first).astype(str))]),("r16",bl[(bl.family=="symmetric")&(bl.r==16)])]:
        rev=g[g.exact=="flip"]
        print(k,len(g),len(rev),"single",sum(rev.single_min<0),"global",sum(rev.global_min<0),"rand100",sum(rev.random_flip_100>0),"rand1000",sum(rev.random_flip_1000>0),"reject",g.random_rejected.sum())
    print("envelope runtime", m.envelope_candidates.max(),m.envelope_solve_s.median(),m.envelope_solve_s.max())
    print("r16 runtime",rad[rad.r==16].groupby("family")[["candidates","build_s","solve_s"]].agg(["max","median"]).to_string())
    print("effect scale medians",m.root_delta.abs().median(),m.ext_delta.abs().median(),"long extension",longest)
    print("eligible total",len(m),"full union descriptive strict",sum(confirm.root_sign*confirm.ext_sign<0))
if __name__=="__main__":main()

