'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {claim,STORAGE_KEY}=require('../notification-dedupe');

test('notifications are emitted once per request and client and IDs are hashed',async()=>{
  const store=new Map();
  const context={globalState:{get:(key,fallback)=>store.get(key)??fallback,update:async(key,value)=>store.set(key,value)}};
  assert.equal(await claim(context,'request-unique-17','native','workspace-a'),true);
  assert.equal(await claim(context,'request-unique-17','native','workspace-a'),false);
  assert.equal(await claim(context,'request-unique-17','native','workspace-b'),true);
  const saved=store.get(STORAGE_KEY);
  assert.equal(saved.length,2);
  assert.ok(saved.every(value=>/^[a-f0-9]{64}$/.test(value)));
  assert.ok(saved.every(value=>!value.includes('request-unique-17')));
});

test('notifications require a fresh request identifier and persistent state',async()=>{
  assert.equal(await claim({},'request-without-state','source'),false);
  const store=new Map();
  const context={globalState:{get:(key,fallback)=>store.get(key)??fallback,update:async(key,value)=>store.set(key,value)}};
  assert.equal(await claim(context,'','source'),false);
});
