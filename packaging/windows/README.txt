ATOF managed Windows runtime

1. Preferred: run ATOF-Windows-Setup.exe. It uses a bundled standalone runtime
   and creates per-user directories under %LOCALAPPDATA%\ATOF.
   Legacy: extract ATOF-Core-Windows.zip and run install_atof.cmd once.
   Stop any previous manually launched ATOF service before installation.
2. Install the matching VSIX or IntelliJ ZIP. They discover the fixed per-user
   runtime and automatically start it on opening a trusted local project.
3. Connect Copilot once per approved project using the existing setup wizard.

Offline wheelhouse; no pip network fetch. The runtime is installed into
%USERPROFILE%\.atof\runtime\venv and runtime.json records only identity, port and
auto-start permission. Default port 8080. If occupied, installation fails safely.
For a fresh install only, use install_atof.cmd --allow-alternate to permit a
nearby free port, or --port NUMBER. The chosen port remains stable on upgrade.
Existing legacy bridge grants tied to another port must be re-onboarded.
Run run_atof.cmd to resume a suspended service, stop_atof.cmd to suspend it
without IDEs restarting it, uninstall_atof.cmd to stop and unregister it.
The last command does not delete the venv, analytics or grants; see its output.
Re-run the installer to upgrade in place; close IDEs and stop Copilot sessions
before upgrading. Failed upgrades need repair by re-running the bundle.
No administrator privileges or policy bypass. Not a signed standalone EXE:
approved Python 3.11 x64 and py launcher are prerequisites.
The old source launcher remains optional for development, not concurrently
on the managed port. Existing user-specific DB environment overrides are not
used by the managed service. No provider credentials, separate login or paid
requests. Copilot host approval and live optimization validation remain required.

For an existing authorized legacy Python installation with a manifest-only
migration, the maintenance preflight checks that both registrations match,
no competing deployment is installed, and the registered port is free.
The matching updated wheel is installed even if the package version is the same.
Do not run this maintenance procedure for a denied or unapproved deployment.

If the VS Code console says the existing Python runtime needs Core Windows
maintenance, close IDE and agent sessions first. Use the matching approved
package and run install_atof.cmd once. An existing authorized managed Python
3.11 x64 environment can be maintained without the system py launcher;
a fresh installation still requires it. The installer validates the runtime
layout before stopping a service and verifies that the registered port is idle
before upgrading. Exact duplicate registrations are preserved as backups;
different registrations or competing deployments block maintenance. Keep both
runtime folders and all data intact. The existing registered port is reused.
