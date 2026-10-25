/* Pure helpers are also used by the offline verification script. */
const BehaviorCore = (() => {
  const labels = {standing_gathering:'Standing',walking_gathering:'Walking',unclassified:'Unclassified',
    merging:'Merging',dispersing:'Dispersing',membership_change:'Membership change',continuation:'Continuation'};
  const colors = {standing_gathering:'#087f79',walking_gathering:'#4265c2',unclassified:'#b47719',
    merging:'#8053aa',dispersing:'#ba5364',membership_change:'#77758b',continuation:'#849da9'};
  const key = (a,b) => [a,b].sort().join('|');
  function index(data) {
    const nodes = new Map(data.nodes.map(n=>[n.snapshot_id,n])), tracks=new Map(), incident=new Map(), pairs=new Map();
    for(const n of data.nodes){if(!tracks.has(n.group_id))tracks.set(n.group_id,[]);tracks.get(n.group_id).push(n);}
    for(const rows of tracks.values())rows.sort((a,b)=>a.window-b.window);
    for(const e of data.edges){for(const id of [e.source,e.target]){if(!incident.has(id))incident.set(id,[]);incident.get(id).push(e);}}
    for(const p of data.pairs)pairs.set(key(p.source,p.target),p);
    return {nodes,tracks,incident,pairs};
  }
  function stateAt(runs,bin){let lo=0,hi=(runs||[]).length-1;while(lo<=hi){const mid=(lo+hi)>>1,r=runs[mid];if(bin<r[0])hi=mid-1;else if(bin>=r[1])lo=mid+1;else return r[2];}return null;}
  function filter(nodes,f,idx,aps){const q=(f.search||'').trim().toLowerCase();return nodes.filter(n=>
    (f.behavior==='all'||n.category===f.behavior)&&n.size>=Number(f.size)&&n.score>=Number(f.score)&&
    (f.day==='all'||Math.floor(n.window/48)===Number(f.day))&&
    (f.window==null||n.window===Number(f.window))&&
    (f.quality==='all'||(f.quality==='low')===!!n.diagnostics.low_observation_flag)&&
    (f.event==='all'||(idx.incident.get(n.snapshot_id)||[]).some(e=>e.category===f.event))&&
    (!q||[n.snapshot_id,n.group_id,n.ap_id||'',aps[n.ap_id]||'',...n.members].join(' ').toLowerCase().includes(q))
  );}
  function stats(nodes,edges){const categories={},devices=new Set(),tracks=new Set(),ids=new Set(nodes.map(n=>n.snapshot_id));
    for(const n of nodes){categories[n.category]=(categories[n.category]||0)+1;tracks.add(n.group_id);n.members.forEach(d=>devices.add(d));}
    const events={};for(const e of edges)if(ids.has(e.source)||ids.has(e.target))events[e.category]=(events[e.category]||0)+1;
    return {snapshots:nodes.length,tracks:tracks.size,devices:devices.size,categories,events};}
  function evidence(n,idx,states){const rows=n.members.map(d=>Array.from({length:6},(_,i)=>stateAt(states[d],n.window*6+i))), common=new Map(),known=new Set();
    let observed=0;for(const row of rows)for(const ap of row)if(ap!==null){observed++;known.add(ap);}
    for(let i=0;i<6;i++){const ap=rows[0][i];if(ap!==null&&rows.every(r=>r[i]===ap))common.set(ap,(common.get(ap)||0)+1);}
    const pairRows=[];for(let i=0;i<n.members.length;i++)for(let j=i+1;j<n.members.length;j++){
      const p=idx.pairs.get(key(n.members[i],n.members[j]));const active=p?.active_windows.find(a=>a[0]===n.window);
      pairRows.push({source:n.members[i],target:n.members[j],pair:p,active,
        localShared:rows[i].filter((ap,k)=>ap!==null&&ap===rows[j][k]).length*5});}
    const standing=known.size===1&&Math.max(0,...common.values())>=3;
    const walking=pairRows.length>0&&pairRows.every(p=>p.active&&p.active[2]);
    return {rows,common,known,observed,coverage:100*observed/(n.size*6),pairRows,standing,walking,
      allPairs:pairRows.every(p=>p.active),expected:walking?'walking_gathering':standing?'standing_gathering':'unclassified'};
  }
  return {labels,colors,key,index,stateAt,filter,stats,evidence};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=BehaviorCore;

if(typeof document!=='undefined')(() => {
  'use strict';
  const C=BehaviorCore,meta=JSON.parse(document.getElementById('metadata').textContent),$=id=>document.getElementById(id);
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const num=n=>Number(n||0).toLocaleString('en-GB'), pct=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—';
  const badge=k=>`<span class="badge ${esc(k)}">${esc(C.labels[k]||k)}</span>`;
  const short=id=>id?.split(':').pop()||'—';
  const apName=id=>id?(meta.access_points[id]||id):'No supported AP anchor';
  const dateLabel=s=>new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',timeZone:'UTC'}).format(new Date(s+'T00:00:00Z'));
  const clock=w=>`${String(Math.floor((w%48)/2)).padStart(2,'0')}:${w%2?'30':'00'}`;
  const dayDate=d=>{const t=new Date(state.week+'T00:00:00Z');t.setUTCDate(t.getUTCDate()+d);return t.toISOString().slice(0,10);};
  const days=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
  const state={week:'2016-11-07',method:'recurrence',view:'overview',data:null,idx:null,states:null,filtered:[],page:0,selected:null,window:null,loading:0,timer:null};
  const chunkCache=new Map();let toastTimer;
  function toast(text){$('toast').textContent=text;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,3500);}
  function stop(){if(state.timer){clearInterval(state.timer);state.timer=null;const b=$('play');if(b)b.textContent='Play ▶';}}
  function showView(view){state.view=view;for(const el of document.querySelectorAll('.view'))el.hidden=el.id!=='view-'+view;for(const b of document.querySelectorAll('[data-view]'))b.classList.toggle('active',b.dataset.view===view);if(view!=='explore')stop();}
  async function unpack(key){if(chunkCache.has(key))return chunkCache.get(key);if(typeof DecompressionStream==='undefined')throw new Error('Open this offline report in a current Chrome, Edge, or Firefox browser with gzip decompression support.');
    const el=$('data-'+key);if(!el)throw new Error('This week is not embedded in the report.');
    const bytes=Uint8Array.from(atob(el.textContent.trim()),c=>c.charCodeAt(0));
    const raw=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
    const data=JSON.parse(raw);chunkCache.set(key,data);while(chunkCache.size>4)chunkCache.delete(chunkCache.keys().next().value);return data;}
  function resetControls(){for(const id of ['behavior','event','day','quality'])$(id).value='all';$('size').value='2';$('score').value='0';$('search').value='';state.window=null;state.page=0;}
  function filters(ignoreWindow=false){return {behavior:$('behavior').value,event:$('event').value,day:$('day').value,quality:$('quality').value,
    size:$('size').value,score:$('score').value,search:$('search').value,window:ignoreWindow?null:state.window};}
  function preferred(){return state.data.nodes.find(n=>n.snapshot_id==='recurrence:2016-11-07:s000065')||
    state.data.nodes.find(n=>n.size>=3&&n.category==='standing_gathering')||state.data.nodes[0];}
  async function loadWeek(snapshot){stop();const ticket=++state.loading;state.week=$('week').value;state.method=$('method').value;
    $('status').textContent='Opening saved observations…';$('exportCsv').disabled=true;document.querySelectorAll('.view').forEach(v=>v.classList.add('loading'));
    try{const [data,states]=await Promise.all([unpack(state.week+'-'+state.method),unpack(state.week+'-states')]);if(ticket!==state.loading)return;
      state.data=data;state.states=states;state.idx=C.index(data);resetControls();state.selected=state.idx.nodes.has(snapshot)?snapshot:preferred()?.snapshot_id||null;
      $('day').innerHTML='<option value="all">All days</option>'+days.map((d,i)=>`<option value="${i}">${d} ${dateLabel(dayDate(i))}</option>`).join('');
      $('status').textContent=`${num(data.nodes.length)} snapshots · ${num(data.edges.length)} temporal links · fully loaded`;
      renderMetrics();renderOverview();renderMethods();applyFilters(false);$('exportCsv').disabled=false;updateHash();
    }catch(error){if(ticket!==state.loading)return;$('status').textContent=error.message;state.data=null;$('inspector').innerHTML=`<div class="empty">${esc(error.message)}</div>`;toast('Unable to open the embedded data.');}
    finally{if(ticket===state.loading)document.querySelectorAll('.view').forEach(v=>v.classList.remove('loading'));}
  }
  function updateHash(){const p=new URLSearchParams({week:state.week,method:state.method});if(state.selected)p.set('snapshot',state.selected);history.replaceState(null,'','#'+p.toString());}
  function renderMetrics(){const s=C.stats(state.data.nodes,state.data.edges);const vals=[['Group snapshots',num(s.snapshots),'One roster × one half-hour'],['Group episodes',num(s.tracks),'Contiguous tracks within this week'],['Devices in groups',num(s.devices),'Distinct pseudonymous device IDs'],['Membership events',num((s.events.merging||0)+(s.events.dispersing||0)+(s.events.membership_change||0)),'Merging, dispersing, and other changes']];
    $('metrics').innerHTML=vals.map(([name,value,sub])=>`<div class="metric"><div class="name">${name}</div><div class="num">${value}</div><div class="sub">${sub}</div></div>`).join('');}
  function renderOverview(){const s=C.stats(state.data.nodes,state.data.edges),cats=['standing_gathering','walking_gathering','unclassified'];
    $('weekPill').textContent='Week of '+dateLabel(state.week);$('chartMethod').textContent=state.method==='recurrence'?'Recurring co-presence':'Coordinated movement';
    $('behaviorBreakdown').innerHTML=`<div class="stack">${cats.map(k=>`<span style="width:${s.snapshots?100*(s.categories[k]||0)/s.snapshots:0}%;background:${C.colors[k]}"></span>`).join('')}</div>`+
      cats.map(k=>`<div class="breakdown-row"><div>${badge(k)}</div><strong>${num(s.categories[k])}</strong><small>${pct(s.categories[k]||0,s.snapshots)}</small></div>`).join('');
    const daily=days.map((_,d)=>state.data.nodes.filter(n=>Math.floor(n.window/48)===d));const max=Math.max(1,...daily.map(d=>d.length));
    $('dailyChart').innerHTML=daily.map((rows,d)=>{const c=C.stats(rows,[]).categories;return `<div class="daily-column"><span>${num(rows.length)}</span><div class="day-bar" style="height:${112*rows.length/max}px">${cats.map(k=>`<div style="height:${rows.length?100*(c[k]||0)/rows.length:0}%;background:${C.colors[k]}"></div>`).join('')}</div><small>${days[d]}</small></div>`;}).join('');
    const maximum=Math.max(1,...meta.weeks.map(w=>w.methods[state.method].snapshots));
    $('weekBars').innerHTML=meta.weeks.map(w=>{const x=w.methods[state.method];return `<button class="week-row ${w.week===state.week?'selected':''}" data-week="${w.week}" aria-label="Open week of ${w.week}, ${x.snapshots} snapshots"><span>${dateLabel(w.week)} ${w.week.slice(0,4)}</span><span class="trackbar"><span class="bar" style="width:${100*x.snapshots/maximum}%">${cats.map(k=>`<span style="width:${x.snapshots?100*(x.categories[k]||0)/x.snapshots:0}%;background:${C.colors[k]}"></span>`).join('')}</span></span><strong>${num(x.snapshots)}</strong></button>`;}).join('');
    const rows=[['Snapshots','snapshots'],['Group episodes','tracks'],['Accepted pair/weeks','pairs'],['Largest roster','max_group_size']];
    $('comparison').innerHTML=`<table class="compare-table"><thead><tr><th>Measure</th><th>Movement</th><th>Recurrence</th></tr></thead><tbody>${rows.map(([t,k])=>`<tr><td>${t}</td><td>${num(meta.totals.movement[k])}</td><td>${num(meta.totals.recurrence[k])}</td></tr>`).join('')}<tr><td>Distinct grouped devices</td>${['movement','recurrence'].map(m=>`<td>${num(meta.method_details[m]?.distinct_devices_in_groups)}</td>`).join('')}</tr></tbody></table>`;
    $('overlapNote').textContent=`${num(meta.comparison.identical_roster_windows)} identical roster/window detections; ${num(meta.comparison.recurrence_only_roster_windows)} recurrence detections have no identical movement counterpart. The method totals are not independent populations to add together.`;
    $('eventOverview').innerHTML=['merging','dispersing','membership_change','continuation'].map(k=>`<div class="breakdown-row"><div>${badge(k)}</div><strong>${num(s.events[k])}</strong><button class="btn" data-event="${k}" ${s.events[k]?'':'disabled'}>Inspect →</button></div>`).join('');
    const p=preferred();$('featured').innerHTML=p?`<strong>A closer look: ${p.size} devices, ${C.labels[p.category].toLowerCase()}</strong><span>${dateLabel(p.start.slice(0,10))}, ${p.start.slice(11,16)}–${p.end.slice(11,16)} · ${esc(apName(p.ap_id))}</span><div class="actions"><button class="btn primary" data-open="${esc(p.snapshot_id)}">Inspect this group →</button><button class="btn" id="findLarger">Find groups with 3+ devices</button></div>`:'<strong>No detected groups this week</strong><span>Choose a different week or method. Empty weeks remain visible.</span>';
    const reasons={};state.data.nodes.filter(n=>n.category==='unclassified').forEach(n=>{reasons[n.diagnostics.explanation]=(reasons[n.diagnostics.explanation]||0)+1;});
    $('reasonOverview').innerHTML=Object.entries(reasons).sort((a,b)=>b[1]-a[1]).map(([r,n])=>`<div class="reason-row"><span>${esc(r)}</span><strong>${num(n)}</strong></div>`).join('')||'<p class="footnote">No unclassified snapshots this week.</p>';
  }
  function applyFilters(choose=true){if(!state.data)return;stop();state.filtered=C.filter(state.data.nodes,filters(),state.idx,meta.access_points);
    const sort=$('sort').value;state.filtered.sort((a,b)=>(sort==='size'?b.size-a.size:sort==='score'?b.score-a.score:0)||a.window-b.window||a.snapshot_id.localeCompare(b.snapshot_id));
    state.page=Math.min(state.page,Math.max(0,Math.ceil(state.filtered.length/25)-1));
    if(choose&&!state.filtered.some(n=>n.snapshot_id===state.selected))state.selected=state.filtered[0]?.snapshot_id||null;
    const s=C.stats(state.filtered,state.data.edges);$('filterSummary').textContent=`${num(s.snapshots)} snapshots · ${num(s.tracks)} episodes · ${num(s.devices)} devices · ${num((s.events.merging||0)+(s.events.dispersing||0))} merging/dispersing links touching these snapshots`;
    $('timeFilter').hidden=state.window===null;$('clearTime').hidden=state.window===null;if(state.window!==null)$('timeFilter').textContent=`${days[Math.floor(state.window/48)]} ${clock(state.window)}`;
    renderHeatmap();renderResults();renderInspector();updateHash();}
  function renderHeatmap(){const rows=C.filter(state.data.nodes,filters(true),state.idx,meta.access_points),counts=new Array(336).fill(0);rows.forEach(n=>counts[n.window]++);const max=Math.max(1,...counts);
    let html='<span></span>'+Array.from({length:24},(_,h)=>`<span class="heat-hour">${String(h).padStart(2,'0')}</span>`).join('');
    for(let d=0;d<7;d++){html+=`<span class="heat-label">${days[d]}</span>`;for(let h=0;h<48;h++){const w=d*48+h,n=counts[w];html+=`<button class="heat-cell ${state.window===w?'selected':''}" data-window="${w}" style="background:${n?`rgba(8,127,121,${.16+.84*n/max})`:'#eef3f2'}" title="${days[d]} ${clock(w)} — ${n} matching snapshots" aria-label="${days[d]} ${clock(w)}, ${n} matching snapshots"></button>`;}}
    $('heatmap').innerHTML=html;}
  function renderResults(){const total=state.filtered.length,offset=state.page*25,rows=state.filtered.slice(offset,offset+25);$('resultsCount').textContent=`${num(total)} matches · showing ${total?offset+1:0}–${Math.min(offset+25,total)}`;
    $('resultTable').innerHTML=rows.length?`<table><thead><tr><th>Snapshot / time</th><th>Behavior</th><th>Devices</th></tr></thead><tbody>${rows.map(n=>`<tr class="result-row ${n.snapshot_id===state.selected?'selected':''}" data-select="${esc(n.snapshot_id)}"><td><button class="row-link" data-select="${esc(n.snapshot_id)}"><span class="row-title">${esc(short(n.group_id))}</span><small>${days[Math.floor(n.window/48)]} ${n.start.slice(11,16)} · ${short(n.snapshot_id)}</small></button><small>Score ${n.score.toFixed(3)}</small></td><td>${badge(n.category)}${n.diagnostics.low_observation_flag?'<small class="quality-note">Limited observation</small>':''}</td><td><strong>${n.size}</strong></td></tr>`).join('')}</tbody></table>`:'<div class="empty">No snapshots match these filters.<br><small>Try another behavior, size, event, or week.</small></div>';
    $('pageInfo').textContent=`Page ${total?state.page+1:0} of ${Math.ceil(total/25)}`;$('prevPage').disabled=state.page===0;$('nextPage').disabled=offset+25>=total;}
  function apColor(id){if(!id)return '#e6ebee';let h=0;for(const c of id)h=(h*31+c.charCodeAt(0))>>>0;return `hsl(${h%360} 42% 80%)`;}
  function rule(ok,title,detail){return `<div class="rule"><span class="check ${ok?'':'no'}">${ok?'✓':'–'}</span><div>${esc(title)}<small>${esc(detail)}</small></div></div>`;}
  function selectSnapshot(id,scroll=false){if(!state.idx?.nodes.has(id))return;state.selected=id;renderResults();renderInspector();updateHash();if(scroll)$('inspector').scrollIntoView({behavior:'smooth',block:'start'});}
  function renderInspector(){const n=state.idx?.nodes.get(state.selected);if(!n){$('inspector').innerHTML='<div class="empty">No group selected. Choose a matching snapshot to inspect its evidence.</div>';return;}
    const ev=C.evidence(n,state.idx,state.states),track=state.idx.tracks.get(n.group_id),events=state.idx.incident.get(n.snapshot_id)||[],pos=track.indexOf(n);
    const localAps=[...ev.known].sort(),apTokens=new Map(localAps.map((ap,i)=>[ap,'AP '+String.fromCharCode(65+i)]));
    const inFilter=state.filtered.some(x=>x.snapshot_id===n.snapshot_id),historyMembers=[...new Set(track.flatMap(x=>x.members))];
    const trackStart=dateLabel(track[0].start.slice(0,10))+' '+track[0].start.slice(11,16),trackEnd=dateLabel(track.at(-1).end.slice(0,10))+' '+track.at(-1).end.slice(11,16);
    const checked=ev.expected===n.category;
    $('inspector').innerHTML=`
      <div class="detail-head"><div><div class="eyebrow">Group evidence / ${esc(short(n.group_id))}</div><h2>${n.size} devices · ${dateLabel(n.start.slice(0,10))}</h2><div class="muted">${n.start.slice(11,16)}–${n.end.slice(11,16)} · ${state.method==='recurrence'?'Recurring co-presence':'Coordinated movement'}</div></div>${badge(n.category)}</div>
      <p class="selected-summary">${esc(apName(n.ap_id))}</p>${!inFilter?'<p class="quality-note">Viewing episode context outside the current result filters.</p>':''}
      <div class="detail-stats"><div class="mini"><strong>${n.score.toFixed(3)}</strong><span>Relationship score</span></div><div class="mini"><strong>${ev.coverage.toFixed(1)}%</strong><span>Member-time observed</span></div><div class="mini"><strong>${n.diagnostics.all_member_shared_minutes} min</strong><span>All members at a shared AP</span></div></div>
      <div class="callout"><strong>${n.category==='unclassified'?'Why this remains unclassified':`Why this is labeled ${C.labels[n.category].toLowerCase()}`}</strong>${esc(n.category==='unclassified'?n.diagnostics.explanation:n.category==='standing_gathering'?'Every member shares one AP for at least three bins, and every known member state in this window is at that AP.':'Every member pair has accepted matched-handoff support in this half-hour. AP handoffs are used as a movement proxy.')}<div class="footnote">${checked?'The saved label agrees with the displayed states and pair evidence.':'The displayed evidence does not reproduce the saved label; inspect the raw records.'}</div></div>
      <div class="detail-section"><h3>Behavior checks for this half-hour</h3>
       ${rule(ev.allPairs,`${ev.pairRows.filter(p=>p.active).length} of ${ev.pairRows.length} member pairs have active accepted evidence`,'Every pair must pass before a roster becomes a group.')}
       ${rule(ev.walking,'Walking rule',`${ev.pairRows.filter(p=>p.active?.[2]).length} of ${ev.pairRows.length} pairs have matched-handoff support in this window.`)}
       ${rule(ev.standing,'Standing rule',`${Math.max(0,...ev.common.values())*5} shared minutes at the most common AP; ${ev.known.size} distinct APs among all known member states.`)}
       <p class="footnote">Walking is checked before standing. These are binned association patterns, not measured physical motion. The score is not a probability of correct behavior.</p>
      </div>
      <div class="detail-section"><h3>Member observations · six five-minute bins</h3>
       <div class="bin-labels"><span>Device</span>${Array.from({length:6},(_,i)=>`<span>${n.start.slice(11,14)}${String(Number(n.start.slice(14,16))+i*5).padStart(2,'0')}</span>`).join('')}</div>
       ${n.members.map((d,i)=>`<div class="device-row"><span class="mono id" title="${esc(d)}">${esc(d)}</span><div class="bins">${ev.rows[i].map(ap=>`<span class="bin ${ap?'':'unknown'}" style="${ap?'background:'+apColor(ap):''}" title="${esc(ap?apName(ap):'Unknown: insufficient or conflicting observation')}">${esc(ap?apTokens.get(ap):'?')}</span>`).join('')}</div></div>`).join('')}
       <div class="ap-key">${localAps.map(ap=>`<div><i class="ap-swatch" style="background:${apColor(ap)}"></i><strong>${apTokens.get(ap)}</strong> · ${esc(apName(ap))}</div>`).join('')}</div>
       <p class="footnote">AP letter aliases apply to this snapshot. Colors identify APs; hatched cells mean unknown, not absence. AP names are shown as recorded, including any source encoding damage.</p>
      </div>
      <div class="detail-section"><div class="timeline-controls"><div><h3 style="margin:0">Episode timeline</h3><small>${track.length} snapshots · ${track.length*30} minutes · ${trackStart}–${trackEnd}</small></div><div class="actions"><button class="btn" id="stepBack" ${pos===0?'disabled':''}>←</button><button class="btn" id="play">${state.timer?'Pause ❚❚':'Play ▶'}</button><button class="btn" id="stepNext" ${pos===track.length-1?'disabled':''}>→</button></div></div>
       <div class="timeline-scroll" id="episodeGraph">${timelineSVG(track,n)}</div><p class="footnote">Each circle is a group snapshot; links are recorded temporal relationships. Select a circle to inspect that half-hour. Positions indicate time, not physical distance.</p>
      </div>
      <div class="detail-section"><h3>Member histories around this episode</h3><div class="actions"><button class="btn active" id="historyEpisode">Episode + 30 min</button><button class="btn" id="historyDay">Selected day</button></div><div id="memberHistory"></div><p class="footnote">Includes every device appearing in this track. A device's observations outside its membership are context, not evidence that it remained in the group.</p></div>
      <div class="detail-section"><h3>Membership events at this snapshot</h3>${events.length?events.map(e=>eventHTML(e,n)).join(''):'<p class="muted">No recorded predecessor or successor. A gap alone does not establish dispersal.</p>'}</div>
      <div class="detail-section"><h3>Accepted pair evidence</h3><div class="tablewrap">${pairTable(ev)}</div><p class="footnote">Local shared minutes count matching known AP bins in this half-hour. Historical totals and supported days apply to the stored relationship evidence, not just this snapshot.</p></div>
      <details><summary>Snapshot IDs, diagnostics, and raw saved records</summary><pre>${esc(JSON.stringify({snapshot:n,events},null,2))}</pre></details>
      <div class="actions section-gap"><button class="btn" id="downloadEpisode">Download episode JSON ↓</button><button class="btn" id="copyLink">Copy selection link</button></div>`;
    renderHistory(false);
  }
  function timelineSVG(track,selected){const width=Math.max(460,track.length*74+40),spacing=(width-60)/Math.max(1,track.length-1),pos=new Map(track.map((n,i)=>[n.snapshot_id,30+i*spacing]));
    let paths='';for(const e of state.data.edges){if(pos.has(e.source)&&pos.has(e.target)){const x=pos.get(e.source),y=pos.get(e.target);paths+=`<line x1="${x+10}" y1="42" x2="${y-10}" y2="42" stroke="${C.colors[e.category]}" stroke-width="2"/><path d="M${y-15} 38l5 4-5 4" fill="none" stroke="${C.colors[e.category]}"/>`;}}
    return `<svg width="${width}" height="105" viewBox="0 0 ${width} 105" role="group" aria-label="Group snapshot graph for the selected episode">${paths}${track.map(n=>`<g class="timeline-node" data-select="${esc(n.snapshot_id)}" tabindex="0" role="button" aria-label="${n.start.slice(11,16)}, ${C.labels[n.category]}, ${n.size} devices"><title>${n.start.slice(0,16)} · ${C.labels[n.category]} · ${n.size} devices</title><text x="${pos.get(n.snapshot_id)}" y="17" text-anchor="middle" class="spark-label">${n.start.slice(11,16)}</text>${n.snapshot_id===selected.snapshot_id?`<circle cx="${pos.get(n.snapshot_id)}" cy="42" r="16" fill="none" stroke="#172d3e" stroke-width="1.5"/>`:''}<circle cx="${pos.get(n.snapshot_id)}" cy="42" r="11" fill="${C.colors[n.category]}"/><text x="${pos.get(n.snapshot_id)}" y="46" fill="white" font-size="10" text-anchor="middle">${n.size}</text><text x="${pos.get(n.snapshot_id)}" y="75" text-anchor="middle" class="spark-label">${C.labels[n.category]}</text></g>`).join('')}</svg>`;}
  function renderHistory(day){const n=state.idx.nodes.get(state.selected),track=state.idx.tracks.get(n.group_id),members=[...new Set(track.flatMap(x=>x.members))];
    const lo=day?Math.floor(n.window/48)*288:Math.max(0,track[0].window*6-6),hi=day?lo+288:Math.min(2016,(track.at(-1).window+1)*6+6);
    const binTime=b=>`${days[Math.floor(b/288)%7]} ${String(Math.floor((b%288)/12)).padStart(2,'0')}:${String(b%12*5).padStart(2,'0')}`;
    $('memberHistory').innerHTML=`<div style="display:flex;justify-content:space-between;margin:10px 0 5px;font-size:10px;color:var(--muted)"><span>${binTime(lo)}</span><span>${hi===2016?'Next Mon 00:00':binTime(hi)}</span></div>`+members.map(d=>`<div class="history-row"><span class="mono">${esc(d)}</span><div class="history-track">${(state.states[d]||[]).filter(r=>r[1]>lo&&r[0]<hi).map(r=>`<span class="history-segment" title="${esc(r[2]?apName(r[2]):'Unknown observation')} · ${binTime(Math.max(lo,r[0]))}–${binTime(Math.min(hi,r[1]))}" style="left:${100*(Math.max(lo,r[0])-lo)/(hi-lo)}%;width:${100*(Math.min(hi,r[1])-Math.max(lo,r[0]))/(hi-lo)}%;background:${r[2]?apColor(r[2]):'repeating-linear-gradient(135deg,#eff1f3,#eff1f3 3px,#dce1e6 3px,#dce1e6 4px)'}"></span>`).join('')}<span class="history-selection" style="left:${100*(n.window*6-lo)/(hi-lo)}%;width:${100*6/(hi-lo)}%"></span></div></div>`).join('');
    $('historyDay').classList.toggle('active',day);$('historyEpisode').classList.toggle('active',!day);}
  function eventHTML(e,n){const incoming=e.target===n.snapshot_id,other=state.idx.nodes.get(incoming?e.source:e.target);let evidence='';
    if(e.category==='merging'||e.category==='dispersing'){
      const before=state.idx.nodes.get(e.source),after=state.idx.nodes.get(e.target),joining=e.category==='merging',anchor=joining?after.ap_id:before.ap_id,window=joining?before.window:after.window,members=joining?e.added_members:e.removed_members;
      evidence=members.map(d=>{let away=0;for(let b=window*6;b<window*6+6;b++){const ap=C.stateAt(state.states[d],b);if(ap!==null&&anchor&&ap!==anchor)away+=5;}return `${esc(d)}: ${away} observed minutes away from the ${joining?'destination':'original'} AP in the ${joining?'previous':'current'} window`;}).join('<br>');}
    return `<div class="event-card"><div style="display:flex;justify-content:space-between;gap:8px">${badge(e.category)}<span class="muted">${incoming?'Incoming':'Outgoing'} link</span></div><p><button class="jump" data-select="${esc(other.snapshot_id)}">${other.start.slice(11,16)} · ${short(other.group_id)} · ${other.size} devices →</button></p>${e.added_members.length?`<p>Added: <span class="mono">${e.added_members.map(esc).join(', ')}</span></p>`:''}${e.removed_members.length?`<p>Removed: <span class="mono">${e.removed_members.map(esc).join(', ')}</span></p>`:''}${evidence?`<p>${evidence}</p>`:''}${e.category==='continuation'?'<p>The roster is unchanged; this does not require an unchanged behavior label.</p>':''}${e.category==='membership_change'?'<p>At least two members overlap, but continuation or supported merging/dispersing does not apply.</p>':''}</div>`;}
  function pairTable(ev){return `<table><thead><tr><th>Device pair</th><th>Window score</th><th>Local shared</th><th>Days / historical support</th></tr></thead><tbody>${ev.pairRows.map(r=>{const p=r.pair;return `<tr><td><span class="mono">${esc(r.source)}<br>${esc(r.target)}</span></td><td>${r.active?Number(r.active[1]).toFixed(3):'No active edge'}<small style="display:block">${r.active?.[2]?'Handoff support':'No local handoff support'}</small></td><td>${r.localShared} min</td><td>${p?`${p.supported_days} days · ${num(p.shared_minutes_in_history??p.shared_minutes_on_supported_days)} min`: 'Missing record'}${state.method==='recurrence'&&p?`<small style="display:block">Spatial ${p.spatial_similarity.toFixed(3)}<br>Temporal ${p.temporal_similarity.toFixed(3)}<br>Context ${p.social_similarity.toFixed(3)}</small>`:p?`<small style="display:block">${p.matched_transitions_on_supported_days} matched handoffs on supported days</small>`:''}</td></tr>`;}).join('')}</tbody></table>`;}
  function renderMethods(){const p=meta.parameters,v=meta.validation;
    $('methodNotes').innerHTML=`<div class="panel" style="margin-bottom:18px"><div class="eyebrow">Reading the evidence</div><h2 style="margin:8px 0">Same group-snapshot graph. Two ways to accept relationships.</h2><p class="muted">A node represents one inferred roster in a half-hour. Directed links connect adjacent snapshots. Devices and APs remain attributes. The viewer reads existing results and does not retrain a model or alter labels.</p></div><div class="method-grid"><div class="panel method-card"><h2>Coordinated movement</h2><p>Accept pairs that change between the same APs at approximately the same time and spend sufficient observed time together.</p><ul><li>At least two matched directed handoffs in a supported day.</li><li>At least ${p.min_shared_minutes} shared binned minutes and overlap of at least 0.4.</li><li>Mean overlap/synchrony score of at least ${p.score_threshold}.</li><li>Active in half-hours with at least three matching bins.</li></ul><p>A relationship can produce standing snapshots during its stationary phases. Stationary-only pairs without handoffs cannot qualify.</p></div><div class="panel method-card"><h2>Recurring co-presence</h2><p>Accept repeated shared presence using spatial, temporal, and surrounding-participant similarity.</p><ul><li>History: current week and ${p.history_weeks-1} preceding calendar weeks.</li><li>At least ${p.recurrence_days} distinct days and ${p.recurrence_minutes} shared binned minutes.</li><li>Mean similarity score of at least ${p.recurrence_threshold}.</li><li>Active only in current-week half-hours with qualifying same-AP co-presence.</li></ul><p>Repeated presence can reveal stationary associations. A shared schedule can also produce recurring co-presence. Walking labels additionally use the movement evidence.</p></div></div><div class="panel"><h2>How the behavior labels are assigned</h2><table><thead><tr><th>Label</th><th>Operational evidence</th></tr></thead><tbody><tr><td>${badge('standing_gathering')}</td><td>All members share one AP in at least three five-minute bins, and every known member state in the window is at that AP.</td></tr><tr><td>${badge('walking_gathering')}</td><td>Every member pair has accepted matched-handoff support in this half-hour. Walking is checked first.</td></tr><tr><td>${badge('unclassified')}</td><td>The roster qualifies, but neither behavior rule passes. The inspector shows common AP time, missingness, and the saved reason.</td></tr><tr><td>${badge('merging')}</td><td>The roster grows and each added member was observed away from the destination AP for at least three bins in the preceding window.</td></tr><tr><td>${badge('dispersing')}</td><td>The roster shrinks and each removed member is observed away from the original AP for at least three bins in the current window.</td></tr><tr><td>${badge('membership_change')}</td><td>Adjacent snapshots share at least two members, but other event criteria are not met.</td></tr><tr><td>${badge('continuation')}</td><td>The roster is exactly the same in consecutive windows. Behavior may change.</td></tr></tbody></table><p class="footnote">Wandering is unsupported. Complete breakup without a surviving two-device group is not labeled as dispersing by this implementation.</p></div><div class="method-grid section-gap"><div class="panel method-card"><h2>What the evidence can establish</h2><p>Wi-Fi association and handoffs are proxies. They do not establish precise physical location, walking speed, friendship, a meeting's purpose, or campus roles. AP names are not verified room semantics.</p><p>Five-minute states are filtered: conflicting associations and insufficient coverage become unknown, and one-bin runs are suppressed. Unknown is not departure. Binned shared minutes do not necessarily describe continuous observed meetings.</p><p>Every pair in a roster must have active accepted support. Strong pair requirements can fragment larger groups. A track is a within-week episode, not a permanent social identity.</p></div><div class="panel method-card"><h2>Coverage and provenance</h2><p>${num(meta.quality.source_rows)} input rows; ${num(meta.quality.valid_interval_rows)} valid intervals. All ${meta.weeks.length} calendar weeks, including empty ones, are available.</p><p>${v?.passed?`The saved structural verification passed for ${num(v.files_checked)} registered files and ${num(v.records_checked)} records.`:'Independent structural verification is not included.'} This checks consistency, not real-world behavioral accuracy.</p><p>Both methods are retrospective. Full-day or full-week screening can use evidence recorded after an early snapshot. Prediction requires a causal recomputation.</p><p>All saved snapshots, events, and accepted pairs are embedded. Full-week filtered histories are included for every device appearing in groups. Raw CSV intervals and rejected candidate pairs remain in the source dataset.</p><details><summary>Dataset fingerprint</summary><pre>${esc(meta.source_manifest_sha256)}</pre></details></div></div>`;}
  function download(name,contents,type){const url=URL.createObjectURL(new Blob([contents],{type})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1500);}
  function exportCsv(){if(!state.data)return;const keys=['snapshot_id','group_id','start','end','category','size','score','observed_percent','ap_id','ap_name','members'];
    const cell=v=>{let s=String(v??'');if(/^[=+@-]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';};
    const rows=state.filtered.map(n=>[n.snapshot_id,n.group_id,n.start,n.end,n.category,n.size,n.score,(100-n.diagnostics.unknown_member_time_percent).toFixed(2),n.ap_id,meta.access_points[n.ap_id]||'',n.members.join('|')]);
    download(`groups-${state.method}-${state.week}.csv`,'\ufeff'+[keys,...rows].map(r=>r.map(cell).join(',')).join('\r\n'),'text/csv;charset=utf-8');toast(`Exported ${num(rows.length)} filtered snapshots.`);}
  function downloadEpisode(){const n=state.idx.nodes.get(state.selected),nodes=state.idx.tracks.get(n.group_id),ids=new Set(nodes.map(x=>x.snapshot_id));
    const edges=state.data.edges.filter(e=>ids.has(e.source)||ids.has(e.target)),contextIds=new Set(edges.flatMap(e=>[e.source,e.target]).filter(id=>!ids.has(id)));
    const context=[...contextIds].map(id=>state.idx.nodes.get(id)),members=new Set([...nodes,...context].flatMap(x=>x.members));
    const payload={week:state.week,method:state.method,group_id:n.group_id,source_manifest_sha256:meta.source_manifest_sha256,nodes,
      temporal_edges:edges,context_nodes:context,
      member_states:Object.fromEntries([...members].map(d=>[d,state.states[d]])),pair_evidence:state.data.pairs.filter(p=>members.has(p.source)&&members.has(p.target))};
    download(`episode-${state.method}-${state.week}-${short(n.group_id)}.json`,JSON.stringify(payload,null,2),'application/json');}
  function step(delta){const n=state.idx.nodes.get(state.selected),track=state.idx.tracks.get(n.group_id),i=track.indexOf(n)+delta;if(i<0||i>=track.length){stop();return;}selectSnapshot(track[i].snapshot_id);}
  document.addEventListener('click',event=>{const t=event.target.closest('button,[data-select]');if(!t)return;
    if(t.dataset.view){showView(t.dataset.view);return;}
    if(t.dataset.week){$('week').value=t.dataset.week;loadWeek();return;}
    if(t.dataset.event){showView('explore');resetControls();$('event').value=t.dataset.event;applyFilters();return;}
    if(t.dataset.open){showView('explore');resetControls();applyFilters(false);selectSnapshot(t.dataset.open,true);return;}
    if(t.dataset.select){selectSnapshot(t.dataset.select);return;}
    if(t.dataset.window!==undefined){state.window=Number(t.dataset.window);state.page=0;applyFilters();return;}
    switch(t.id){case 'jumpExplore':showView('explore');break;case 'resetFilters':resetControls();applyFilters();break;
      case 'clearTime':state.window=null;applyFilters();break;case 'prevPage':state.page--;renderResults();break;case 'nextPage':state.page++;renderResults();break;
      case 'findLarger':showView('explore');resetControls();$('size').value='3';applyFilters();break;case 'exportCsv':exportCsv();break;
      case 'stepBack':stop();step(-1);break;case 'stepNext':stop();step(1);break;
      case 'play':if(state.timer)stop();else{const n=state.idx.nodes.get(state.selected),tr=state.idx.tracks.get(n.group_id);if(tr.length<2)return;if(n===tr.at(-1))selectSnapshot(tr[0].snapshot_id);state.timer=setInterval(()=>step(1),1000);$('play').textContent='Pause ❚❚';}break;
      case 'historyEpisode':renderHistory(false);break;case 'historyDay':renderHistory(true);break;case 'downloadEpisode':downloadEpisode();break;
      case 'copyLink':if(navigator.clipboard?.writeText)navigator.clipboard.writeText(location.href).then(()=>toast('Selection link copied.'),()=>toast('Copy the address bar to share this selection.'));else toast('Copy the address bar to share this selection.');break;
    }
  });
  document.addEventListener('keydown',event=>{const t=event.target.closest('.timeline-node');if(t&&(event.key==='Enter'||event.key===' ')){event.preventDefault();selectSnapshot(t.dataset.select);}});
  for(const id of ['behavior','size','event','day','quality','score','sort'])$(id).addEventListener('change',()=>{state.page=0;applyFilters();});
  let searchTimer;$('search').addEventListener('input',()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>{state.page=0;applyFilters();},180);});
  for(const id of ['week','method'])$(id).addEventListener('change',()=>loadWeek());
  $('week').innerHTML=meta.weeks.map(w=>`<option value="${w.week}">Week of ${dateLabel(w.week)} ${w.week.slice(0,4)}</option>`).join('');
  const params=new URLSearchParams(location.hash.slice(1));if(meta.weeks.some(w=>w.week===params.get('week')))state.week=params.get('week');else if(!meta.weeks.some(w=>w.week===state.week))state.week=meta.weeks[0].week;
  if(['movement','recurrence'].includes(params.get('method')))state.method=params.get('method');$('week').value=state.week;$('method').value=state.method;
  if(params.has('snapshot'))showView('explore');loadWeek(params.get('snapshot'));
})();
