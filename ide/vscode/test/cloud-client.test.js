const test=require('node:test');
const assert=require('node:assert/strict');
const {origin,optimize}=require('../cloud-client');
test('cloud origin only accepts clean HTTPS',()=>{
 assert.equal(origin('https://approved.example:8443/'),'https://approved.example:8443');
 for(const value of ['http://approved.example','https://u:p@approved.example','https://approved.example/path','https://approved.example?x=1'])assert.throws(()=>origin(value));
 assert.throws(()=>optimize('https://approved.example','bad',{}));
});
