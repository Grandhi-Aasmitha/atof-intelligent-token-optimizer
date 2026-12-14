# ATOF — one SharePoint folder, console-first

This folder contains the actual compiled IDE packages and offline Python engine
from one build. No separate dashboard workbook or standalone EXE installer is
needed for the Python deployment. Embedded compatibility assets and approved
runtime options remain intact.

## Before distribution

A maintainer reviews BUILD-INFO.json and SHA256SUMS.txt against the trusted CI
release, verifies the package hashes and obtains authorization for the chosen
deployment method. CI success and hashes do not constitute company approval.
The embedded standalone executable and automatic Python provisioning retain
their existing approval checks. Do not use another mode to bypass a denial.

Upload this entire versioned folder to SharePoint after approval. Grant the
team read/download permission. Keep previous approved releases for rollback.
Download files locally before installing; do not run an installer directly
from SharePoint.

## Setup once (Windows x64)

Use the deployment method authorized by your organization:

- Existing compatible managed ATOF runtime: reuse it; do not install a second
  runtime. Both IDEs discover the same local service.
- Authorized IDE-managed Python deployment: install the IDE package below,
  then choose Set Up Approved Python Runtime and confirm once. This requires
  approved CPython 3.11 x64 and the machine approval described in
  Approved-Python-Setup.md. No manual script is needed.
- Separately authorized Core Windows deployment: extract ATOF-Core-Windows.zip,
  follow its README.txt and run install_atof.cmd once (existing permitted
  CPython 3.11 x64 with py launcher required). Close IDEs and stop old
  manually launched services first. This is the legacy one-time setup,
  not a fallback from a denied deployment. Daily startup is automatic.
  Incomplete registrations require authorized repair; contact support instead
  of deleting settings or changing security policies.

VS Code: Extensions > ... > Install from VSIX > ATOF-VSCode.vsix > Reload.
IntelliJ: Help > About to check build; Settings > Plugins > gear >
Install Plugin from Disk. Select ATOF-IntelliJ-252.zip for 252.* or
ATOF-IntelliJ-263.zip for 263.*. Restart if requested.

Open a trusted local project, confirm ATOF runtime is connected, connect the
selected installed and authenticated Copilot/Codex/Claude host using the
ATOF onboarding command, and approve only authorized project files.

## Repair a previous manifest-only migration

If both IDEs report setup required and the old managed Python interpreter exists,
install the matching updated, independently authorized Core Windows package
once following its README (close IDEs and stop existing ATOF services first).
The previous wheel also needs the discovery correction; updating only the IDE
cannot repair its interpreter guard. Exact duplicate registrations can be
archived while keeping the original runtime identity and port. Different IDs,
suspension states, or existing distribution approval records require support;
do not delete either runtime folder. No automatic fallback from a denied
provisioning attempt is added.

VS Code also offers **ATOF: Repair Existing Approved Python Runtime** for an
exact manifest-only duplicate. This uses the separately machine-approved
CPython 3.11 interpreter and matching hash-approved Python bundle. Close other
IDE windows and agent sessions, ensure the registered port is idle, and give
explicit consent. The original environment and duplicate manifest are archived,
not deleted. The registered identity, port, suspension state and databases are
preserved. The fresh-install embedded runtime does not overwrite this legacy
installation. If machine approval is missing or repair fails, no alternate
installation is attempted; contact support. The separately authorized Core
Windows procedure remains available for installations already approved in that
mode, not as a bypass of a denied deployment.

## Daily use

VS Code 1.106 or newer: ATOF remains in the left Activity Bar. Its compact
theme-aware webview has one global optimization switch, an agent dropdown,
runtime status and View Console. Select Open right to show the same controls
in the Secondary Side Bar. Both views and the bottom-right status use confirmed
backend state. Click ATOF ON/OFF at the bottom right to toggle globally.
Select GitHub Copilot, Codex or Claude Code from the dropdown; selection is saved
for the workspace. Gemini is disabled until its IDE integration is supported.
Settings contains the selected agent's independent switch, one-time Connect,
local test, usage, advanced controls and diagnostics. Global OFF and enterprise
restrictions win; selecting an agent never changes native chat provider or
silently grants access. The advanced tree is collapsed by default. VS Code
controls sidebar placement; use ATOF: Show Quick Controls if hidden.

Toggle ATOF ON/OFF in the status bar or IntelliJ tool window. ON confirms
the effective local policy, not universal AI-agent prompt interception.
No dashboard needs to be opened and no daily scripts are required.
Use ATOF Validation output in VS Code or View Validation Report / idea.log
in IntelliJ. See Console-Validation.md and Toggle-Troubleshooting.md.

## Pilot gate

Validate local synthetic optimization, owned Copilot dispatch ON/OFF, agent
tool discovery/invocation and response fidelity before rollout. Native MCP
candidate estimates do not prove model consumption or billed savings.
Live host acceptance and provider usage are not tested by packaging CI.
Start with a small approved pilot before sharing with the full team.

## Embedded Python (development release)

New Windows x64 installations can initialize the embedded CPython 3.14.11 payload directly from either IDE. IT must independently approve the exact `embedded_bundle_manifest_sha256` in HKLM Software\\Policies\\ATOF as `ApprovedEmbeddedBundleSha256`. Do not configure this policy yourself to evade a denial. Use the trusted IDE command **Set Up Embedded Python Runtime** once. No system Python, pip, separate installer or daily script is required for that path. Existing installations are not replaced or migrated by this initial implementation. A failed approval or execution-policy check stops setup; no fallback occurs. The original Core Windows and approved system-Python paths remain available only as separate authorized deployment options. After successful setup both IDEs use the existing shared runtime identity and port. Live AI usage verification is separate.
