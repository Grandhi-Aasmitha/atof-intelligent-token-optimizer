# Separate approved Python runtime option

This option reuses an existing approved CPython 3.11 x64 installation. It does
not execute the bundled ATOF EXE, replace its approval rules, or automatically
fallback after a denial. The same managed venv, runtime manifest, policy, MCP,
dashboard and analytics are shared by both IDEs. No network dependency install
or daily script is required. Python itself must already be installed.

## Release and policy prerequisites

The IDE packages contain a separate offline wheelhouse, bootstrap and
python-manifest.json (runtime/windows-python-x64). The CI build emits the
manifest SHA256, also available as python_bundle_manifest_sha256 in version.json; a build is not authorization. An authorized administrator
must approve the Python deployment independently of standalone EXE deployment,
review the bundle, and distribute the following machine policy values under
HKLM\Software\Policies\ATOF (64-bit registry view):

- ApprovedPythonExecutable: absolute path of the approved CPython 3.11 x64 python.exe
- ApprovedPythonExecutableSha256: reviewed interpreter SHA256
- ApprovedPythonBundleSha256: reviewed python-manifest.json SHA256

No end-user registry edits, security-policy changes or automatic fallback.
The existing signed EXE policy is unchanged. A denied ATOF application must
not be deployed using this option unless IT specifically approves it.
The package and interpreter are validated before bootstrap and the bootstrap
independently validates the machine policy and exact wheel bytes.

## End user

Install the matching approved VSIX or IntelliJ ZIP. In VS Code use
**ATOF: Set Up Approved Python Runtime**; IntelliJ has **Set Up Approved Python Runtime**
in its tool window. Confirm once; ATOF provisions an isolated venv offline,
preserves valid existing runtime identity and starts when permitted. A
suspended runtime remains suspended. Later IDE activations use the shared
managed runtime automatically. Connect the existing AI assistant, approve
workspace access, enable ATOF and click Verify ATOF.

This initial implementation does not automatically upgrade an existing
Python installation or replace an executable-mode installation. An incomplete
legacy venv may be preserved as a backup. If provisioning fails, contact
support; do not delete reports or change Windows security settings.

## Acceptance

The package workflow includes an isolated Windows provisioning smoke with a
controlled policy fixture. It does not modify machine policy. Results must be
read from the actual CI run; this is not approval or actual IDE-host acceptance.
Package integrity and policy fixtures are not organizational approval or live AI-agent consumption. Real signed/approved
release testing and a two-IDE installation test remain necessary.
