# Phase 2 — Managed runtime installation and initialization

One per-user installation, shared by VS Code and IntelliJ. The existing Python
wheel bundle now installs at ~/.atof/runtime/venv, independent of the extraction
folder. Python 3.11 x64 remains a prerequisite; this is an offline dependency
bundle, not a signed standalone installer. Default port 8080. Existing manual
source development remains supported when no managed manifest exists.

Extract ATOF-Core-Windows.zip and run install_atof.cmd. It verifies the engine
and starts the service automatically. Install the matching 0.11.0 IDE plugins.
On trusted local project startup the plugins discover the fixed interpreter
and selected port and reuse or start the same service. Managed onboarding no
longer asks for the Python path or port. Workspace consent and native Copilot
approval remain. Eclipse retains its prior setup path in this phase.

The manager serializes start/stop/register operations with an OS file lock.
A separate service lock and exclusive loopback bind prevent duplicate managed
listeners. A matching installation identity, port and package version are
checked before reuse. No arbitrary PID termination, port takeover, proxy
interception or automatic network install. On fresh installation an occupied
port fails safely; explicitly use --allow-alternate or --port NUMBER.
The port is stable across upgrade; prior manually configured grants with a
different port need re-onboarding. Existing control and registry state retained.

run_atof.cmd resumes, stop_atof.cmd suspends auto-start, uninstall_atof.cmd
stops and unregisters; remove the remaining venv manually after IDE closure
and remove the approved MCP entries via the host. Upgrades are in-place offline
wheel installs: close IDEs before upgrade; rerun to repair a failed install.
There is no automatic rollback, signed MSI, Python redistribution or
administrator Windows service. Windows runtime and IDE UI acceptance need live
validation. No claim of native prompt interception or provider savings.

Development diagnostics:
  python -m atof.foundation
  python -m pytest -q
Installed runtime commands (use the installed interpreter):
  python -I -m atof.runtime status
  python -I -m atof.runtime ensure
  python -I -m atof.runtime start
  python -I -m atof.runtime stop

The managed service is started with standard per-user DB settings, clearing
developer DB overrides. Both IDEs retain legacy manual paths only when no
managed manifest exists. The managed bridge checks the configured port and
runtime identity before forwarding an approved MCP request.
