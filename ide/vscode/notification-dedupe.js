'use strict';
const crypto=require('node:crypto');
const localClaims=new Set();
const STORAGE_KEY='atof.notificationReceipts';
async function claim(ctx,requestId,source,clientId=''){
  if(typeof requestId!=='string'||!requestId||requestId.length>256)return false;
  const key=crypto.createHash('sha256').update(source+':'+clientId+':'+requestId).digest('hex');
  if(localClaims.has(key))return false;
  const state=ctx?.globalState;
  if(!state||typeof state.get!=='function'||typeof state.update!=='function')return false;
  const known=state.get(STORAGE_KEY,[]);
  if(!Array.isArray(known)||known.includes(key)){localClaims.add(key);return false;}
  localClaims.add(key);
  try{await state.update(STORAGE_KEY,[...known.slice(-299),key]);}
  catch(_){localClaims.delete(key);return false;}
  return true;
}
module.exports={claim,STORAGE_KEY};
