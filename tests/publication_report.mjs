import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,readdirSync,statSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {createWorker} from '../worker.mjs';
const [candidate,oracleLog,output,referenceDir]=process.argv.slice(2);
assert.ok(candidate&&oracleLog&&output,'Usage: node tests/publication_report.mjs JSON ORACLE_LOG REPORT');
const bytes=readFileSync(candidate);
const sha256=x=>createHash('sha256').update(x).digest('hex');
assert.ok(bytes.length<=16*1024*1024,'Candidate exceeds Worker body limit');
const data=JSON.parse(bytes.toString('utf8'));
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
  const tag=res.headers.get('ETag');
  assert.ok(tag);
  const conditional=await worker.fetch(new Request(req,{headers:{'X-API-Key':env.API_KEY,'If-None-Match':tag}}),env);
  assert.equal(conditional.status,304);
  assert.equal((await conditional.arrayBuffer()).byteLength,0);
  assert.equal(upstreamRequests,1,'Unchanged local memo should not reload origin');
  const result={report_version:3,verification_status:'passed',sha256:sha256(bytes),bytes:bytes.length,
    checked_at:data.checked_at??data.updated_at,source:data.source,currency:data.currency,counts:data.counts,
    price_revision:res.headers.get('X-Price-Revision'),metadata_revision:res.headers.get('X-Metadata-Revision'),
    etag:tag,schema_version:res.headers.get('X-Schema-Version'),formula_version:res.headers.get('X-Formula-Version'),
    api_version:res.headers.get('X-API-Version'),worker_version:res.headers.get('X-Worker-Version'),
    item_verification:item,trade_verification:trade,worker_body_sha256:sha256(body),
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
