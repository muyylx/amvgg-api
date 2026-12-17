import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,readdirSync,statSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {createWorker} from '../worker.mjs';
const [candidate,oracleLog,output,referenceDir,published]=process.argv.slice(2);
assert.ok(published,"RP publication path required");
assert.ok(candidate&&oracleLog&&output,'Usage: node tests/publication_report.mjs JSON ORACLE_LOG REPORT');
const sourceBytes=readFileSync(candidate);
const bytes=readFileSync(published);
const sha256=x=>createHash('sha256').update(x).digest('hex');
assert.ok(bytes.length<=16*1024*1024,'Candidate exceeds Worker body limit');
const data=JSON.parse(sourceBytes.toString('utf8'));
const publicData=JSON.parse(bytes.toString('utf8'));
const {projectRidePotion,validateRidePotion}=await import('../rp_schema.mjs');
assert.ok(validateRidePotion(publicData));
assert.deepEqual(publicData,projectRidePotion(data),'Published RP catalog differs from verified source projection');
const text=readFileSync(oracleLog,'utf8');
const getLine=(label,required=false)=>{
  const lines=text.split(/\r?\n/).filter(x=>x.startsWith(label+' '));
  if(required)assert.equal(lines.length,1,'Missing or duplicate '+label+' result');
  return lines.length?JSON.parse(lines.at(-1).slice(label.length+1)):null;
};
const item=getLine('ITEM_PARITY')??getLine('ORIGINAL_ITEM_PARITY',true);
assert.equal(item.mismatch,0);
const trade=getLine('PARITY_STRESS')??getLine('ORIGINAL_TRADE_COMPONENTS');
if(trade){
  for(const k of ['displayMismatch','rawSumMismatch','rawFrostMismatch','sequentialBinary64TotalMismatch'])
    if(k in trade)assert.equal(trade[k],0,k);
}
const evidence=referenceDir?{
  sources:Object.fromEntries(readdirSync(referenceDir).filter(n=>/\.(rsc|js)$/.test(n)&&statSync(join(referenceDir,n)).isFile()).sort().map(n=>[n,sha256(readFileSync(join(referenceDir,n)))])),
  items_sha256:sha256(readFileSync(join(referenceDir,'items.json'))),
  item_records:JSON.parse(readFileSync(join(referenceDir,'items.json'),'utf8')).records.length,
  item_artifact:'verified-items-'+(process.env.GITHUB_RUN_ID??'local'),
  source_consistency_retries:readFileSync(join(referenceDir,'scraper.log'),'utf8').split(/\r?\n/).filter(x=>x.includes('Source pages disagree; retrying complete snapshot')).length
}:null;
if(evidence){assert.equal(evidence.item_records,item.checks);assert.equal(trade?.trades,100000,'Publication must verify the exact candidate with 100000 trades');}

 // Currency publication is fail-closed: schema, source oracle and conversion contract.
 assert.equal(data.schema_version,'2.1','Unsupported catalog schema');
 assert.ok(typeof data.formula_version==='string' && data.formula_version.length>0);
 for(const key of ['updated_at','checked_at','data_updated_at']){
   assert.ok(typeof data[key]==='string' && Number.isFinite(Date.parse(data[key])),key+' invalid');
   assert.ok(Date.parse(data[key])<=Date.now()+120000,key+' in future');
 }
 assert.equal(data.updated_at,data.checked_at);
 assert.ok(Date.parse(data.data_updated_at)<=Date.parse(data.checked_at));
 assert.ok(referenceDir && evidence,'Current source evidence required');
 assert.equal(data.currency.base,'Baseless');
 assert.deepEqual(Object.keys(data.currency.units_per_baseless).sort(),['Baseless','Frost','Ride Potion']);
 assert.deepEqual(data.currency.units_per_baseless,item.currency,'Source currency oracle mismatch');
 assert.equal(data.currency.units_per_baseless.Baseless,1);
 assert.equal(data.currency.units_per_baseless.Frost,1/data.currency.frost_in_baseless,'Frost reciprocal mismatch');
 assert.equal(data.calculation.ride_potion_total,'sum_baseless_then_convert_and_round');
 assert.equal(trade.sequentialBinary64TotalMismatch,0);
 assert.equal(trade.displayMismatch,0);
 // Code pushes must preserve pet data except for the exact reviewed migration below.
 // Scheduled/manual catalog refreshes keep the existing source-price update policy.
 if(process.env.GITHUB_EVENT_NAME==='push'){
   const previous=JSON.parse(readFileSync(new URL('../.verification/source-values.json',import.meta.url),'utf8'));
   const sourcePets=rows=>rows.map(row=>{
     const copy={...row};
     for(const key of ['ride_potion_value','ride_potion_forms'])delete copy[key];
     return copy;
   }).sort((a,b)=>String(a.id).localeCompare(String(b.id)));
   // 2026-12-17: the calculator release added groups 100–102 and repriced pets.
   // Pin both snapshots. Any other change still requires a scheduled/manual refresh.
   const before=sha256(JSON.stringify(sourcePets(previous.pets)));
   const after=sha256(JSON.stringify(sourcePets(data.pets)));
   if(before!==after){
     assert.equal(before,'d5418ed7b52a3f250d869ca71f1d7ffe4055f849200df8278b62fa0c28758e8e','Unexpected migration source');
     assert.equal(after,'60fd61d2e489700690c5a0057d89963a33a3d8f53fcee6d89b03d55f15a077c7','Unreviewed pet changes on push');
   }
 }
 
const originalFetch=globalThis.fetch;
let upstreamRequests=0;
try{
  globalThis.fetch=async()=>{upstreamRequests++;return new Response(bytes,{headers:{ETag:'"audit-fixture"'}});};
  const worker=createWorker(),env={API_KEY:'ci-fixture-only'};
  const req=new Request('https://audit.invalid/values',{headers:{'X-API-Key':env.API_KEY}});
  const res=await worker.fetch(req,env);
  assert.equal(res.status,200);
  const body=Buffer.from(await res.arrayBuffer());
  assert.equal(sha256(body),sha256(bytes),'Worker did not return exact verified file bytes');
  assert.equal(res.headers.get('X-Schema-Version'),publicData.schema_version,'Worker schema mismatch');
  assert.equal(res.headers.get('X-Formula-Version'),data.formula_version,'Worker formula mismatch');
  for(const header of ['X-Price-Revision','X-Metadata-Revision'])assert.match(res.headers.get(header)??'',/^[a-f0-9]{64}$/i,header);
  const tag=res.headers.get('ETag');
  assert.ok(tag);
  const conditional=await worker.fetch(new Request(req,{headers:{'X-API-Key':env.API_KEY,'If-None-Match':tag}}),env);
  assert.equal(conditional.status,304);
  assert.equal((await conditional.arrayBuffer()).byteLength,0);
  assert.equal(upstreamRequests,1,'Unchanged local memo should not reload origin');
  const result={report_version:3,verification_status:'passed',sha256:sha256(bytes),bytes:bytes.length,
    checked_at:data.checked_at??data.updated_at,source:publicData.source,currency:publicData.currency,counts:publicData.counts,verified_source_sha256:sha256(sourceBytes),
    price_revision:res.headers.get('X-Price-Revision'),metadata_revision:res.headers.get('X-Metadata-Revision'),
    etag:tag,schema_version:res.headers.get('X-Schema-Version'),formula_version:res.headers.get('X-Formula-Version'),
    api_version:res.headers.get('X-API-Version'),worker_version:res.headers.get('X-Worker-Version'),
    item_verification:item,trade_verification:trade,worker_body_sha256:sha256(body),
    currency_verification:{status:'passed',schema:'3.0',exact_source_rates:true,rp_projection_verified:true,exact_candidate_worker_bytes:true,conversion_scope:'source_oracle_and_documented_aggregation',live_ui_parity:'not_verified'},
    verification_coverage:{individual_prices:'passed',trade_components:trade?'passed':'not_run',
      extended_100000_trade_audit:trade?.trades===100000?'passed':'not_run',
      extended_audit_on_same_candidate:trade?.trades===100000,
      worker_mock_origin:'passed',worker_live_authenticated:'not_run',original_ui_profit_wfl:'not_verified'},
    evidence,worker_source_sha256:sha256(readFileSync(new URL('../worker.mjs',import.meta.url))),
    scope:'Exact verified candidate bytes through repository Worker with mocked origin; not a live authenticated HTTP request',
    ui_profit_and_wfl:'not_independently_verified',run_id:process.env.GITHUB_RUN_ID??null,
    generator_commit:process.env.GITHUB_SHA??null};
  writeFileSync(output,JSON.stringify(result,null,2)+'\n');
  console.log('PUBLICATION_SHA256 '+result.sha256+' price_revision='+result.price_revision);
}finally{globalThis.fetch=originalFetch;}
