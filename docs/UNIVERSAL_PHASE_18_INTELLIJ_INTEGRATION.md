# Phase 18 - IntelliJ IDEA Integration

ATOF's IntelliJ plugin is a local control surface for the existing Team Edition runtime. It reuses the Python optimization engine, FastAPI service, MCP onboarding and SQLite-backed dashboard. It does not create a second engine or intercept Copilot's private network traffic.

## Supported platforms

- IntelliJ Platform 252.* with JDK 21.
- IntelliJ Platform 263.* with JDK 25.
- Install the matching `ATOF-IntelliJ-252.zip` or `ATOF-IntelliJ-263.zip` from the verified Team Edition release bundle. The plugin descriptor is constrained to that platform build line.
- Install the Windows Team Edition runtime once with `ATOF-Windows-Setup.exe`. End users do not need Python, Maven, Gradle, a shell or a manually configured URL.

## Install and connect

1. Install the Team Edition runtime package for your Windows account.
2. In IntelliJ, open **Settings > Plugins > gear > Install Plugin from Disk**, select the ZIP matching your IntelliJ build, and restart if requested.
3. Open **View > Tool Windows > ATOF** in a trusted project.
4. Select **Connect Copilot**, review the requested workspace access and approve only if it is appropriate. The flow uses the installed Copilot/MCP integration and preserves unrelated configuration. Tool registration is separate from tool discovery and invocation.
5. Use the shared ON/OFF control. Its state is the same local policy used by VS Code.

The plugin discovers the runtime manifest, installation identity, loopback port and version from the per-user installation. It starts the runtime only when autostart is permitted; an explicitly suspended runtime requires **Start or Resume Runtime**. If the runtime is absent or incompatible, repair it with the Team Edition installer. ATOF does not start system Python or terminate unrelated processes.

## Daily use

Use normal Copilot Chat. When the supported host offers an ATOF MCP tool, Copilot may choose to call it for authorized retrieval. ATOF reports registration, discovery and recorded candidate activity separately. MCP setup does not guarantee invocation, and the plugin does not claim unrestricted prompt interception.

The Tool Window shows runtime and Copilot status, the effective shared switch, latest candidate estimates, feature IDs, timestamp, fidelity gate and delivery stage. **View Dashboard** opens the same local dashboard used by VS Code. **Verify ATOF** runs the packaged Phase 13 checks without paid model calls. **View Diagnostics** reports runtime identity and available independent verification evidence. Candidate estimates are not model consumption or provider-billed savings.

Native IntelliJ notifications can be disabled with **Notify about new optimization candidates**. The plugin seeds the current activity on first run, deduplicates by request ID, and reports fresh candidate preparation without implying delivery or model use. **View report** opens the request's dashboard entry.

## Security and privacy

The integration uses loopback communication, managed runtime identity checks and IntelliJ project trust. Onboarding requests explicit approval, protects unrelated MCP entries, and disconnect removes only the identifiable ATOF entry. No Copilot credentials are read or collected. Source evidence remains subject to existing authorization, sensitive-data checks and path protections. No automatic cloud transmission is added.

When ATOF is OFF or unavailable, normal Copilot remains available; ATOF transformations are not run. Effective policy comes from the shared runtime, not a plugin-local preference. Activity and reports remain in the local database.

## Build and tests for maintainers

Build from `ide/intellij` using an approved SDK that contains `build.txt` and `lib`:

```powershell
mvn "-Didea.home=C:\path\to\IntelliJ-252" clean verify
mvn -Pidea263 "-Didea.home=C:\path\to\IntelliJ-263" clean verify
```

Use JDK 21 for 252 and JDK 25 for 263. Maven runs Java unit tests, compiles against the selected SDK and produces a plugin ZIP. GitHub Actions independently builds both targets, validates compatibility metadata, stages checksummed packages and assembles the Team Edition bundle. CI builds and mock tests are not installed-plugin or live Copilot acceptance.

## Troubleshooting and lifecycle

- **Runtime not installed or incompatible:** repair/reinstall Team Edition; reopen the Tool Window.
- **Runtime suspended:** select **Start or Resume Runtime** explicitly.
- **Project untrusted:** trust the project only if its contents are safe; ATOF will not connect from an untrusted project.
- **Copilot unavailable or MCP conflict:** update/enable the official Copilot plugin and use its supported MCP setup. Resolve conflicting ATOF entries without removing unrelated servers.
- **No candidate or notification:** the event may be skipped, blocked, historical, or not invoked by Copilot. Check Dashboard and Diagnostics.
- **Upgrade:** install the ZIP for the same platform build line. Existing runtime data and compatible approved registration are retained.
- **Disconnect:** use **Disconnect Copilot** and confirm. Only the exact ATOF-owned configuration is removed.
- **Uninstall:** remove the IntelliJ plugin through Settings > Plugins. The shared runtime and reports are preserved; remove them separately through the Team Edition installer if desired.

## Acceptance limits

Automated unit and regression tests cover pure notification policy, estimate rendering, runtime identity validation and onboarding behavior. The package workflow builds IntelliJ 252 and 263 separately. This environment does not provide Maven, so local Java compilation and plugin ZIP generation are unavailable. Fresh IDE install, multi-window lifecycle, authenticated Copilot tool discovery/invocation, cross-IDE switching in running clients, and Level 3/4 consumption or provider usage require real host evidence and are not claimed here.
