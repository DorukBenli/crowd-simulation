"""Run deterministic DOM interaction checks in an isolated headless Edge profile.

This does not operate the user's browser profile or require a local server.
"""
import argparse
import html
import json
from pathlib import Path
import re
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--run', type=Path, required=True)
parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'))
args = parser.parse_args()
run = args.run.resolve()
test = run / 'campus-browser-test.html'
test_script = r'''
<script>
(()=>{const checks=[],errors=[];const check=(label,value)=>{checks.push({label,passed:!!value});if(!value)throw Error(label)};
try{const $=id=>document.getElementById(id),state=()=>window.campusStudio.getState();
check('initialized',state().agentCount===16);check('named classroom route',$('named-route').textContent.includes('FASS'));
$('role').value='professor';$('role').dispatchEvent(new Event('change'));check('professor assignment',state().roles.join()==='professor'&&state().agentCount===4);check('teaching activity',$('roster').textContent.includes('Teach class'));
$('time').value=500;$('time').dispatchEvent(new Event('input'));check('timeline scrub',Math.abs(state().minute/state().total-.5)<1e-9);
$('reset').click();check('reset',state().minute===0&&!state().playing);$('play').click();check('play',state().playing);$('play').click();check('pause',!state().playing);
$('building').value='FENS';$('building').dispatchEvent(new Event('change'));check('FENS filter',$('routes').querySelectorAll('button').length>0);const target=$('routes').querySelector('button');target.click();check('route selection',state().assetId===target.dataset.asset);check('real FENS name',$('named-route').textContent.includes('FENS'));
$('search').value='no-such-place-xyz';$('search').dispatchEvent(new Event('input'));check('empty search',$('routes').querySelectorAll('button').length===0);$('search').value='';$('search').dispatchEvent(new Event('input'));
$('mode').value='mix';$('role').value='all';$('population').value='8';$('rebuild').click();check('mixed roles',state().agentCount===32&&state().roles.length===4);
const original=state().total;$('scale').value='2';$('scale').dispatchEvent(new Event('change'));check('duration scaling',state().total>original);$('scale').value='1';$('scale').dispatchEvent(new Event('change'));check('deterministic rebuild',state().total===original);
$('seed').value=-1;$('rebuild').click();check('invalid seed recovers',$('seed').value==='7');
let downloads=0;const old=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){downloads++;};$('asset-download').click();$('scenario-download').click();HTMLAnchorElement.prototype.click=old;check('download actions',downloads===2);
check('SVG agents',$('map').querySelectorAll('[data-agent]').length===32);
}catch(e){errors.push(String(e));}const result=document.createElement('pre');result.id='browser-test-result';result.textContent=JSON.stringify({checks,errors,status:errors.length?'failed':'passed'});document.body.append(result);})();
</script>
'''
content = (run / 'campus.html').read_text(encoding='utf-8')
test.write_text(content.replace('</body>', test_script + '</body>'), encoding='utf-8')
command = [str(args.browser), '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
           '--disable-background-networking', '--disable-sync', '--disable-extensions',
           '--user-data-dir=' + str(run / 'browser-profile'), '--allow-file-access-from-files',
           '--virtual-time-budget=1500', '--dump-dom', test.as_uri()]
completed = subprocess.run(command, capture_output=True, timeout=45, creationflags=0x08000000)
dom = completed.stdout.decode('utf-8', errors='replace')
(run / 'browser-stderr.txt').write_bytes(completed.stderr)
match = re.search(r'<pre id="browser-test-result">(.*?)</pre>', dom, re.S)
if not match:
    raise RuntimeError('Headless browser did not emit results; inspect browser-stderr.txt')
result = json.loads(html.unescape(match[1]))
(run / 'browser-checks.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
assert result['status'] == 'passed'
capture = [str(args.browser), '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
           '--disable-background-networking', '--disable-sync', '--disable-extensions',
           '--user-data-dir=' + str(run / 'browser-profile'), '--window-size=1500,1100',
           '--screenshot=' + str(run / 'campus-preview.png'), '--virtual-time-budget=1000',
           (run / 'campus.html').as_uri()]
subprocess.run(capture, capture_output=True, timeout=45, creationflags=0x08000000, check=True)
assert (run / 'campus-preview.png').is_file()
