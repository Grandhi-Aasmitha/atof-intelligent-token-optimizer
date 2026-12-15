# ATOF IDE update delivery

The VS Code updater is an independent module. On extension activation it reads the latest GitLab release, compares semantic versions, verifies an Ed25519 detached signature over `ATOF-Update-Manifest.json`, and verifies the package's signed size and SHA-256 before presenting **Update Now** / **Later**. The GitLab read token is held in VS Code Secret Storage (`ATOF: Set GitLab Release Credential` / `ATOF: Clear GitLab Release Credential`). The updater rejects non-HTTPS URLs and release assets outside `innersource.soprasteria.com`.

The pinned public key is configured in `atof.releasePublicKey` and must be distributed to users through a trusted IT channel. The corresponding private key belongs only in the GitLab protected, masked CI variable `ATOF_RELEASE_SIGNING_PRIVATE_KEY_BASE64`. Never commit either private key or access token. `node scripts/sign_release_manifest.js <asset-directory> <semver>` produces the signed manifest for these required assets:

- `ATOF-VSCode.vsix`
- `ATOF-IntelliJ-252.zip`
- `ATOF-IntelliJ-263.zip`
- `ATOF-Core-Windows.zip`

GitLab releases must publish the manifest and signature as assets named `ATOF-Update-Manifest.json` and `ATOF-Update-Manifest.sig`, alongside the packages. Releases must use a semantic tag matching the package versions. The currently stated tag `v0.0.18` does not match the source package version `0.18.0`; resolve that version discrepancy before publishing a signed release.

IntelliJ's supported update path is its HTTPS custom plugin repository (`updatePlugins.xml`). The plugin registers the 252 and 263 feeds with the IDE's native update checker. The release metadata must list the same plugin ID/version/build range as the package and use the matching 252 or 263 ZIP. The plugin adds a scoped `PluginRepositoryAuthProvider`; users store a GitLab `read_api` token via **Tools → ATOF: Set GitLab Release Credential**, held by IntelliJ Password Safe. IntelliJ then performs native update discovery and presents its own update notification/approval flow. Custom repository packages should also be signed with a trusted plugin certificate, configured in IntelliJ's plugin certificate settings.

ATOF Core updates are a separate installation from the VSIX/plugin update. Use the existing managed runtime upgrade/rollback procedure for `ATOF-Core-Windows.zip`; do not replace runtime files while the engine is running. The IDE updater does not claim that the Core runtime was updated when it only updates an IDE package.

## Current release limitations

The supplied latest-release endpoint returned HTTP 404 from this environment without credentials (GitLab commonly masks private-project authorization as 404). The endpoint and assets could not be inspected here. The current release assets named in the request do not include the signed updater manifest, detached signature, or IntelliJ `updatePlugins.xml` metadata. Until the project publishes these release inputs, the updater fails closed and cannot install an update. The release signing public key, protected CI private key, IntelliJ plugin signing certificate, and GitLab runner/release credentials must be provisioned by the project administrators.
