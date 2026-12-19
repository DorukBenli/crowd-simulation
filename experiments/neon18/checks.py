"""Mechanical invariants only. Run locally or as the notebook's final verification."""
import torch
import numpy as np
if globals().get('__package__'):
    from .planner import Director18, blend18, pairs18
    from .queueing import queue18

def check18(lab,model):
    m=Director18(model,lab.roads)
    h,d=lab.generate(8,1851,steps=14)
    assert not any(p.requires_grad for p in model.parameters())
    assert torch.equal(d["a"][::2],d["a"][1::2])
    for k in ("a","b","ok","hour","via","slack","wait","walk","sensor","finish"):
        assert torch.equal(d[k][::2],d[k][1::2])
    assert (((h["a"]==d["a"][:,None])&(h["b"]==d["b"][:,None])) |
            ((h["a"]==d["b"][:,None])&(h["b"]==d["a"][:,None]))).sum()==0
    for u,v in lab.reserved:
        for sample in (h,d):
            assert not (((sample["a"]==u)&(sample["b"]==v)) |
                         ((sample["a"]==v)&(sample["b"]==u))).any()
    neutral=m.codes({**h,"y":torch.full_like(h["y"],-1)})[0]
    assert not neutral.any()
    z,w,c=m.codes(h)
    assert torch.allclose(w.sum(1),torch.ones_like(w[:,0]))
    assert torch.allclose(m.archetypes(w[0]),z[0],atol=1e-5)
    assert torch.equal(blend18(z[0],z[1],0.),z[0])
    assert torch.equal(blend18(z[0],z[1],1.),z[1])
    assert torch.equal(model.decode(d,z,0.),model.decode(d,neutral))
    assert not model.decode(d,z)[~d["ok"]].any()
    assert torch.allclose(m.codes({k:v.flip(1) for k,v in h.items()})[0],z,atol=1e-5)
    # Probe constraints with forced utility directions independent of any learned weights.
    x=z.new_tensor([80.,-80.,-80.])
    y=z.new_tensor([-80.,80.,-80.])
    plain=m.plan(x,mode="mode")
    assert plain["choice"]==1 and m.plan(y,mode="mode")["choice"]==3
    record=m.swap(x,y,budget=30.,draw=665)
    assert record["A"]==record["B edited"] and record["B"]==record["A edited"]
    assert record["A"]["task"]==record["B"]["task"]
    assert record["A"]["draw_noise"]==record["B"]["draw_noise"]
    assert m.swap(x,y,amount=0.)["A"]==m.swap(x,y,amount=0.)["A edited"]
    assert m.plan(x,budget=10.)["choice"]==m.plan(y,budget=10.)["choice"]==0
    assert not m.plan(x,budget=.05)["feasible"]
    assert not m.plan(x,anchors=("04","05"))["feasible"]
    assert not m.plan(x,closed=("04",))["feasible"]
    assert not m.plan(x,anchors=("04","missing"))["feasible"]
    for change in [dict(closed=("10",)),dict(wait=(30.,0.)),dict(hours=((15.,17.),(0.,24.))),
                   dict(blocked=(("10","04"),))]:
        row=m.plan(x,**change)
        assert row["ok"][1:3]==[False,False] and row["prob"][1:3]==[0.,0.]
    blocked=m.plan(x,blocked=(("04","05P"),))
    assert blocked["feasible"] and not blocked["ok"][0]
    assert not m.plan(x,blocked=(("04","05P"),),closed=("10","07"))["feasible"]
    ret=m.plan(x,anchors=("04","05P","04"),stays=(0.,3.,0.),leg=1,deadlines=(0.,2.,30.))
    assert [e["node"] for e in ret["events"] if e["required"] is not None]==["04","05P","04"]
    assert ret["events"][1]["dwell"]==3. and ret["events"][1]["arrival"]<=2.
    for row in [ret,plain,blocked,*record.values()]:
        pts=np.asarray(row["trace"])
        dt=np.diff(pts[:,0])
        speed=np.linalg.norm(np.diff(pts[:,1:],axis=0),axis=1)/dt
        assert np.all(dt>0) and np.all(np.isclose(speed,75.)|np.isclose(speed,0.))
        assert pts[-1,0]<=row["task"]["budget"] and np.isclose(pts[-1,0],row["finish"])
        for ev in row["events"]:
            for key in ("arrival","departure"):
                pos=pts[np.isclose(pts[:,0],ev[key],atol=1e-8,rtol=0),1:3]
                assert len(pos)==1 and np.allclose(pos[0],lab.roads.xy[ev["node"]])
    q=queue18(m,[x,x,x],spacing=0.,service=2.,budget=19.,mode="mode")
    assert q[0]["plan"]["choice"]==1 and np.isclose(q[1]["plan"]["task"]["wait"][0],2.)
    assert not q[1]["plan"]["ok"][1]
    pending=list(pairs18(m,[(x,y)],[dict(budget=.1),dict(budget=30.)],(0,1)))
    assert len(pending)==4 and not pending[0]["runs"]["population"]["feasible"]
    print("Passed • source separation, model freeze, style controls, clocks, masks, queues and XYZ replay")

if globals().get('__package__') and __name__=="__main__":
    from .fit import Workshop18
    from .routes import Routes18
    from .model import Styles18
    from .campus import opportunities,partition
    from pathlib import Path
    torch.set_num_threads(4)
    lab=Workshop18(Routes18())
    model=Styles18(lab.cost,lab.features)
    pack=torch.load("output/scene-flow/neon18/local18.pt",map_location="cpu",weights_only=True)
    model.load_state_dict(pack["model"])
    model.eval().requires_grad_(False)
    check18(lab,model)
    mapping={"a":0,"b":2}
    span=[("a","classroom",1,5),("c","cafe",5,9),("b","office",9,12)]
    assert list(opportunities(span,mapping,set()))==[(0,2,5,2)]
    assert not list(opportunities(span,mapping,{(0,2)}))
    assert not list(opportunities(span[:1]+[("u","unknown",5,9)]+span[-1:],mapping,set()))
    print("Local checkpoint and association parser passed")
