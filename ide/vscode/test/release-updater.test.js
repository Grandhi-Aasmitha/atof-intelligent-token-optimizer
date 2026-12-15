'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const updater = require('../release-updater');

test('compares semver releases and prereleases safely', () => {
  assert.equal(updater.compareVersions('0.18.1', '0.18.0'), 1);
  assert.equal(updater.compareVersions('v0.18.0', '0.18.0'), 0);
  assert.equal(updater.compareVersions('0.18.0-rc.1', '0.18.0'), -1);
  assert.equal(updater.compareVersions('0.0.18', '0.18.0'), -1, 'do not mistake the reported legacy tag for a newer 0.18.0 package');
  assert.throws(() => updater.compareVersions('latest', '0.18.0'), /Invalid/);
});

test('accepts only expected HTTPS GitLab release asset endpoints', () => {
  const release = { tag_name: 'v0.18.1', assets: { links: [
    { name: 'ATOF-Update-Manifest.json', url: 'https://innersource.soprasteria.com/a/manifest' },
    { name: 'ATOF-Update-Manifest.sig', url: 'https://innersource.soprasteria.com/a/manifest.sig' },
    { name: updater.PACKAGE, url: 'https://innersource.soprasteria.com/a/vsix' }
  ] } };
  assert.equal(updater.validateRelease(release).version, '0.18.1');
  release.assets.links[2].url = 'http://evil.invalid/a.vsix';
  assert.throws(() => updater.validateRelease(release), /approved HTTPS GitLab host/);
});

test('requires a trusted signature and correct version and digest in signed manifest', () => {
  const { publicKey, privateKey } = crypto.generateKeyPairSync('ed25519');
  const bytes = Buffer.from(JSON.stringify({ schema: 'atof-release/1', version: '0.18.1', assets: [
    { name: updater.PACKAGE, size: 2, sha256: 'a'.repeat(64) }
  ] }));
  const signature = crypto.sign(null, bytes, privateKey).toString('base64');
  assert.equal(updater.verifyManifest(bytes, signature, publicKey, '0.18.1').size, 2);
  assert.throws(() => updater.verifyManifest(bytes, signature, publicKey, '0.18.2'), /signature|does not match/);
  assert.throws(() => updater.verifyManifest(bytes, signature, crypto.generateKeyPairSync('ed25519').publicKey, '0.18.1'), /signature/);
});

test('checks latest release metadata and identifies a valid update', async () => {
  const { publicKey, privateKey } = crypto.generateKeyPairSync('ed25519');
  const packageBytes = Buffer.from('signed package bytes');
  const metadata = Buffer.from(JSON.stringify({ schema: 'atof-release/1', version: '0.18.1', assets: [
    { name: updater.PACKAGE, size: packageBytes.length, sha256: crypto.createHash('sha256').update(packageBytes).digest('hex') }
  ] }));
  const signature = crypto.sign(null, metadata, privateKey).toString('base64');
  const release = { tag_name: 'v0.18.1', assets: { links: [
    { name: 'ATOF-Update-Manifest.json', url: 'https://innersource.soprasteria.com/a/manifest' },
    { name: 'ATOF-Update-Manifest.sig', url: 'https://innersource.soprasteria.com/a/signature' },
    { name: updater.PACKAGE, url: 'https://innersource.soprasteria.com/a/atof.vsix' }
  ] } };
  const responses = new Map([
    [updater.API, Buffer.from(JSON.stringify(release))],
    ['https://innersource.soprasteria.com/a/manifest', metadata],
    ['https://innersource.soprasteria.com/a/signature', Buffer.from(signature)]
  ]);
  const result = await updater.check({ currentVersion: '0.18.0', publicKey, get: async url => responses.get(url.href || url) });
  assert.equal(result.updateAvailable, true);
  assert.equal(result.version, '0.18.1');
});

test('downloads only exact signed package bytes and removes its temporary staging directory', async () => {
  const bytes = Buffer.from('verified VSIX');
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'atof-updater-test-'));
  const update = { packageUrl: new URL('https://innersource.soprasteria.com/package'), asset: {
    size: bytes.length, sha256: crypto.createHash('sha256').update(bytes).digest('hex')
  } };
  try {
    const file = await updater.downloadVerified(update, { tempRoot: root, get: async () => bytes });
    assert.equal(await fs.readFile(file.file, 'utf8'), bytes.toString());
    await file.dispose();
    await assert.rejects(fs.stat(path.dirname(file.file)), { code: 'ENOENT' });
    await assert.rejects(updater.downloadVerified({ ...update, asset: { ...update.asset, sha256: '0'.repeat(64) } },
      { tempRoot: root, get: async () => bytes }), /failed signed size or SHA-256/);
  } finally { await fs.rm(root, { recursive: true, force: true }); }
});

test('a denied release endpoint cannot be treated as an available update', async () => {
  await assert.rejects(updater.check({currentVersion:'0.18.0',get:async()=>{throw Error('GitLab release request failed (HTTP 403)');}}),/403/);
});
test('does not offer reinstall or downgrade after verifying signed metadata', async () => {
  const {publicKey,privateKey}=crypto.generateKeyPairSync('ed25519');
  const metadata=Buffer.from(JSON.stringify({schema:'atof-release/1',version:'0.18.0',assets:[{name:updater.PACKAGE,size:1,sha256:'a'.repeat(64)}]}));
  const signature=crypto.sign(null,metadata,privateKey).toString('base64');
  const base='https://innersource.soprasteria.com/';
  const release={tag_name:'v0.18.0',assets:{links:[
    {name:'ATOF-Update-Manifest.json',url:base+'manifest'},
    {name:'ATOF-Update-Manifest.sig',url:base+'signature'},
    {name:updater.PACKAGE,url:base+'vsix'}]}};
  const responses=new Map([[updater.API,Buffer.from(JSON.stringify(release))],[base+'manifest',metadata],[base+'signature',Buffer.from(signature)]]);
  const get=async url=>responses.get(url.href||url);
  for(const currentVersion of ['0.18.0','0.19.0']){
    assert.equal((await updater.check({currentVersion,publicKey,get})).updateAvailable,false);
  }
  await assert.rejects(updater.check({currentVersion:'0.17.0',get}),/public key/);
});
