"""Run after installing social-behavior-library; compare against pre-change hashes."""
import json
import platform
import time
from pathlib import Path
from social_behaviors import BehaviorLibrary, example_config
from social_behaviors.evidence import fingerprint

root=Path(__file__).resolve().parents[4]
baseline=json.loads((Path(__file__).parent/'baseline/results.json').read_text())
library=BehaviorLibrary.from_graph(root/'wifi/pipeline/behavior-library/output/behaviors/graph.json')
rows=[]
for item in baseline['runs']:
    selected=library if item['mode']=='evidence' else BehaviorLibrary()
    start=time.perf_counter()
    plan=selected.generate(example_config(item['config']),seed=item['seed'])
    rows.append({'config':item['config'],'mode':item['mode'],'seed':item['seed'],
                 'matches_baseline':fingerprint(plan)==item['sha256'],
                 'valid':selected.validate(plan,example_config(item['config']))['valid'],
                 'runtime_seconds':time.perf_counter()-start,'summary':plan['summary']})
result={'experiment_id':'packaged-parity','python':platform.python_version(),'runs':rows,
        'hash_matches':sum(r['matches_baseline'] for r in rows),'valid':sum(r['valid'] for r in rows)}
(Path(__file__).parent/'parity-results.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'hash_matches':result['hash_matches'],'valid':result['valid'],'total':len(rows)}))
assert result['hash_matches']==result['valid']==len(rows)
