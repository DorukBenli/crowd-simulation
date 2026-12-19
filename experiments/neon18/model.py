"""NEON style transfer. The model has no target outcome or agent identity input."""
import math
import torch
from torch import nn
from torch.nn import functional as F

LABELS18 = ("Direct","Café 10","Café 20","Library 10","Library 20")
PHI18 = [[0.,0.,0.],[1,0,0],[1,0,1],[0,1,0],[0,1,1]]
DWELL18 = (0.,10.,20.,10.,20.)

def take18(d,index):
    return {k:v[index] for k,v in d.items()}

def sensor18(conf,recorded=False):
    # Rows are latent itineraries, columns are the five possible visible reports.
    # The optional real-data mode models reported categories directly.
    eye = torch.eye(5,device=conf.device)
    if recorded:
        return eye.expand(*conf.shape,5,5)
    weak = conf.new_tensor([[.94,.03,0,.03,0],[.28,.63,.08,.01,0],[.05,.25,.69,0,.01],
                            [.28,.01,0,.63,.08],[.05,0,.01,.25,.69]])
    return conf[...,None,None]*eye+(1-conf[...,None,None])*weak

def masked18(u,ok):
    if not ok.any(-1).all():
        raise ValueError("No legal schedule. Handle unsupported requests before scoring.")
    return u.masked_fill(~ok,-torch.inf).softmax(-1)

def report18(p,channel):
    return (p[...,None]*channel).sum(-2)

def nll18(p,y):
    active = y>=0
    prob = p.gather(-1,y.clamp_min(0)[...,None]).squeeze(-1)
    return -(prob.clamp_min(1e-9).log()*active).sum()/active.sum().clamp_min(1)

class Environment18(nn.Module):
    """Self-attention on the movement graph with travel-time bias."""
    def __init__(self,minutes,features):
        super().__init__()
        self.register_buffer("minutes",torch.as_tensor(minutes,dtype=torch.float32))
        self.register_buffer("frozen_graph13",torch.as_tensor(features,dtype=torch.float32))
        self.adapt = nn.Linear(32,12)
        self.graph = nn.MultiheadAttention(12,3,batch_first=True)
        self.head = nn.Sequential(nn.Linear(36+9,48),nn.SiLU(),nn.Linear(48,24),nn.SiLU(),nn.Linear(24,1))
        self.register_buffer("phi",torch.tensor(PHI18))
    def forward(self,d):
        h = self.adapt(self.frozen_graph13)[None]
        g = h[0]+self.graph(h,h,h,attn_mask=-self.minutes/6,need_weights=False)[0][0]
        a,b,w = d["a"],d["b"],d["via"]
        sites = torch.stack([a,w[...,0],w[...,0],w[...,1],w[...,1]],-1)
        f = self.phi.expand(*a.shape,5,3)
        clock = d["hour"]*(2*math.pi/24.)
        shared = torch.stack([clock.sin(),clock.cos(),d["slack"]/30],-1)
        costs = torch.stack([(d["walk"]-d["walk"][...,:1])/10,d["wait"]/5,
                             d["walk"]/15],-1)
        expand = lambda v:v.unsqueeze(-2).expand(*a.shape,5,v.shape[-1])
        x = torch.cat([expand(g[a]),expand(g[b]),g[sites],f,costs,expand(shared)],-1)
        logits = self.head(x).squeeze(-1)
        return logits-logits[...,:1]   # direct fixes the utility origin

class Styles18(nn.Module):
    """Set attention with an always-present population token, then a learned convex dictionary."""
    def __init__(self,minutes,features,k=6,width=48):
        super().__init__()
        self.env = Environment18(minutes,features)
        self.event = nn.Sequential(nn.Linear(22,width),nn.SiLU(),nn.LayerNorm(width))
        self.seed = nn.Parameter(torch.randn(1,1,width)*.08)
        self.attn = nn.TransformerEncoderLayer(width,4,96,dropout=0.,batch_first=True,
                                               activation="gelu",norm_first=True)
        self.mix = nn.Linear(width,k)
        # No assigned prototype labels. The coordinates are log-utility residuals.
        self.dictionary = nn.Parameter(torch.randn(k,3)*.65)

    def atoms(self):
        v = 4*torch.tanh(self.dictionary/2)
        return v-v.mean(0,keepdim=True)

    def encode(self,h):
        raw = self.env(h)
        ok,y = h["ok"],h["y"]
        valid = (y>=0)&(ok.sum(-1)>1)
        base = report18(masked18(raw,ok),h["sensor"])
        obs = F.one_hot(y.clamp_min(0),5).float()
        # Source route identities enter only through the frozen population expectation.
        x = torch.cat([obs,base,obs-base,ok.float(),h["confidence"][...,None],
                       torch.log1p(h["age"].clamp_min(0))[...,None]/6],-1)
        n = len(y)
        tokens = torch.cat([self.seed.expand(n,-1,-1),self.event(x)],1)
        ignore = F.pad(~valid,(1,0),value=False)
        pooled = self.attn(tokens,src_key_padding_mask=ignore)[:,0]
        prob = self.mix(pooled).softmax(1)
        count = valid.sum(1,keepdim=True)
        support = count/(count+1.)
        weights = support*prob+(1-support)/prob.shape[1]
        z = weights@self.atoms()
        return torch.where(count>0,z,torch.zeros_like(z)),weights,count

    def decode(self,d,z,gamma=1.):
        if not math.isfinite(float(gamma)) or gamma<0:
            raise ValueError("Style strength must be finite and nonnegative")
        if not torch.isfinite(z).all() or z.shape[-1]!=3:
            raise ValueError("Invalid reference code")
        base = self.env(d)
        residual = z@self.env.phi.T
        return masked18(base+gamma*residual,d["ok"])

    def forward(self,h,d,gamma=1.):
        z,_,_ = self.encode(h)
        return self.decode(d,z,gamma)

def transfer_loss18(model,h,d,*,style=.65,timing=.03,kl=.002,invariance=.005):
    # Marginal observation loss over schedules, with a distinct reference posterior term.
    z,w,count = model.encode(h)
    p = model.decode(d,z)
    observed = report18(p,d["sensor"])
    obs = nll18(observed,d["y"])
    with torch.no_grad():
        base = report18(masked18(model.env(d),d["ok"]),d["sensor"])
        actual = F.one_hot(d["y"].clamp_min(0),5).float()
    free = (d["ok"].sum(1)>1)&(d["y"]>=0)&(count[:,0]>0)
    # Use withheld trip differences between two independent references on the same
    # target opportunity. For unpaired logs use the neutral population comparator.
    paired = d["partner"]
    delta = (observed-base)@model.env.phi
    desired = (actual-base)@model.env.phi
    paired_ok = (paired>=0)&free[paired.clamp_min(0)]
    other = lambda a: torch.where(paired_ok[:,None],a[paired.clamp_min(0)],torch.zeros_like(a))
    err = ((delta-other(delta))-(desired-other(desired))).square().mean(1)
    match = (err*free).sum()/free.sum().clamp_min(1)
    # A separate authored soft deadline is never taken from the observed report.
    late = ((d["finish"]-d["preferred"][:,None]).clamp_min(0)/10).square()
    time = (p*late).sum(1).mean()
    # Discrete archetype posterior. This is a regularizer, not an ELBO claim.
    shrink = (w*(w.clamp_min(1e-9)*w.shape[-1]).log()).sum(1).mean()
    ids = F.one_hot(h["a"],len(model.env.minutes)).float()
    live = ((h["y"]>=0)&(h["ok"].sum(-1)>1)).float().unsqueeze(-1)
    area = (ids*live).sum(1)/live.sum(1).clamp_min(1)
    # Linear-kernel HSIC with a centered source-area histogram.
    cross = (z-z.mean(0)).T@(area-area.mean(0))/max(len(z)-1,1)
    inv = cross.square().sum()
    total = obs+style*match+timing*time+kl*shrink+invariance*inv
    return total,torch.stack([obs,match,time,shrink,inv]).detach()
