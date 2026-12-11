import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFile,mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import api from './worker.mjs';
const temp=await mkdtemp(join(tmpdir(),'pedro-api-'));
let raw=new DatabaseSync(join(temp,'jobs.sqlite'));
const db={prepare(sql){return {bind(...params){return {first:async()=>raw.prepare(sql).get(...params)??null,all:async()=>({results:raw.prepare(sql).all(...params)}),run:async()=>raw.prepare(sql).run(...params)}}}}};
const objects=new Map(), ASSETS={
 async put(k,stream,{httpMetadata}){objects.set(k,{bytes:new Uint8Array(await new Response(stream).arrayBuffer()),httpMetadata})},
 async get(k){const a=objects.get(k);return a&&{body:a.bytes,httpMetadata:a.httpMetadata}},
 async delete(k){objects.delete(k)}
};
const kv={async put(key,body,{metadata}){objects.set(key,{body:new Uint8Array(body),metadata});},
 async getWithMetadata(key,{type}){assert.equal(type,'stream');const a=objects.get(key);return a?{value:new Response(a.body).body,metadata:a.metadata}:{value:null,metadata:null};},
 async delete(key){objects.delete(key);}};
const env={DB:db,...(process.env.TEST_KV?{VIDEOS:kv}:{ASSETS}),STUDIO_TOKEN:crypto.randomUUID()+crypto.randomUUID(),RENDER_TOKEN:crypto.randomUUID()+crypto.randomUUID()};
const sha=x=>createHash('sha256').update(x).digest('hex');
const req=(path,method='GET',data,extra={},token=env.STUDIO_TOKEN)=>api.fetch(new Request('https://studio.example'+path,{method,headers:{authorization:'Bearer '+token,...(data&&!(data instanceof Uint8Array)?{'content-type':'application/json'}:{}),...extra},body:data instanceof Uint8Array?data:data===undefined?undefined:JSON.stringify(data)}),env);
try{
 raw.exec('PRAGMA foreign_keys=ON;'+await readFile(new URL('./schema.sql',import.meta.url),'utf8'));
 assert.equal((await req('/health','GET',undefined,{},'')).status,200);
 assert.equal((await req('/v1/projects','POST',{title:'No'},{} ,'incorrect')).status,401);
 assert.equal((await req('/v1/projects','POST',{title:'No'},{} ,env.RENDER_TOKEN)).status,404);
 const projectResponse=await req('/v1/projects','POST',{title:'El sobrino de Pablo'});
 assert.equal(projectResponse.status,201);
 const project=(await projectResponse.json()).id;
 const mk=(scene,idem)=>req('/v1/jobs','POST',{project_id:project,scene,kind:'video',brief:scene},{'idempotency-key':idem});
 const arrival=await (await mk('Llegada a la fortaleza','fortaleza-0001')).json();
 assert.equal(arrival.status,'pending');
 assert.equal((await (await mk('Llegada a la fortaleza','fortaleza-0001')).json()).id,arrival.id);
 assert.equal((await mk('Otra escena','fortaleza-0001')).status,409);
 assert.equal((await req('/v1/jobs/'+arrival.id+'/result')).status,409);
 const departure=await (await mk('Salida de Pablo','salida-000001')).json();
 const source=await readFile(process.argv[2]);
 if(process.env.TEST_KV){
  const bad=(length)=>req('/v1/jobs/'+departure.id+'/result','PUT',source,{'content-type':'video/mp4','content-length':length,'x-source':'imported'});
  assert.equal((await bad(9*1024*1024)).status,400);assert.equal((await bad(source.length-1)).status,400);assert.equal(objects.size,0);
 }
 const up=await req('/v1/jobs/'+departure.id+'/result','PUT',source,{'content-type':'video/mp4','content-length':source.length,'x-source':'imported'});
 assert.equal(up.status,200); assert.equal((await up.json()).source,'imported');
 assert.equal((await req('/v1/jobs/'+departure.id+'/result','GET',undefined,{},env.RENDER_TOKEN)).status,404);
 const download=await req('/v1/jobs/'+departure.id+'/result');
 assert.equal(download.status,200);
 assert.equal(sha(Buffer.from(await download.arrayBuffer())),sha(source));
 raw.close();
 raw=new DatabaseSync(join(temp,'jobs.sqlite'));
 const p=await (await req('/v1/projects/'+project)).json();
 assert.equal(p.jobs.find(x=>x.id===arrival.id).status,'pending');
 assert.equal(p.jobs.find(x=>x.id===departure.id).status,'ready');
 const leaseResponse=await req('/v1/worker/claim','POST',{kind:'video'},{},env.RENDER_TOKEN);
 assert.equal(leaseResponse.status,200);
 assert.equal((await leaseResponse.json()).id,arrival.id);
 assert.equal((await req('/v1/worker/claim','POST',{kind:'video'},{},env.RENDER_TOKEN)).status,204);
 assert.equal((await req('/v1/jobs/'+arrival.id+'/result','PUT',source,{'content-type':'video/mp4','content-length':source.length,'x-job-lease':'invalid'},env.RENDER_TOKEN)).status,409);
 console.log('OK: auth, permisos, idempotencia, cola sin GPU, persistencia, reclamo único y MP4 recuperado byte por byte:',source.length,'bytes');
}finally{raw.close();await rm(temp,{recursive:true,force:true});}
