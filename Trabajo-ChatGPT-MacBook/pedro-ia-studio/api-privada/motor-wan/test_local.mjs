import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFile, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { spawn, execFileSync } from 'node:child_process';
import { promisify } from 'node:util';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import api from '../worker.mjs';
const db=new DatabaseSync(':memory:');
db.exec(await readFile(new URL('../schema.sql',import.meta.url),'utf8'));
const DB={prepare(s){return{bind(...args){return{first:async()=>db.prepare(s).get(...args)??null,all:async()=>({results:db.prepare(s).all(...args)}),run:async()=>db.prepare(s).run(...args)}}}}};
const files=new Map(),ASSETS={
 async put(key,data,{httpMetadata}){files.set(key,{body:new Uint8Array(await new Response(data).arrayBuffer()),httpMetadata})},
 async get(key){return files.get(key)},async delete(key){files.delete(key)}
};
const env={DB,ASSETS,STUDIO_TOKEN:crypto.randomUUID()+crypto.randomUUID(),RENDER_TOKEN:crypto.randomUUID()+crypto.randomUUID()};
const server=createServer(async(req,res)=>{
 try{
 const bufs=[];for await(const b of req)bufs.push(b);
 const response=await api.fetch(new Request('http://127.0.0.1'+req.url,{method:req.method,headers:req.headers,body:['GET','HEAD'].includes(req.method)?undefined:Buffer.concat(bufs)}),env);
 res.writeHead(response.status,Object.fromEntries(response.headers));res.end(Buffer.from(await response.arrayBuffer()));
 }catch(e){console.error(e.message);res.writeHead(500);res.end();}
});
const dir=await mkdtemp(join(tmpdir(),'pedro-wan-test-'));
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const base='http://127.0.0.1:'+server.address().port;
const owner=(path,body,rest={})=>fetch(base+path,{headers:{Authorization:'Bearer '+env.STUDIO_TOKEN,'Content-Type':'application/json',...rest},method:body?'POST':'GET',body:body?JSON.stringify(body):undefined});
try{
 let x=await owner('/v1/projects',{title:'Prueba aislada'});assert.equal(x.status,201);const project=(await x.json()).id;
 x=await owner('/v1/jobs',{project_id:project,scene:'Muestra de transporte',kind:'video',brief:'Prueba de transporte sin modelo.'},{'Idempotency-Key':'fixture-scene-001'});
 assert.equal(x.status,202);const job=(await x.json()).id;
 const fixture=join(dir,'fixture.mp4');
 execFileSync('ffmpeg',['-v','error','-f','lavfi','-i','testsrc2=size=160x288:rate=24','-t','1','-c:v','libx264','-pix_fmt','yuv420p',fixture]);
 const helper="import os,shutil;from consumer import api_client,run_once;call=api_client(os.environ['TEST_URL'],os.environ['TEST_TOKEN'],permit_loopback=True);print(run_once(call,lambda p,o:shutil.copyfile(os.environ['TEST_CLIP'],o)));print(run_once(call,lambda p,o:None))";
 const child=spawn('python3',['-c',helper],{env:{...process.env,TEST_URL:base,TEST_TOKEN:env.RENDER_TOKEN,TEST_CLIP:fixture},stdio:['ignore','pipe','pipe']});
 let out='', errors='';child.stdout.on('data',b=>out+=b);child.stderr.on('data',b=>errors+=b);
 assert.equal(await new Promise(r=>child.on('close',r)),0,errors);
 assert.ok(out.includes('listo: '+job));assert.ok(out.includes('sin trabajos'));
 const state=await (await owner('/v1/jobs/'+job)).json();assert.equal(state.status,'ready');assert.equal(state.source,'rendered');
 const video=await owner('/v1/jobs/'+job+'/result');assert.equal(video.status,200);
 const checked=join(dir,'download.mp4');await writeFile(checked,new Uint8Array(await video.arrayBuffer()));
 execFileSync('ffmpeg',['-v','error','-xerror','-i',checked,'-f','null','-']);
 assert.equal(await (await fetch(base+'/v1/jobs/'+job+'/result')).status,401);
 console.log('OK: API real del repositorio + SQLite de prueba, transporte HTTP, MP4 comprobado y recuperado. El vídeo de prueba es sintético (testsrc2), no fue generado por Wan.');
}finally{server.close();db.close();await rm(dir,{recursive:true,force:true});}
