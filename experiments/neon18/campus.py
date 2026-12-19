"""Local-only, staged E2 training adapter. Never serialize histories or device keys."""
from collections import Counter, defaultdict
from pathlib import Path
import csv, hashlib, json, gzip
import torch
from .model import sensor18, take18
from .fit import Workshop18
from .routes import Routes18
from .planner import Director18

WEEKS = ["2016-10-17","2016-10-24","2016-10-31"]
BUILDINGS={"FENS":0,"FASS":1,"FMAN":2,"CP":4,"Rektörlük":5,"SUNUM":8,
           "Yurt":9,"Sport Center":10,"SGM":11}

def checked(path,digest):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        raise RuntimeError("Staged input digest mismatch for "+path.name)
    return path

def opportunities(span,lookup,reserved):
    # A gap terminates a span upstream. Never bridge two unobserved intervals.
    prev=None
    for i,(place,kind,start,end) in enumerate(span):
        if end-start<2 or kind in ("cafe","library","unknown","circulation"): continue
        b=lookup.get(place)
        if b is None:
            prev=None
            continue
        if prev is not None:
            a,j,leave=prev
            pair=tuple(sorted((a,b)))
            if a!=b and pair not in reserved:
                middle=span[j+1:i]
                seen=[(k,t-s) for _,k,s,t in middle if k in ("cafe","library") and t-s>=2]
                # Ambiguous or multiple supported reports do not fit the five-outcome channel.
                if len(seen)<=1 and not any(k=="unknown" for _,k,_,_ in middle):
                    label=0
                    if seen:
                        k,d=seen[0]
                        label=(1 if k=="cafe" else 3)+int(d>=4)
                    yield (a,b,leave,label)
        prev=(b,i,end)

def records(root,reserved):
    doc=json.loads((root/"extraction.json").read_text())
    places=checked(root/"places.csv",doc["place_sha256"])
    with places.open(encoding="utf-8-sig",newline="") as f:
        buildings=defaultdict(set)
        for r in csv.DictReader(f): buildings[r["place_id"]].add(r["building"])
    lookup={p:BUILDINGS.get(next(iter(b))) for p,b in buildings.items() if len(b)==1}
    data=defaultdict(list)
    for week_idx,week in enumerate(WEEKS):
        row=next(x for x in doc["counts"] if x["arm"]=="A" and x["week"]==week)
        source=checked(root/("A-"+week+"-days.jsonl.gz"),row["days_sha256"])
        with gzip.open(source) as f:
            for line in f:
                day=json.loads(line)
                for span in day["spans"]:
                    for a,b,t,y in opportunities(span,lookup,reserved):
                        daynum=7*week_idx+day["day"]
                        data[day["id"]].append((a,b,daynum*288+t,y))
    return data

def partition(data,limit=24):
    pop,style=[],[]
    users=[0,0]
    for key,trips in sorted(data.items()):
        trips.sort(key=lambda row:row[2])
        group=hashlib.sha256(("neon18/"+str(key)).encode()).digest()[0]%2
        if group==0:
            pop.extend([t] for t in trips)
            users[0]+=1
            continue
        past=[t for t in trips if t[2]<14*288]
        added=False
        for q in trips:
            if q[2]<14*288: continue
            hist=[r for r in past if set(r[:2])!=set(q[:2])]
            if not hist: continue
            assert all(h[2]<q[2] and set(h[:2])!=set(q[:2]) for h in hist)
            style.append(hist[-limit:]+[q])
            added=True
        users[1]+=int(added)
    if not style or not pop: raise ValueError("No eligible training split")
    return pop,style,users

def pack(lab,rows):
    # The outcome is a visible association category. There are no historical deadlines.
    # Use one common generous opportunity and no queue in all training contexts.
    length=max(map(len,rows))
    pad=(0,2,0,-1)
    raw=torch.tensor([[pad]*(length-len(row))+row for row in rows],device=lab.device)
    a,b,t,y=raw.unbind(-1)
    via=torch.tensor([6,7],device=lab.device).expand(*a.shape,2)
    stops=via.repeat_interleave(2,-1)
    walk=torch.cat([lab.cost[a,b,None],lab.cost[a[...,None],stops]+lab.cost[stops,b[...,None]]],-1)
    conf=torch.ones_like(a,dtype=torch.float)
    fields=dict(a=a,b=b,via=via,walk=walk,wait=torch.zeros_like(walk),hour=t.remainder(288)/12.,
                ok=torch.ones_like(walk,dtype=torch.bool),finish=walk+lab.dwell,
                slack=conf*40.,sensor=sensor18(conf,recorded=True),confidence=conf,y=y,
                age=(t[:,-1:]-t)/12.)
    h={k:v[:,:-1] for k,v in fields.items()}
    d={k:v[:,-1] for k,v in fields.items()}
    d["preferred"]=d["finish"].amax(1)
    d["partner"]=torch.full_like(d["a"],-1)
    return h,d

class Campus18:
    def __init__(self,lab,root=Path("output/e2")):
        data=records(root,lab.reserved)
        pop,style,devices=partition(data)
        self.summary=dict(arm="A",weeks=WEEKS,devices=devices,queries=[len(pop),len(style)],
                        history_events=sum(len(r)-1 for r in style),
                        reports=[dict(Counter(row[-1][-1] for row in split)) for split in (pop,style)])
        self.groups=[pack(lab,split) for split in (pop,style)]

    def __call__(self,batch,seed,pop):
        h,d=self.groups[0 if pop else 1]
        device=d["a"].device
        ix=torch.randint(len(d["a"]),(batch,),device=device,
                         generator=torch.Generator(device=device).manual_seed(seed))
        return take18(h,ix),take18(d,ix)

def train(out=Path("output/scene-flow/neon18")):
    torch.set_num_threads(min(4,torch.get_num_threads()))
    roads=Routes18()
    lab=Workshop18(roads,"cuda" if torch.cuda.is_available() else "cpu")
    campus=Campus18(lab)
    print(campus.summary,flush=True)
    model,log=lab.fit(source=campus,seed=1819,env_steps=150,style_steps=260,batch=96,weights={"timing":0.})
    director=Director18(model,roads)
    h,_=campus(2,1899,False)
    z,_,count=director.codes(h)
    assert count.min()>0 and torch.isfinite(z).all()
    replay=director.swap(z[0],z[1],draw=18)
    assert all(row["feasible"] for row in replay.values())
    meta=dict(source="E2 reported associations",data=campus.summary,fit=log,routes=roads.digest,
              timing=0.,style=.65,kl=.002,invariance=.005)
    out.mkdir(parents=True,exist_ok=True)
    torch.save({"model":model.state_dict(),**meta},out/"local18.pt")
    (out/"fit-local18.json").write_text(json.dumps(meta,indent=2))
    print("Saved local model and aggregate fit log",log["seconds"],"seconds")

if __name__=="__main__": train()
