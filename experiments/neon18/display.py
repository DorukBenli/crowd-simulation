"""One paired example. The two rows share task content, cost field and noise."""
from pathlib import Path
import json
import matplotlib.pyplot as plt
import numpy as np
if globals().get('__package__'):
    from .model import LABELS18

def display18(roads,runs,title="Reference edit",filename=None):
    before,after=runs["A"],runs["A edited"]
    if not before["feasible"]:
        print("Cannot execute •",before["reason"])
        return
    assert before["task"]==after["task"] and before["ok"]==after["ok"]
    task=before["task"]
    colors=["#186c98","#c45521"]
    ink,muted="#182f40","#566976"
    fig=plt.figure(figsize=(12.8,6.4),facecolor="white")
    gs=fig.add_gridspec(2,2,width_ratios=[1.06,1],height_ratios=[1.3,1],left=.055,right=.97,
                        bottom=.13,top=.77,wspace=.25,hspace=.67)
    ax=fig.add_subplot(gs[:,0])
    bars=fig.add_subplot(gs[0,1])
    clock=fig.add_subplot(gs[1,1])
    fig.text(.045,.93,title,weight="bold",fontsize=17,color=ink)
    fig.text(.045,.868,"  ·  ".join([" → ".join(task["anchors"]),f"{task['budget']:g} min limit",
                   f"{task['hour']:g} h start",f"strength {before['gamma']:g}",
                   "highest probability" if task['mode']=='mode' else f"shared draw {task['draw']}"]),
                   color=muted,fontsize=11)
    focus=set(task["anchors"]+task["sites"])
    for (a,b),paths in roads.banks.items():
        if a<b and {a,b}<=focus:
            for line in paths: ax.plot(*line.T,color="#dfe6e9",lw=1,zorder=0)
    labels={"04":"FENS","05P":"FASS proxy","07":"Library","10":"Café","03":"FMAN",
            "06":"Art studios","02":"CP","01":"Admin"}
    x=np.arange(5)
    for i,row in enumerate([before,after]):
        t,px,py,_=np.array(row["trace"]).T
        ax.plot(px,py,color=colors[i],lw=4-i*1.3,alpha=.93,ls="--" if i else "-",zorder=i+1)
        bars.bar(x+(i-.5)*.35,row["prob"],width=.34,color=colors[i])
        for ev in row["events"]:
            if ev["departure"]>ev["arrival"]:
                clock.barh(1-i,ev["departure"]-ev["arrival"],left=ev["arrival"],height=.31,
                           color=colors[i],alpha=.27)
        moving=np.hypot(np.diff(px),np.diff(py))>0
        for t0,t1 in zip(t[:-1][moving],t[1:][moving]):
            clock.plot([t0,t1],[1-i]*2,c=colors[i],lw=5,solid_capstyle="butt")
        clock.scatter([t[-1]],[1-i],s=25,color=colors[i])
        fig.text(.045+i*.465,.045,["A before","A edited"][i]+f"   /   {row['label']}   /   {t[-1]:.2f} min",
                 weight="bold",color=colors[i],fontsize=11)
    for key in sorted(focus):
        point=roads.xy[key]
        ax.scatter(*point,color=ink,s=33,zorder=5,edgecolor="white")
        ax.annotate(labels.get(key,key),point,xytext=(0,9),textcoords="offset points",ha="center",
                    color=ink,weight="bold",fontsize=9,bbox=dict(fc="white",ec="none",alpha=.83,pad=1))
    ax.set_aspect("equal",adjustable="datalim")
    ax.margins(.19)
    ax.set_axis_off()
    for axis,label in [(ax,"Campus routes  /  top view"),(bars,"Choice probability"),
                       (clock,"Minutes  /  shaded intervals are stops or waits")]:
        axis.set_title(label,loc="left",fontsize=11,color=ink,weight="bold",pad=12)
    for axis in [bars,clock]:
        axis.set_axisbelow(True)
        axis.spines[:].set_visible(False)
        axis.tick_params(length=0,pad=6,labelcolor=muted,labelsize=9)
    bars.set_xticks(x,LABELS18)
    bars.set_ylim(0,1)
    bars.set_yticks([0,.5,1],["0%","50%","100%"])
    bars.grid(axis="y",color="#e5ebee")
    for i,ok in enumerate(before["ok"]):
        if not ok: bars.text(i,.08,"blocked",ha="center",fontsize=8,color=muted)
    clock.set_yticks([1,0],["Before","Edited"])
    clock.set_ylim(-.5,1.5)
    clock.set_xlim(0,task["budget"]*1.025)
    clock.axvline(task["budget"],ls=":",color=ink)
    clock.grid(axis="x",color="#e5ebee")
    if filename: fig.savefig(filename,dpi=155)
    if not filename: plt.show()
    plt.close(fig)

def export18(runs,filename="neon-replay18.json",source="simulated"):
    package=dict(version=1,source=source,columns=["minutes","x","y","z"],runs=runs)
    Path(filename).write_text(json.dumps(package,ensure_ascii=False,allow_nan=False),encoding="utf8")
    for key,row in runs.items():
        print(f"{key:10} {row['label']:15} {row['finish']:6.2f} min" if row["feasible"]
              else f"{key:10} {row['reason']}")
    print("Replay file",str(filename))
