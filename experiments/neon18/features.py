"""Cache the two trained spatial blocks from §13 on the present outdoor graph."""
from pathlib import Path
import torch,hashlib,json
from torch import nn
from torch.nn import functional as F
from .routes import Routes18

class Spatial13(nn.Module):
    def __init__(self,w=32,h=4):
        super().__init__()
        self.h = h
        self.qkv = nn.Sequential(nn.LayerNorm(w),nn.Linear(w,3*w))
        self.rel = nn.Embedding(7,h)
        self.cost = nn.Parameter(torch.zeros(h))
        self.out = nn.Linear(w,w)
        self.ff = nn.Sequential(nn.LayerNorm(w),nn.Linear(w,2*w),nn.SiLU(),nn.Linear(2*w,w))

    def forward(self,x,links,minutes):
        n,t,w = x.shape
        q,k,v = self.qkv(x).reshape(n,t,3,self.h,w//self.h).permute(2,0,3,1,4).unbind()
        bias = self.rel(links).permute(0,3,1,2)-F.softplus(self.cost)[None,:,None,None]*minutes[:,None]/10
        bias = bias.masked_fill(links[:,None]==0,-torch.inf)
        a = F.scaled_dot_product_attention(q,k,v,attn_mask=bias.contiguous())
        x = x+self.out(a.transpose(1,2).reshape(n,t,w))
        return x+self.ff(x)


@torch.no_grad()
def extract13(roads,checkpoint=Path("output/scene-flow/campus-graph13.pt")):
    pack=torch.load(checkpoint,map_location="cpu",weights_only=True)
    assert pack["model"]=="Graph"
    assert pack["geometry"]["checkpoint_sha256"]==roads.digest
    layers=nn.Module()
    layers.node=nn.Linear(10,32)
    layers.spatial=nn.ModuleList([Spatial13(),Spatial13()])
    weights={k:v for k,v in pack["state"].items() if k.startswith(("node.","spatial."))}
    layers.load_state_dict(weights,strict=True)
    layers.eval().requires_grad_(False)
    # §13 type 0 outdoor anchors, relation 1 self, relation 2 traversable outdoors.
    # Rebuild from the new mesh bank, including the previously absent 05P.
    minutes=torch.from_numpy(roads.matrix()).float()[None]
    links=torch.where(minutes>0,2,1)
    xyz=torch.tensor([[*roads.xy[x],roads.z] for x in roads.names],dtype=torch.float)
    attrs=torch.zeros(len(xyz),7)
    attrs[:,0]=1.
    v=layers.node(torch.cat([attrs,xyz/torch.tensor([400,400,4])],1))[None]
    for layer in layers.spatial:
        v=layer(v,links,minutes)
    assert v.isfinite().all()
    return dict(checkpoint=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
                names=roads.names,flow=roads.digest,features=v[0].tolist())

if __name__=="__main__":
    torch.set_num_threads(4)
    d=extract13(Routes18())
    Path(__file__).with_name("graph13.json").write_text(json.dumps(d,separators=(",",":")))
    print(d["checkpoint"],len(d["features"]))
