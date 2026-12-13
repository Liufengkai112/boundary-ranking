from pathlib import Path
import csv
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager, ticker
from audit import ROOT, OUT, signals, windows
from rank_audit import rank2

FIG=ROOT/"figures"
FIG.mkdir(exist_ok=True)
for name in (r"C:\Windows\Fonts\msyh.ttc","/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
    if Path(name).exists():
        font_manager.fontManager.addfont(name)
        plt.rcParams["font.family"]=font_manager.FontProperties(fname=name).get_name()
        break
plt.rcParams.update({"axes.spines.top":False,"axes.spines.right":False,"axes.edgecolor":"#89948e",
                     "axes.labelcolor":"#273c38","text.color":"#233b35","font.size":9,
                     "axes.unicode_minus":False,"figure.dpi":150})
teal="#076f68"; rust="#af4a24"; gray="#5d7071"
def save(fig,name):
    fig.savefig(FIG/(name+".png"),dpi=190,bbox_inches="tight",pad_inches=.12)
    plt.close(fig)

def main():
    f,ax=plt.subplots(figsize=(6.4,2.12),layout="constrained")
    a=[0,0,0,1,1,0,0,0,0];b=[0,0,0,0,0,0,1,1,0]
    for i,(label,vals,color) in enumerate([("A 分数",a,teal),("B 分数",b,rust)]):
        for j,v in enumerate(vals):
            ax.text(j,4-i,str(v),ha="center",va="center",color=color if v else gray,weight="bold" if v else "normal")
    for y,(l,r) in enumerate([(5,7),(4,6),(3,5)]):
        ax.barh(y,r-l+1,left=l-.5,height=.56,color=[rust,"#93a4a2",teal][y],alpha=.9)
    ax.set(xlim=(-.5,8.5),ylim=(-.6,4.6),yticks=range(5),yticklabels=["翻转 [5,7]","平局 [4,6]","名义 [3,5]","B 分数","A 分数"],xticks=range(9),xlabel="观测格号")
    ax.tick_params(axis="both",length=0)
    ax.spines["left"].set_visible(False)
    save(f,"toy")
    trace="1_4_1000000_80"
    events=sorted((x for x in csv.DictReader((ROOT/"inputs/events.csv").open()) if x["trace_name"]==trace),key=lambda e:float(e["root_cause_start"]))
    core,ext=windows(events);end=core[2][1];limit=(ext[2][1]-end)*5
    grid,a,b,_=signals(trace)
    w=np.array(rank2(a))-np.array(rank2(b))
    x=(np.array(grid)-end)*5
    visible=(x>=-100)&(x<=max(90,limit+40))
    prefix=np.cumsum(w)
    f,(ax,bottom)=plt.subplots(2,1,figsize=(6.45,3),sharex=True,layout="constrained")
    for vals,label,color in [(a,"A 即时值",teal),(b,"B 平滑值",rust)]:
        ax.plot(x[visible],np.asarray(vals)[visible],label=label,c=color,lw=1.65)
    ax.set_ylabel("CPU 忙碌率 (%)")
    ax.legend(loc="upper right",frameon=False,ncols=2)
    bottom.plot(x[visible],((prefix-prefix[np.where(x==0)[0][0]])/1000)[visible],c="#385883",lw=1.7)
    bottom.set(xlabel="相对根因结束格的时间（秒）",ylabel="累计秩差（千）")
    for s in (ax,bottom):
        s.axvspan(0,limit,color="#f6e2c6",zorder=-1)
        s.axvline(0,c=gray,lw=1,ls="--")
        s.axvline(limit,c=rust,lw=1,ls=":")
    save(f,"pilot")
    tr=pd.read_csv(OUT/"traces.csv")
    main=tr.query("pair=='AB' and role=='confirm' and status=='eligible'")
    f,axs=plt.subplots(1,2,figsize=(6.65,3.2),layout="constrained",width_ratios=[1.2,1])
    colors=["#12615f","#d18b1b","#385995","#9e4426","#6b4779","#678d47"]
    for (app,d),color in zip(main.groupby("app"),colors):
        for s in axs:s.scatter(d.root_delta,d.ext_delta,label=f"应用 {app}",s=34,alpha=.84,edgecolors="white",lw=.65,color=color)
    for s in axs:
        s.axvline(0,c=gray,lw=.8)
        s.axhline(0,c=gray,lw=.8)
        s.set_xlabel("根因口径下 A−B")
        s.xaxis.set_major_locator(ticker.MaxNLocator(4))
        s.yaxis.set_major_locator(ticker.MaxNLocator(5))
    lim=max(np.abs(main[["root_delta","ext_delta"]]).max())*1.13
    axs[0].set(xlim=(-lim,lim),ylim=(-lim,lim),ylabel="延续口径下 A−B",title="全部合格确认轨迹")
    axs[1].set(xlim=(-.006,.006),ylim=(-.019,.019),title="原点附近放大")
    f.legend(*axs[0].get_legend_handles_labels(),loc="outside lower center",ncols=6,frameon=False,fontsize=7)
    save(f,"observed")
    rad=pd.read_csv(OUT/"radii.csv").query("role=='confirm'")
    f,ax=plt.subplots(figsize=(6.4,2.8),layout="constrained")
    for fam,label,color,marker in [("symmetric","两端各自移动",rust,"o"),("translate","固定时长平移",teal,"s")]:
        s=rad.loc[rad.family==fam].groupby("r").result.apply(lambda col:(col=="strict").mean())
        ax.step(s.index,100*s.values,where="post",lw=1.8,color=color,label=label)
        ax.scatter(s.index,100*s.values,c=color,s=14,marker=marker)
    ax.set(ylim=(-4,104),xlim=(-.2,16.3),xticks=range(0,17,2),yticks=[0,25,50,75,100],xlabel="每个边界允许的最大位移（5 秒格）",ylabel="仍严格领先的轨迹 (%)")
    ax.legend(frameon=False,loc="lower left");ax.grid(axis="y",alpha=.15)
    save(f,"radii")
if __name__=="__main__":main()

