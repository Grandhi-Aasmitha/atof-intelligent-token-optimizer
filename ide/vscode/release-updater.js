'use strict';

const https = require('node:https');
const fs = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');

const API = 'https://innersource.soprasteria.com/api/v4/projects/564909/releases/permalink/latest';
const PACKAGE = 'ATOF-VSCode.vsix';
const MAX_METADATA = 128 * 1024;
const MAX_PACKAGE = 256 * 1024 * 1024;

function version(value) {
  const match = /^v?(\d+)\.(\d+)\.(\d+)(?:[-+]([0-9A-Za-z.-]+))?$/.exec(String(value || ''));
  if (!match) throw Error('Invalid ATOF release version');
  return { major: Number(match[1]), minor: Number(match[2]), patch: Number(match[3]), suffix: match[4] || '' };
}
function compareVersions(left, right) {
  const a = version(left), b = version(right);
  for (const key of ['major', 'minor', 'patch']) if (a[key] !== b[key]) return a[key] > b[key] ? 1 : -1;
  if (!a.suffix && b.suffix) return 1;
  if (a.suffix && !b.suffix) return -1;
  return a.suffix.localeCompare(b.suffix);
}
function allowedUrl(raw) {
  const url = new URL(raw);
  if (url.protocol !== 'https:' || url.hostname !== 'innersource.soprasteria.com' || url.username || url.password)
    throw Error('Release asset URL is outside the approved HTTPS GitLab host');
  return url;
}
function validateRelease(release) {
  if (!release || !Array.isArray(release.assets?.links)) throw Error('GitLab release has no asset links');
  const rel = version(release.tag_name);
  const byName = new Map(release.assets.links.map(asset => [asset.name, asset.direct_asset_url || asset.url]));
  const metadataUrl = byName.get('ATOF-Update-Manifest.json');
  const signatureUrl = byName.get('ATOF-Update-Manifest.sig');
  const packageUrl = byName.get(PACKAGE);
  if (!metadataUrl || !signatureUrl || !packageUrl) throw Error('Release is missing signed updater metadata or VS Code package');
  return { version: `${rel.major}.${rel.minor}.${rel.patch}${rel.suffix ? `-${rel.suffix}` : ''}`,
    metadataUrl: allowedUrl(metadataUrl), signatureUrl: allowedUrl(signatureUrl), packageUrl: allowedUrl(packageUrl) };
}
function verifyManifest(bytes, signatureText, publicKey, releaseVersion) {
  if (!publicKey) throw Error('ATOF release signing public key is not configured');
  const signature = Buffer.from(signatureText.trim(), 'base64');
  if (signature.length !== 64 || !crypto.verify(null, bytes, publicKey, signature)) throw Error('ATOF release manifest signature verification failed');
  const manifest = JSON.parse(bytes.toString('utf8'));
  if (manifest.schema !== 'atof-release/1' || manifest.version !== releaseVersion || !Array.isArray(manifest.assets))
    throw Error('Signed ATOF release manifest is invalid or does not match the release tag');
  const item = manifest.assets.find(asset => asset.name === PACKAGE);
  if (!item || !Number.isSafeInteger(item.size) || item.size < 1 || item.size > MAX_PACKAGE || !/^[a-f0-9]{64}$/.test(item.sha256))
    throw Error('Signed manifest does not contain a valid VS Code package digest');
  return item;
}
function request(url, token, limit, redirects = 0) {
  return new Promise((resolve, reject) => {
    const req = https.get(url, { headers: { Accept: 'application/json', ...(token && url.hostname === 'innersource.soprasteria.com' ? { 'PRIVATE-TOKEN': token } : {}) }, timeout: 20000 }, res => {
      if ([301, 302, 303, 307, 308].includes(res.statusCode)) {
        const location = res.headers.location; res.resume();
        if (!location || redirects >= 5) { reject(Error('GitLab release redirect is invalid or excessive')); return; }
        let next; try { next = new URL(location, url); if (next.protocol !== 'https:') throw Error('https required'); }
        catch (_) { reject(Error('GitLab release redirected outside HTTPS')); return; }
        request(next, next.hostname === 'innersource.soprasteria.com' ? token : undefined, limit, redirects + 1).then(resolve, reject); return;
      }
      if (res.statusCode < 200 || res.statusCode >= 300) { res.resume(); reject(Error(`GitLab release request failed (HTTP ${res.statusCode})`)); return; }
      const chunks = []; let size = 0;
      res.on('data', chunk => { size += chunk.length; if (size > limit) req.destroy(Error('Release response exceeds size limit')); else chunks.push(chunk); });
      res.on('end', () => resolve(Buffer.concat(chunks)));
      res.on('error', reject);
    });
    req.on('timeout', () => req.destroy(Error('GitLab release request timed out')));
    req.on('error', reject);
  });
}
async function check({ currentVersion, publicKey, token, get = request }) {
  const apiBytes = await get(new URL(API), token, MAX_METADATA);
  const release = JSON.parse(apiBytes.toString('utf8'));
  const descriptor = validateRelease(release);
  const [metadata, signature] = await Promise.all([
    get(descriptor.metadataUrl, token, MAX_METADATA), get(descriptor.signatureUrl, token, 4096)
  ]);
  const item = verifyManifest(metadata, signature.toString('utf8'), publicKey, descriptor.version);
  return { ...descriptor, asset: item, updateAvailable: compareVersions(descriptor.version, currentVersion) > 0 };
}
async function downloadVerified(update, { token, get = request, tempRoot = os.tmpdir() }) {
  const bytes = await get(update.packageUrl, token, MAX_PACKAGE);
  if (bytes.length !== update.asset.size || crypto.createHash('sha256').update(bytes).digest('hex') !== update.asset.sha256)
    throw Error('Downloaded VS Code package failed signed size or SHA-256 verification');
  const dir = await fs.mkdtemp(path.join(tempRoot, 'atof-update-'));
  const file = path.join(dir, PACKAGE);
  await fs.writeFile(file, bytes, { flag: 'wx', mode: 0o600 });
  return { file, dispose: () => fs.rm(dir, { recursive: true, force: true }) };
}

module.exports = { API, PACKAGE, compareVersions, validateRelease, verifyManifest, check, downloadVerified };
