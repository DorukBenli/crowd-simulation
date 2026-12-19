"""Run a repeatable local edit. Inputs stay in memory and exported traces are generated."""
import argparse, random
from pathlib import Path
import torch
from .campus import records, pack
from .fit import Workshop18
from .routes import Routes18
from .model import Styles18
from .planner import Director18

def load_local(folder):
    lab=Workshop18(Routes18())
    checkpoint=torch.load(folder/"local18.pt",weights_only=True,map_location="cpu")
    if checkpoint["routes"]!=lab.roads.digest:
        raise ValueError("Route bank has changed since the local fit")
    model=Styles18(lab.cost,lab.features)
    model.load_state_dict(checkpoint["model"],strict=True)
    return lab,Director18(model.eval().requires_grad_(False),lab.roads)

def reference_sets(lab,anchors,seed,root=Path("output/e2")):
    excluded=lab.reserved.copy()
    for a,b in zip(anchors,anchors[1:]):
        if a in lab.roads.names and b in lab.roads.names:
            excluded.add(tuple(sorted((lab.roads.names.index(a),lab.roads.names.index(b)))))
    # A fixed October cutoff and a dummy missing row supply a reference clock only.
    # No query choice or observed recipient itinerary is part of either code.
    sets=[]
    for _,events in sorted(records(root,excluded).items()):
        h=sorted((e for e in events if e[2]<14*288),key=lambda e:e[2])[-24:]
        if len(h)>=4: sets.append(h+[(0,2,14*288,-1)])
    if len(sets)<2: raise ValueError("Insufficient independent source sets")
    h,_=pack(lab,random.Random(seed).sample(sets,2))
    return h

def main():
    import matplotlib
    matplotlib.use("Agg")
    from .display import display18,export18
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path("output/scene-flow/neon18"))
    parser.add_argument("--anchors",nargs="+",default=["04","05P"])
    parser.add_argument("--reference-seed",type=int,default=1824)
    parser.add_argument("--draw",type=int,default=18)
    parser.add_argument("--mode",choices=["sample","mode"],default="sample")
    parser.add_argument("--budget",type=float,default=30.)
    parser.add_argument("--gamma",type=float,default=1.)
    parser.add_argument("--blend",type=float,default=1.)
    parser.add_argument("--closed",nargs="*",default=[])
    parser.add_argument("--wait",nargs=2,type=float,default=[0.,0.])
    parser.add_argument("--pressure",type=float,default=0.)
    parser.add_argument("--leg",type=int,default=0)
    args=parser.parse_args()
    torch.set_num_threads(min(torch.get_num_threads(),4))
    lab,director=load_local(args.out)
    h=reference_sets(lab,args.anchors,args.reference_seed)
    codes,_,count=director.codes(h)
    assert count.min()>=4
    runs=director.swap(*codes,amount=args.blend,anchors=args.anchors,budget=args.budget,
                       gamma=args.gamma,draw=args.draw,mode=args.mode,closed=args.closed,
                       wait=args.wait,pressure=args.pressure,leg=args.leg)
    export18(runs,args.out/"local-replay18.json",source="Local E2 associations, generated replay")
    display18(lab.roads,runs,title=f"Local Wi-Fi reference swap    /    {args.blend:.0%} blend",
              filename=args.out/"local-edit18.png")

if __name__=="__main__": main()
