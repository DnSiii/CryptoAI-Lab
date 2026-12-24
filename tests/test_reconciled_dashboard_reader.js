const fs=require("fs"),vm=require("vm"),assert=require("assert"),crypto=require("crypto");
const code=fs.readFileSync("dashboard/paper_classic.js","utf8");
const cutoff="2026-12-24T15:00:00+00:00",commit="a".repeat(40),release="fixture-1";
const ledger={mode:"PAPER_ONLY",latest_data_timestamp:cutoff,decisions:[]};
const body=Buffer.from(JSON.stringify(ledger)),digest=crypto.createHash("sha256").update(body).digest("hex");
const manifestHash="b".repeat(64);
const context={console:{warn(){}},document:{addEventListener(){}},crypto:crypto.webcrypto,TextDecoder,
  state:{data:{generatedAt:"fixture",runtime:{reconciliation:{status:"ACTIVE_RECONCILED",release_id:release,source_commit:commit,
  manifest_sha256:manifestHash,candidate_through:cutoff,views:{v13:{path:"reports/reconciled-v1/active/views/paper_v13_ledger.json",sha256:digest}}}},
  paper:{engines:{v13:{latest:cutoff}}}}}};
let pointer={status:"ACTIVE",release_id:release,manifest_sha256:manifestHash,candidate_through:cutoff};
let bytes=body;let hits=[];
context.fetch=async url=>{
  hits.push(url);
  if(url.includes("active.json"))return pointer?{ok:true,status:200,json:async()=>pointer}:{ok:false,status:404};
  return{ok:true,status:200,json:async()=>JSON.parse(bytes),arrayBuffer:async()=>bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)};
};
vm.createContext(context);vm.runInContext(code,context);
const load=()=>vm.runInContext('pcLoadLedger("v13")',context);
(async()=>{
  assert.deepStrictEqual(JSON.parse(JSON.stringify(await load())),ledger);
  assert(hits.some(x=>x.includes(commit+"/reports/reconciled-v1/active/views/paper_v13_ledger.json")));
  pointer.status="SUSPENDED";assert.strictEqual(await load(),null);
  pointer.status="ACTIVE";pointer.release_id="other";assert.strictEqual(await load(),null);
  pointer.release_id=release;context.state.data.runtime.reconciliation.source_commit="c".repeat(40);bytes=Buffer.from(JSON.stringify({...ledger,malicious:1}));
  assert.strictEqual(await load(),null);bytes=body;
  context.state.data.runtime.reconciliation={status:"LEGACY_NOT_RECONCILED"};
  assert.strictEqual(await load(),null);pointer=null;
  assert.deepStrictEqual(JSON.parse(JSON.stringify(await load())),ledger);
  console.log("PASS browser fixture: immutable active view hash, suspend/cache, mismatched pointer, tampered bytes, no unsafe legacy fallback, pre-activation legacy only.");
})().catch(e=>{console.error(e);process.exitCode=1});
