/* Exercise the embedded application's event handlers and rendering logic with
   a minimal document adapter. This is not a browser or a layout test. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'output/group-behavior.html'),'utf8');
const elements=new Map(),handlers={},downloads=[],timers=new Set();
class Element {
  constructor(id){this.id=id;this.value='';this.dataset={};this.textContent='';this.hidden=false;this.disabled=false;this.listeners={};this.classes=new Set();this.classList={add:k=>this.classes.add(k),remove:k=>this.classes.delete(k),toggle:(k,on)=>on?this.classes.add(k):this.classes.delete(k)};}
  set innerHTML(value){this.content=value;for(const m of value.matchAll(/\bid="([^"]+)"/g))if(!elements.has(m[1]))elements.set(m[1],new Element(m[1]));}
  get innerHTML(){return this.content||'';}
  addEventListener(name,fn){this.listeners[name]=fn;}
  closest(){return this;}
  scrollIntoView(){}
  click(){if(this.download)downloads.push({name:this.download,blob:this.href});else handlers.click?.({target:this});}
}
for(const m of html.matchAll(/\bid="([^"]+)"/g))elements.set(m[1],new Element(m[1]));
for(const m of html.matchAll(/<script[^>]*id="([^"]+)"[^>]*>([\s\S]*?)<\/script>/g))elements.get(m[1]).textContent=m[2];
const el=id=>{assert(elements.has(id),'Element exists: '+id);return elements.get(id);};
for(const [id,value] of Object.entries({behavior:'all',event:'all',day:'all',quality:'all',score:'0',size:'2',sort:'time'}))el(id).value=value;
const nav=['overview','explore','methods'].map(view=>{const e=new Element('nav-'+view);e.dataset.view=view;return e;});
const views=['overview','explore','methods'].map(view=>el('view-'+view));
const location={href:'file:///group-behavior.html',hash:''};
const document={getElementById:el,querySelectorAll:s=>s==='.view'?views:s==='[data-view]'?nav:[],addEventListener:(name,fn)=>handlers[name]=fn,createElement:()=>new Element('download')};
class LocalURL extends URL {static createObjectURL(blob){return blob;}static revokeObjectURL(){}}
const context=vm.createContext({document,location,history:{replaceState:(_s,_t,hash)=>{location.hash=hash;}},navigator:{},console,URL:LocalURL,URLSearchParams,Blob,Response,DecompressionStream,atob,
  setTimeout:(fn,ms)=>{const id=setTimeout(fn,ms);timers.add(id);return id;},clearTimeout,
  setInterval:(fn,ms)=>{const id=setInterval(fn,ms);timers.add(id);return id;},clearInterval});
const click=id=>el(id).click();
const change=(id,value)=>{el(id).value=value;el(id).listeners.change();};
async function loaded(count){for(let i=0;i<100;i++){if(el('status').textContent.includes('fully loaded'))break;await new Promise(r=>setTimeout(r,20));}assert(el('status').textContent.startsWith(count+' snapshots'),el('status').textContent);}
(async()=>{
  try{
    vm.runInContext(html.match(/<script>([\s\S]*?)<\/script>\s*<\/body>/)[1],context,{filename:'embedded-viewer.js'});
    await loaded('426');
    assert(el('inspector').innerHTML.includes('4 devices'));
    assert(el('inspector').innerHTML.includes('saved label agrees'));
    assert(el('comparison').innerHTML.includes('174,991'));
    assert(!el('methodNotes').innerHTML.includes('undefined'));
    change('behavior','walking_gathering');assert(el('resultsCount').textContent.startsWith('16 matches'));assert(el('inspector').innerHTML.includes('labeled walking'));
    change('behavior','unclassified');assert(el('resultsCount').textContent.startsWith('61 matches'));assert(el('inspector').innerHTML.includes('Why this remains unclassified'));
    change('size','10');assert(el('resultsCount').textContent.startsWith('0 matches'));assert(el('inspector').innerHTML.includes('No group selected'));
    click('resetFilters');change('size','3');assert(el('resultsCount').textContent.startsWith('13 matches'));
    click('downloadEpisode');const episode=JSON.parse(await downloads.at(-1).blob.text());assert(episode.nodes.length);assert(episode.member_states[episode.nodes[0].members[0]]);
    click('exportCsv');const csv=await downloads.at(-1).blob.text();assert.equal(csv.split('\r\n').length,14);
    change('method','movement');await loaded('11,410');change('event','merging');assert(el('inspector').innerHTML.includes('observed minutes away'));assert(!el('inspector').innerHTML.includes('undefined'));
    change('week','2016-08-22');await loaded('0');assert(el('featured').innerHTML.includes('No detected groups'));assert(el('resultsCount').textContent.startsWith('0 matches'));
    change('week','2016-11-07');change('method','recurrence');await loaded('426');
    click('jumpExplore');assert.equal(el('view-explore').hidden,false);assert.equal(el('view-overview').hidden,true);
    const navEvent=nav.find(n=>n.dataset.view==='methods');handlers.click({target:navEvent});assert.equal(el('view-methods').hidden,false);
    assert(!el('methodNotes').innerHTML.includes('NaN'));
    console.log(JSON.stringify({passed:true,checks:['embedded gzip loading','default group','walking and unclassified','size and event filters','empty results and empty week','episode JSON and filtered CSV','rapid week/method changes','view navigation']},null,2));
  }finally{for(const timer of timers){clearTimeout(timer);clearInterval(timer);}}
})().catch(error=>{console.error(error);process.exitCode=1;});
