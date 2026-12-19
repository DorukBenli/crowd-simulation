"""Replay the standalone cells in an empty directory with CPU-only Python."""
import json, os, tempfile
from pathlib import Path
os.environ["CUDA_VISIBLE_DEVICES"]=""
os.environ["MPLBACKEND"]="Agg"
from contextlib import chdir

def verify():
    path=Path(__file__).with_name("NEON_Style_Transfer.ipynb")
    nb=json.loads(path.read_text(encoding="utf-8"))
    env={"__name__":"__main__","__package__":None}
    assert len(nb["cells"])==17
    with tempfile.TemporaryDirectory() as tmp,chdir(tmp):
        for i,cell in enumerate(nb["cells"]):
            if cell["cell_type"]!="code": continue
            code="".join(cell["source"])
            exec(compile(code,f"<cell {i+1}>","exec"),env)
        assert Path("neon-style18-1801.pt").exists()
        replay=json.loads(Path("neon-replay18.json").read_text(encoding="utf-8"))
        assert replay["runs"]["A"]==replay["runs"]["B edited"]
        assert env["bank18"]==path.with_name("routes.b64").read_text().strip()
        assert env["graph18"]==json.loads(path.with_name("graph13.json").read_text())
        assert len(list(env["prepare18"]([env["codes18"][:2]],env["assignments18"],[1])))==12
        print("Standalone CPU replay passed")

if __name__=="__main__": verify()
