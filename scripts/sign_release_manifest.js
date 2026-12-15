'use strict';

const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const dir = path.resolve(process.argv[2] || 'package-out/release');
const version = String(process.argv[3] || '').replace(/^v/, '');
if (!/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/.test(version)) throw Error('Pass a semantic release version, for example 0.18.1');
const key = process.env.ATOF_RELEASE_SIGNING_PRIVATE_KEY_BASE64;
if (!key) throw Error('ATOF_RELEASE_SIGNING_PRIVATE_KEY_BASE64 is required as a protected, masked GitLab CI variable');
const names = ['ATOF-VSCode.vsix', 'ATOF-IntelliJ-252.zip', 'ATOF-IntelliJ-263.zip', 'ATOF-Core-Windows.zip', 'updatePlugins-252.xml', 'updatePlugins-263.xml'];
const assets = names.map(name => {
  const file = path.join(dir, name);
  const bytes = fs.readFileSync(file);
  if (!bytes.length) throw Error(`Release asset is empty: ${name}`);
  return { name, size: bytes.length, sha256: crypto.createHash('sha256').update(bytes).digest('hex') };
});
const manifest = Buffer.from(JSON.stringify({ schema: 'atof-release/1', version, assets }, null, 2) + '\n');
const privateKey = crypto.createPrivateKey(Buffer.from(key, 'base64').toString('utf8'));
if (privateKey.asymmetricKeyType !== 'ed25519') throw Error('Release signing key must be Ed25519');
fs.writeFileSync(path.join(dir, 'ATOF-Update-Manifest.json'), manifest, { flag: 'w', mode: 0o600 });
fs.writeFileSync(path.join(dir, 'ATOF-Update-Manifest.sig'), crypto.sign(null, manifest, privateKey).toString('base64') + '\n', { flag: 'w', mode: 0o600 });
