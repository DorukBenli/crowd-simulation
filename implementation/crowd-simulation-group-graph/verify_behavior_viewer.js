/* Verify the generated offline report against its saved source evidence.
   Run: node implementation/crowd-simulation-group-graph/verify_behavior_viewer.js
   Node built-ins only; does not modify the dataset. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),crypto=require('node:crypto');
const C=require('./behavior_viewer.js');
const report=path.resolve(process.argv[2]||path.join(__dirname,'output/group-behavior.html'));
const dataset=path.resolve(process.argv[3]||path.join(__dirname,'output/full-graph'));
const read=p=>fs.readFileSync(p),sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const html=read(report).toString('utf8'),build=JSON.parse(read(report.replace(/\.html$/i,'.build.json')));
const manifest=JSON.parse(read(path.join(dataset,'manifest.json')));
const meta=JSON.parse(html.match(/<script id="metadata" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const chunks=new Map([...html.matchAll(/<script type="application\/octet-stream" id="data-([^"]+)">([^<]+)<\/script>/g)].map(m=>[m[1],m[2]]));
const unpack=key=>JSON.parse(zlib.gunzipSync(Buffer.from(chunks.get(key),'base64')).toString('utf8'));
const records=p=>zlib.gunzipSync(read(p)).toString('utf8').split('\n').filter(Boolean).map(JSON.parse);
assert.equal(sha(read(report)),build.sha256,'Report checksum');
assert.equal(sha(read(path.join(dataset,'manifest.json'))),meta.source_manifest_sha256,'Source manifest');
assert.equal(meta.source_manifest_sha256,build.source_manifest_sha256);
for(const [name,digest] of Object.entries(build.assets))assert.equal(sha(read(path.join(__dirname,name))),digest,'Built asset: '+name);
for(const file of build.source_files_checked)assert.equal(sha(read(path.join(dataset,file.path))),file.sha256,'Unmodified source: '+file.path);
assert.equal(chunks.size,manifest.weeks.length*3);
assert.deepEqual(meta.totals,manifest.totals);
assert(!html.includes('__META__')&&!html.includes('__CHUNKS__')&&!html.includes('__APP__'));
assert(!/<(?:script|link)[^>]+(?:src|href)\s*=\s*["']https?:/i.test(html),'No external assets');
const totals={snapshots:0,events:0,pairs:0,labels_reproduced:0,filters_checked:0};
const defaults={behavior:'all',event:'all',size:2,score:0,day:'all',quality:'all',search:'',window:null};
for(const week of manifest.weeks){
  const states=unpack(week.week+'-states'),needed=new Set();
  for(const method of ['movement','recurrence']){
    const data=unpack(week.week+'-'+method),idx=C.index(data);
    for(const [kind,key] of [['snapshots','nodes'],['events','edges'],['pairs','pairs']]){
      const saved=records(path.join(dataset,'weeks',week.week,`${method}_${kind}.jsonl.gz`));
      assert.deepEqual(data[key],saved,`${week.week}/${method}/${kind}: exact saved records`);
    }
    const stats=C.stats(data.nodes,data.edges),expected=week.methods[method];
    assert.equal(stats.snapshots,expected.snapshots);assert.equal(stats.tracks,expected.tracks);
    assert.deepEqual(stats.categories,expected.categories);assert.deepEqual(stats.events,expected.events);
    totals.snapshots+=data.nodes.length;totals.events+=data.edges.length;totals.pairs+=data.pairs.length;
    for(const n of data.nodes){
      n.members.forEach(d=>needed.add(d));
      const e=C.evidence(n,idx,states);
      assert(e.allPairs,n.snapshot_id+': every member pair accepted in this window');
      assert.equal(e.expected,n.category,n.snapshot_id+': behavior reconstructed from observations');
      assert(Math.abs(e.coverage-(100-n.diagnostics.unknown_member_time_percent))<=0.051,n.snapshot_id+': observed fraction');
      assert.equal([...e.common.values()].reduce((a,b)=>a+b,0)*5,n.diagnostics.all_member_shared_minutes);
      totals.labels_reproduced++;
    }
    for(const category of ['standing_gathering','walking_gathering','unclassified']){
      const filtered=C.filter(data.nodes,{...defaults,behavior:category},idx,meta.access_points);
      assert.equal(filtered.length,expected.categories[category]||0);totals.filters_checked++;
    }
    for(const category of ['merging','dispersing','membership_change','continuation']){
      const ids=new Set(data.edges.filter(e=>e.category===category).flatMap(e=>[e.source,e.target]));
      const filtered=C.filter(data.nodes,{...defaults,event:category},idx,meta.access_points);
      assert.deepEqual(new Set(filtered.map(n=>n.snapshot_id)),ids);totals.filters_checked++;
    }
    const sample=data.nodes.find(n=>n.size>=3)||data.nodes[0];
    if(sample){
      const exact=C.filter(data.nodes,{...defaults,search:sample.snapshot_id,day:Math.floor(sample.window/48),window:sample.window,size:sample.size,score:sample.score},idx,meta.access_points);
      assert.deepEqual(exact,[sample]);totals.filters_checked++;
      const member=sample.members[0];
      assert.deepEqual(C.filter(data.nodes,{...defaults,search:member},idx,meta.access_points),data.nodes.filter(n=>n.members.includes(member)));totals.filters_checked++;
      const track=idx.tracks.get(sample.group_id);
      for(let i=1;i<track.length;i++)assert.equal(track[i].window,track[i-1].window+1,'Episode is contiguous');
    }
    assert.equal(C.filter(data.nodes,{...defaults,search:'NO_SUCH_DEVICE'},idx,meta.access_points).length,0);
  }
  assert.deepEqual(new Set(Object.keys(states)),needed,'Only relevant members embedded');
  for(const row of records(path.join(dataset,'weeks',week.week,'states.jsonl.gz'))){
    if(needed.has(row.id))assert.deepEqual(states[row.id],row.runs,'Exact filtered state history: '+row.id);
  }
}
assert.equal(C.stateAt([[0,2,'ap-a'],[2,5,null],[5,9,'ap-b']],2),null,'Unknown at boundary');
assert.equal(C.stateAt([[0,2,'ap-a'],[2,5,null],[5,9,'ap-b']],5),'ap-b','New run at boundary');
assert.equal(C.stateAt([[0,2,'ap-a']],2),null,'Exclusive end');
console.log(JSON.stringify({passed:true,weeks:manifest.weeks.length,partitions:manifest.weeks.length*2,...totals,source_checksums:build.source_files_checked.length},null,2));
