const headers={"cache-control":"no-store","x-content-type-options":"nosniff"};
const json=(data,status=200)=>Response.json(data,{status,headers});
const clean=(s,max)=>typeof s==="string"&&s.trim().length>0&&s.length<=max;
const tokenOk=async (given,expected)=>{
 if(!given||!expected||expected.length<32)return false;
 const dig=async x=>new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(x)));
 const [a,b]=await Promise.all([dig(given),dig(expected)]);
 return !a.reduce((v,x,i)=>v|(x^b[i]),0);
};
export default {async fetch(req,env){
 const url=new URL(req.url), path=url.pathname;
 const assets=env.ASSETS||kvAssets(env.VIDEOS);
 if(path==="/health"&&req.method==="GET")return json({ok:true,service:"pedro-ia-studio",storage_configured:Boolean(assets)});
 const auth=req.headers.get("authorization")||"";
 const given=auth.startsWith("Bearer ")?auth.slice(7):"";
 const owner=await tokenOk(given,env.STUDIO_TOKEN);
 const worker=!owner&&await tokenOk(given,env.RENDER_TOKEN);
 if(!owner&&!worker)return json({error:"No autorizado"},401);
 const method=req.method;
 const maxFile=env.ASSETS?50*1024*1024:8*1024*1024;
 const p=path.match(/^\/v1\/projects\/([\w-]{1,60})$/);
 const j=path.match(/^\/v1\/jobs\/([\w-]{1,60})(\/result)?$/);
 try{
  if(method==="POST"&&path==="/v1/projects"&&owner){
   const b=await body(req);
   if(!clean(b.title,160))return json({error:"Título inválido"},400);
   const id=crypto.randomUUID();
   await env.DB.prepare("INSERT INTO projects(id,title) VALUES(?,?)").bind(id,b.title.trim()).run();
   return json({id,title:b.title.trim()},201);
  }
  if(method==="GET"&&p&&owner){
   const project=await env.DB.prepare("SELECT * FROM projects WHERE id=?").bind(p[1]).first();
   if(!project)return json({error:"Proyecto inexistente"},404);
   const {results:jobs}=await env.DB.prepare("SELECT id,scene,kind,status,created_at FROM jobs WHERE project_id=? ORDER BY created_at,id").bind(p[1]).all();
   return json({project,jobs});
  }
  if(method==="POST"&&path==="/v1/jobs"&&owner){
   const b=await body(req);
   if(!clean(b.project_id,60)||!clean(b.scene,160)||!clean(b.brief,6000)||!["video","narracion","musica"].includes(b.kind))return json({error:"Escena, proyecto, tipo o instrucciones inválidos"},400);
   const key=req.headers.get("idempotency-key");
   if(!key||!/^[a-zA-Z0-9_.-]{8,100}$/.test(key))return json({error:"Idempotency-Key inválida"},400);
   const old=await env.DB.prepare("SELECT * FROM jobs WHERE idem=?").bind(key).first();
   if(old)return old.project_id===b.project_id&&old.scene===b.scene&&old.brief===b.brief&&old.kind===b.kind?json(jobView(old)):json({error:"La clave ya se usó para otro trabajo"},409);
   if(!await env.DB.prepare("SELECT id FROM projects WHERE id=?").bind(b.project_id).first())return json({error:"Proyecto inexistente"},404);
   const id=crypto.randomUUID();
   const row=await env.DB.prepare("INSERT INTO jobs(id,project_id,scene,kind,brief,idem) VALUES(?,?,?,?,?,?) ON CONFLICT(idem) DO NOTHING RETURNING *").bind(id,b.project_id,b.scene,b.kind,b.brief,key).first();
   if(row)return json(jobView(row),202);
   const same=await env.DB.prepare("SELECT * FROM jobs WHERE idem=?").bind(key).first();
   return same&&same.project_id===b.project_id&&same.scene===b.scene&&same.brief===b.brief&&same.kind===b.kind?json(jobView(same)):json({error:"La clave ya se usó para otro trabajo"},409);
  }
  if(method==="POST"&&path==="/v1/worker/claim"&&worker){
   const b=await body(req);if(!["video","narracion","musica"].includes(b.kind))return json({error:"Tipo inválido"},400);
   const lease=crypto.randomUUID();
   const row=await env.DB.prepare("UPDATE jobs SET status='processing',lease=?, lease_until=unixepoch()+3600 WHERE id=(SELECT id FROM jobs WHERE kind=? AND (status='pending' OR (status='processing' AND lease_until<unixepoch())) ORDER BY created_at,id LIMIT 1) RETURNING *").bind(lease,b.kind).first();
   return row?json({...jobView(row),lease}):new Response(null,{status:204,headers});
  }
  if(j){
   const row=await env.DB.prepare("SELECT * FROM jobs WHERE id=?").bind(j[1]).first();
   if(!row)return json({error:"Trabajo inexistente"},404);
   if(method==="GET"&&!j[2]&&owner)return json(jobView(row));
   if(method==="PUT"&&j[2]&&(worker||owner)){
    if(!assets)return json({error:"Almacenamiento privado no configurado"},503);
    const imported=owner&&row.status==="pending"&&req.headers.get("x-source")==="imported";
    const generated=worker&&row.status==="processing"&&row.lease_until>=Math.floor(Date.now()/1000)&&row.lease===req.headers.get("x-job-lease");
    if(!imported&&!generated)return json({error:"El trabajo no admite esta entrega"},409);
    const type=(req.headers.get("content-type")||"").split(";")[0];
    const allowed=row.kind==="video"?["video/mp4"]:["audio/mpeg","audio/wav"];
    const size=Number(req.headers.get("content-length"));
    if(!req.body||!allowed.includes(type)||!Number.isSafeInteger(size)||size<16||size>maxFile)return json({error:"Archivo inválido o supera el límite de este almacenamiento"},400);
    const key="jobs/"+row.id+"/"+crypto.randomUUID();
    await assets.put(key,req.body,{httpMetadata:{contentType:type},size});
    const q=await env.DB.prepare("UPDATE jobs SET status='ready',result_key=?,source=?,lease=NULL,lease_until=NULL WHERE id=? AND status=? AND coalesce(lease,'')=? RETURNING *").bind(key,imported?"imported":"rendered",row.id,row.status,row.lease||"").first();
    if(!q){await assets.delete(key);return json({error:"El trabajo cambió durante la entrega"},409);}
    return json(jobView(q));
   }
   if(method==="GET"&&j[2]&&owner){
    if(row.status!=="ready"||!row.result_key)return json({error:"El trabajo aún no tiene resultado"},409);
    if(!assets)return json({error:"Almacenamiento privado no configurado"},503);
    const o=await assets.get(row.result_key);
    if(!o)return Response.json({error:"Resultado todavía no disponible"},{status:503,headers:{...headers,"retry-after":"30"}});
    return new Response(o.body,{headers:{...headers,"content-type":o.httpMetadata.contentType,"content-disposition":'attachment; filename="'+row.id+(row.kind==="video"?".mp4":o.httpMetadata.contentType==="audio/wav"?".wav":".mp3")+'"'}});
   }
  }
  return json({error:"Ruta no disponible para este acceso"},404);
 }catch(e){if(e instanceof InputError)return json({error:e.message},400);console.error("Studio request failed",e?.name);return json({error:"No se pudo completar la operación"},500);}
}};
class InputError extends Error{}
async function body(req){
 const raw=await req.text();
 if(raw.length>12000)throw new InputError("Solicitud demasiado grande");
 try{const out=JSON.parse(raw);if(!out||typeof out!=="object"||Array.isArray(out))throw new Error();return out;}catch{throw new InputError("JSON inválido");}
}
function jobView({id,project_id,scene,kind,brief,status,source,created_at}){
 return {id,project_id,scene,kind,brief,status,source,created_at,note:status==="pending"?"Guardado. Esperando un motor que reclame el trabajo.":undefined};
}

function kvAssets(kv){
 if(!kv)return null;
 return {
  async put(key,stream,{httpMetadata,size}){
   const reader=stream.getReader(), buffer=new Uint8Array(size);
   let offset=0;
   try{
    for(;;){
     const {done,value}=await reader.read();
     if(done)break;
     if(offset+value.byteLength>size)throw new InputError("Tamaño del archivo incorrecto");
     buffer.set(value,offset);offset+=value.byteLength;
    }
    if(offset!==size)throw new InputError("Tamaño del archivo incorrecto");
   }finally{await reader.cancel();reader.releaseLock();}
   await kv.put(key,buffer.buffer,{metadata:httpMetadata});
  },
  async get(key){
   const {value,metadata}=await kv.getWithMetadata(key,{type:"stream"});
   if(!value||!["video/mp4","audio/mpeg","audio/wav"].includes(metadata?.contentType))return null;
   return {body:value,httpMetadata:metadata};
  },
  async delete(key){await kv.delete(key);}
 };
}
