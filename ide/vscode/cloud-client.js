'use strict';
const https=require('node:https');
function origin(raw){
 const u=new URL(raw);
 if(u.protocol!=='https:'||u.username||u.password||u.pathname!=='/'||u.search||u.hash)throw Error('Approved HTTPS origin required');
 return u.origin;
}
function optimize(raw,credential,payload){
 if(!/^[A-Za-z0-9_-]{43}$/.test(credential||''))throw Error('Cloud credential unavailable');
 const body=JSON.stringify(payload);
 if(Buffer.byteLength(body)>262144)throw Error('Request exceeds cloud limit');
 return new Promise((resolve,reject)=>{
  const req=https.request(new URL('/v1/cloud/optimize',origin(raw)),{method:'POST',timeout:15000,headers:{
   Authorization:'Bearer '+credential,'Content-Type':'application/json','Content-Length':Buffer.byteLength(body)}},res=>{
   let data='',size=0;res.setEncoding('utf8');
   res.on('data',chunk=>{size+=Buffer.byteLength(chunk);if(size>1000000)req.destroy(Error('Response too large'));else data+=chunk});
   res.on('error',reject);res.on('aborted',()=>reject(Error('Response interrupted')));
   res.on('end',()=>{try{if(res.statusCode!==200)throw Error('Cloud service HTTP '+res.statusCode);const r=JSON.parse(data);
    if(r.measurement_level!==1||r.provider_savings_verified!==false||r.actual_provider_tokens_saved!==null)throw Error('Invalid measurement');
    resolve(r);
   }catch(e){reject(e)}});
  });req.on('error',reject);req.on('timeout',()=>req.destroy(Error('Cloud timeout')));req.end(body);
 });
}
module.exports={origin,optimize};
