"""Cross-route fit. The public demonstration uses generated references only."""
import base64, copy, time, json, zlib
from pathlib import Path
import torch
from torch.nn import functional as F
if globals().get('__package__'):
    from .model import Styles18, transfer_loss18, report18, masked18, nll18, sensor18, take18
    graph18=json.loads(Path(__file__).with_name("graph13.json").read_text())

class Workshop18:
    def __init__(self,roads,device="cpu"):
        self.roads,self.device = roads,torch.device(device)
        if graph18['names']!=roads.names or graph18['flow']!=roads.digest:
            raise ValueError("Graph and route checkpoint mismatch")
        self.features = torch.tensor(graph18["features"],device=device)
        self.cost = torch.tensor(roads.matrix(),device=device,dtype=torch.float32)
        self.nodes = [0,1,2,3,4,5,8,9,10,11]
        # Keep the three demonstration pairs and both directions out of fitting.
        self.reserved = {(0,1),(2,3),(4,5)}
        self.od = torch.tensor([(i,j) for i in self.nodes for j in self.nodes
                              if i<j and (i,j) not in self.reserved],device=device)
        self.phi = torch.tensor([[0.,0.,0.],[1,0,0],[1,0,1],[0,1,0],[0,1,1]],device=device)
        self.dwell = torch.tensor([0.,10.,20.,10.,20.],device=device)

    def generate(self,n,seed,steps=20,reference=None):
        """Produce a batch of disjoint source sets and held-out training queries."""
        if n%2 or steps<1: raise ValueError("Use an even batch and positive history length")
        device = self.device
        g = torch.Generator(device=device).manual_seed(seed)
        def rand(*shape): return torch.rand(*shape,device=device,generator=g)
        def integer(k,*shape): return torch.randint(k,shape,device=device,generator=g)
        def pair(x): return x.repeat_interleave(2,0)
        def query(x): return torch.cat([x[:,:-1],pair(x[::2,-1:])],1)
        shape=(n,steps+1)
        qidx = pair(integer(len(self.od),n//2,1))
        src = integer(len(self.od)-1,n,steps)
        src = src+(src>=qidx)
        assert (src!=qidx).all()
        od = self.od[torch.cat([src,qidx],1)]
        a,b = torch.where(query(rand(*shape))[:,:,None]<.5,od,od.flip(-1)).unbind(-1)
        via = torch.tensor([6,7],device=device).expand(*shape,2)
        sites = via.repeat_interleave(2,dim=-1)
        walk = torch.cat([self.cost[a,b,None],self.cost[a[...,None],sites]+self.cost[sites,b[...,None]]],2)
        wait = F.pad(query(integer(5,*shape,2)).repeat_interleave(2,dim=-1).float(),(1,0))
        finish = walk+wait+self.dwell
        hour = 8+query(rand(*shape))*11
        budget = walk[...,0]+query(rand(*shape))*34+3
        opened = F.pad((query(rand(*shape,2))>.08).repeat_interleave(2,dim=-1),(1,0),value=True)
        ok = (finish<=budget[...,None])&opened
        conf = .35+.55*query(rand(*shape))
        channel = sensor18(conf)
        # Simulation parameters are used to generate reports, never as encoder labels.
        if reference is None:
            z = torch.randn((n,3),device=device,generator=g)*1.45
        else:
            z = torch.as_tensor(reference,device=device,dtype=torch.float32).expand(n,3)
        midday = torch.exp(-.5*((hour-12.5)/1.6).square())
        effect = torch.stack([-.4+1.1*midday,-.55+.07*(hour-12),
                              -.7+.025*(budget-walk[...,0])],-1)
        logits = (effect+z[:,None])@self.phi.T-.105*(walk-walk[...,:1])-.14*wait
        prob = report18(masked18(logits,ok),channel)
        y = (rand(*shape,1)>prob.cumsum(-1)[...,:-1]).sum(-1)
        missing = rand(*shape)<.12
        y = y.masked_fill(missing,-1)
        age = (1+rand(*shape)*500).sort(1,descending=True).values
        fields = dict(a=a,b=b,via=via,walk=walk,wait=wait,hour=hour,ok=ok,finish=finish,
                      slack=budget-walk[...,0],sensor=channel,confidence=conf,y=y,age=age)
        h = {k:v[:,:steps] for k,v in fields.items()}
        d = {k:v[:,-1] for k,v in fields.items()}
        d["preferred"] = budget[:,-1]-3.
        d["partner"] = torch.arange(n,device=device)^1
        return h,d

    def fit(self,seed=1801,env_steps=180,style_steps=580,batch=192,source=None,weights=None):
        torch.manual_seed(seed)
        model = Styles18(self.cost,self.features).to(self.device)
        log = []
        def get(j,pop):
            if source is not None: return source(batch,j,pop)
            return self.generate(batch,j,steps=1 if pop else 20)
        offset=seed*10000
        t0=time.monotonic()
        for stage,steps in enumerate((env_steps,style_steps)):
            model.env.requires_grad_(stage==0)
            params=list(model.env.parameters()) if not stage else [p for p in model.parameters() if p.requires_grad]
            opt=torch.optim.AdamW(params,lr=.004 if not stage else .0025,weight_decay=.001)
            for j in range(steps):
                h,d=get(offset+stage*5000+j,stage==0)
                if not stage:
                    pred=report18(masked18(model.env(d),d["ok"]),d["sensor"])
                    loss=nll18(pred,d["y"])
                    parts=loss.detach().view(1)
                else:
                    loss,parts=transfer_loss18(model,h,d,**(weights or {}))
                opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(params,2.,error_if_nonfinite=True)
                opt.step()
                if j==0 or j==steps-1 or (j+1)%200==0:
                    log.append(dict(stage=["population","style"][stage],step=j+1,
                                    loss=float(loss.detach()),terms=parts.cpu().tolist()))
            if not stage:
                frozen = copy.deepcopy(model.env.state_dict())
        assert all(torch.equal(v,frozen[k]) for k,v in model.env.state_dict().items())
        model.requires_grad_(False)
        return model.eval(),dict(seed=seed,steps=[env_steps,style_steps],batch=batch,fit_log=log,
                                 seconds=round(time.monotonic()-t0,3),device=str(self.device))
