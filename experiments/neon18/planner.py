"""Style control and physically constrained decoding. All times are minutes."""
import numpy as np
import torch
if globals().get('__package__'):
    from .model import DWELL18, LABELS18

def blend18(left,right,amount):
    if not 0 <= amount <= 1:
        raise ValueError("Blend must be in [0,1]")
    return (1-amount)*left+amount*right

class Director18:
    def __init__(self,model,roads):
        self.model,self.roads = model,roads
        self.device = model.env.minutes.device
        if model.training: raise ValueError("Freeze the trained model before editing")

    @torch.no_grad()
    def codes(self,h):
        return self.model.encode(h)

    @torch.no_grad()
    def archetypes(self,weights):
        w = torch.as_tensor(weights,device=self.device,dtype=torch.float32)
        if w.shape!=(len(self.model.dictionary),) or not torch.isfinite(w).all() or w.min()<0 or w.sum()<=0:
            raise ValueError("Supply nonnegative finite weights with positive sum")
        return (w/w.sum())@self.model.atoms()

    @torch.no_grad()
    def plan(self,z,*,anchors=("04","05P"),budget=30.,leg=0,stays=None,deadlines=None,
             sites=("10","07"),wait=(0.,0.),hours=((0.,24.),(0.,24.)),hour=12.,
             closed=(),blocked=(),pressure=0.,route_seed=73,draw=18,mode="sample",gamma=1.):
        """Insert at most one optional stop on leg i. Deadlines refer to required arrivals."""
        r=self.roads
        anchors,sites=tuple(anchors),tuple(sites)
        n=len(anchors)
        if not 0<=leg<n-1 or len(sites)!=2 or len(set(sites))!=2 or len(wait)!=2 or len(hours)!=2:
            raise ValueError("Invalid required leg or amenities")
        stays=tuple(stays if stays is not None else [0.]*n)
        deadlines=tuple(deadlines if deadlines is not None else [budget]*n)
        if (len(stays)!=n or len(deadlines)!=n or not 0<=hour<24 or mode not in ("sample","mode")
            or not np.isfinite([*stays,*deadlines,*wait,hour,budget,pressure,*np.ravel(hours)]).all()
            or min(*wait,*stays,budget)<0 or not 0<=pressure<=1):
            raise ValueError("Check the task clock, stays, waits, pressure or selection method")
        z=torch.as_tensor(z,dtype=torch.float32,device=self.device)
        if z.shape!=(3,): raise ValueError("Use one 3-vector per assignment")
        closed=set(closed)
        blocked={frozenset(pair) for pair in blocked}
        common=dict(anchors=list(anchors),budget=budget,leg=leg,draw=draw,mode=mode,route_seed=route_seed,
                    pressure=pressure,wait=list(wait),hour=hour,sites=list(sites),hours=[list(x) for x in hours],
                    closed=sorted(closed),blocked=sorted(sorted(x) for x in blocked),
                    deadlines=list(deadlines),stays=list(stays))
        def failure(reason):
            return dict(feasible=False,reason=reason,task=common,trace=[],events=[],ok=[False]*5)
        if "05" in anchors: return failure("05 FASS disconnected on this mesh. Choose 05P explicitly.")
        if set(anchors+sites)-set(r.names): return failure("Missing route geometry")
        if closed.intersection(anchors): return failure("Required site is closed")
        if any(a==b for a,b in zip(anchors,anchors[1:])):
            raise ValueError("Use required stays for consecutive identical anchors")
        a,b=anchors[leg:leg+2]
        cfg=dict(seed=route_seed,pressure=pressure)

        def option(k):
            # Arrivals, departures and walk duration come from the very same flow polylines.
            site=sites[(k-1)//2] if k else None
            if site and site in (a,b): return None
            stops=[(x,i,0.,stays[i]) for i,x in enumerate(anchors)]
            if site: stops.insert(leg+1,(site,None,wait[(k-1)//2],DWELL18[k]))
            travel=clock=0.
            path=[[0.,*r.xy[anchors[0]],r.z]]
            legal=True
            events=[]
            prev=None
            for x,i,q,stay in stops:
                if prev:
                    legal &= frozenset((prev,x)) not in blocked
                    xyz=r.leg(prev,x,**cfg)
                    assert np.allclose(path[-1][1:],xyz[0]) and np.allclose(xyz[-1,:2],r.xy[x])
                    dt=np.linalg.norm(np.diff(xyz,axis=0),axis=1)/75.
                    for t,point in zip(clock+dt.cumsum(),xyz[1:]):
                        if t>path[-1][0]: path.append([float(t),*point])
                    travel+=float(dt.sum())
                    clock=path[-1][0]
                end=clock+q+stay
                if i is None:
                    start_hr,end_hr=hours[(k-1)//2]
                    legal &= (x not in closed and start_hr<=hour+clock/60 and hour+end/60<=end_hr)
                else:
                    legal &= clock<=deadlines[i]+1e-8
                events.append(dict(node=x,required=i,arrival=clock,wait=q,dwell=stay,departure=end))
                if end>clock: path.append([end,*path[-1][1:]])
                clock=end
                prev=x
            return dict(ok=bool(legal and clock<=budget+1e-8),finish=clock,walk=travel,events=events,trace=path)

        options=[option(i) for i in range(5)]
        ok=[bool(x and x["ok"]) for x in options]
        if not any(ok): return failure("No schedule meets the route, opening and time constraints")
        direct=options[0]
        walks=[x["walk"] if x else direct["walk"] for x in options]
        first=direct["events"][leg]["departure"]
        last=direct["events"][leg+1]["arrival"]
        # Slack is limited by every remaining obligation and the final completion time.
        slack=min([budget-direct["finish"]]+[deadlines[j]-e["arrival"]
                  for j,e in enumerate(direct["events"]) if j>leg])
        tensor=lambda x,dtype=torch.float32:torch.tensor([x],device=self.device,dtype=dtype)
        d=dict(a=tensor(r.names.index(a),torch.long),b=tensor(r.names.index(b),torch.long),
               via=tensor([r.names.index(x) for x in sites],torch.long),
               hour=tensor(hour+first/60),slack=tensor(slack),ok=tensor(ok,torch.bool),
               walk=tensor([last-first+x-direct["walk"] for x in walks]),
               wait=tensor([0.,wait[0],wait[0],wait[1],wait[1]]))
        p=self.model.decode(d,z[None],gamma)[0].cpu().numpy().astype(float)
        eps=np.random.default_rng(draw).gumbel(size=5) if mode=="sample" else np.zeros(5)
        k=int(np.where(ok,np.log(p.clip(1e-300))+eps,-np.inf).argmax())
        pick=options[k]
        assert ok[k] and [x["node"] for x in pick["events"] if x["required"] is not None]==list(anchors)
        return dict(feasible=True,task=common,ok=ok,prob=p.tolist(),draw_noise=eps.tolist(),
                    gamma=gamma,choice=k,label=LABELS18[k],events=pick["events"],
                    finish=pick["finish"],walk=pick["walk"],trace=pick["trace"])

    def swap(self,left,right,amount=1.,**task):
        """Both agents keep the identical task and random stream throughout the swap."""
        edited=[blend18(left,right,amount),blend18(right,left,amount)]
        return {key:self.plan(z,**task) for key,z in zip(("A","B","A edited","B edited"),
                                                        [left,right,*edited])}

def pairs18(director,reference_pairs,tasks,draws=(18,)):
    """Generate paired replay records, including failures. No evaluation or filtering."""
    for pair,(left,right) in enumerate(reference_pairs):
        for i,task in enumerate(tasks):
            for draw in draws:
                options={**task,"draw":draw}
                runs=director.swap(left,right,**options)
                runs["population"]=director.plan(torch.zeros_like(left),**options)
                yield dict(pair=pair,assignment=i,draw=draw,runs=runs)
