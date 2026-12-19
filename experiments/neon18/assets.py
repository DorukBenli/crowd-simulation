"""Build the portable, non-personal SceneFlow assets used in Colab."""
from pathlib import Path
import io, json, hashlib, base64, zlib
from itertools import combinations
import numpy as np
from crowd_simulation.retarget.scene_routes import SceneGraph
from crowd_simulation.retarget.scene_flow import load_flow, CHECKPOINT

def create():
    s = SceneGraph()
    model, steps = load_flow(s)
    names = ['04','05P','03','06','02','01','10','07','08','25','21','13']
    anchors = {k.split()[0]:v for k,v in s.anchors.items()}
    target = anchors['05']
    on_main = s.xy[s.main_nodes]
    assert not np.isin(s.faces[s.containing_faces(target)],s.main_nodes).any()
    anchors['05P'] = on_main[np.argmin(np.linalg.norm(on_main-target,axis=1))]
    gap = np.linalg.norm(anchors['05P']-target)
    assert abs(gap-23.97085)<.001
    vertices, lookup, legs = [], {}, {}
    def vertex(x):
        key = tuple(x)
        if key not in lookup:
            lookup[key] = len(vertices)
            vertices.append(list(map(float,x)))
        return lookup[key]
    for a,b in combinations(names,2):
        src,dst = anchors[a],anchors[b]
        paths = s.world_bank(src,dst)
        for line in paths:
            assert np.array_equal(line[0],src) and np.array_equal(line[-1],dst)
            assert np.isfinite(line).all() and len(line)>=2
            if len(line)==2:
                assert len(np.intersect1d(s.containing_faces(src),s.containing_faces(dst)))
            else:
                nodes = [s.ids[tuple(x)] for x in line[1:-1]]
                assert nodes[0] in s.faces[s.containing_faces(src)]
                assert nodes[-1] in s.faces[s.containing_faces(dst)]
                assert all(s.edges[i,j]>0 for i,j in zip(nodes,nodes[1:]))
        legs[a+'-'+b]=[[vertex(x) for x in line] for line in paths]
    data = dict(legs=legs,vertices=vertices,names=names,mesh=s.signature,z=float(s.z),steps=steps,
                sha256=hashlib.sha256(CHECKPOINT.read_bytes()).hexdigest(),offset=float(gap))
    buf = io.BytesIO()
    np.savez(buf,meta=np.frombuffer(json.dumps(data,separators=(',',':')).encode(),dtype='uint8'),
             **{k:v.numpy() for k,v in model.state_dict().items()})
    return base64.b64encode(zlib.compress(buf.getvalue(),9)).decode()

if __name__=='__main__':
    b=create()
    Path(__file__).with_name('routes.b64').write_text(b,encoding='ascii')
    print('66 checked pairs, portable bytes',len(b))
