# JetBrains ATOF Control Center

Target: IntelliJ Platform 2025.2 (252.*), Java 21. Only platform module dependency; PyCharm, WebStorm and Rider 2025.2 are intended targets, subject to Plugin Verifier and real product tests. Existing plugin ID retained for upgrade.

Start the shared ATOF service on port 8081. Build with Maven and an approved local IntelliJ IDEA 2025.2 installation (JDK 21). This is a custom Maven SDK build, not JetBrains Gradle tooling:
~~~powershell
cd ide/intellij
mvn "-Didea.home=C:\Program Files\JetBrains\IntelliJ IDEA 2025.2" clean verify
~~~
Install the ZIP from target/*-plugin.zip in Settings > Plugins > gear > Install Plugin from Disk. Restart as requested. Open View > Tool Windows > ATOF. ON/OFF uses the shared setting. Open Control Center opens the single web dashboard. JVM property atof.apiUrl may override the local origin; default is http://127.0.0.1:8081. No new dashboard.

ATOF: Ask AI with ATOF is optional, requires an approved provider API credential in the IDE environment (OPENAI_API_KEY or GEMINI_API_KEY), approved model and per-request consent. It does not use or read subscriptions, native AI chat, credential stores, or other editor files. Select authorized text optionally. ATOF optimizes before the plugin-owned provider call. A preparation failure aborts; no raw fallback or retry. No API keys stored by ATOF. The console report labels token counts as local estimates; provider usage and actual token savings are not verified. Native Copilot/Codex/Claude/AI Assistant chats are not intercepted. Use explicitly approved MCP setup only as an agent-invoked tool path. See [prompt validation and test steps](../../docs/PROMPT_OPTIMIZATION_VALIDATION.md). No CLI or organization policy bypass.

See docs/PHASE7_JETBRAINS_INTEGRATION.md.

## Prebuilt packages (recommended for installation)

Use [the prebuilt package guide](../../docs/INSTALL_PREBUILT_PACKAGES.md) and the repository's ATOF installable packages workflow. Download the artifact only after its job succeeds. Local Gradle, Maven and VSCE are not necessary for installing the corresponding prebuilt plugin. The local engine still needs Python. The existing developer build commands are optional for contributors.

## Guided plugin onboarding (0.10.0)
Prefer the [one-time setup guide](../../docs/UNIVERSAL_PLUGIN_SETUP.md) for the shared backend and credential-free local bridge. The manual HTTP setup above remains optional.


## IntelliJ IDEA 2026.3 (263.*)

Default target remains 252.* (Java 21). Use JDK 25 and Maven profile idea263
with the installed 263 SDK. The build checks build.txt and generates the
matching descriptor. Do not widen the compatibility range of the old binary.

~~~powershell
cd ide/intellij
mvn -version
mvn -Pidea263 "-Didea.home=C:\Program Files\JetBrains\IntelliJ IDEA 2026.3" clean verify
~~~

Install target/atof-intellij-0.12.1-plugin.zip. Substitute the actual installation
directory containing build.txt and lib. The existing 0.12.0 common runtime
is unchanged. No Gradle or new backend installation needed. CI compilation
and archive checks are not proof of live IDE startup or Copilot acceptance.

## Phase 5 (0.14.0)
See [Phase 5 IntelliJ setup](../../docs/UNIVERSAL_PHASE_5_INTELLIJ.md). Install the 0.14.0 shared runtime and the plugin ZIP matching your SDK (252 or 263). Port 8080 by default; no separate authentication or Gradle. Enable automatic retrieval guidance with consent after connecting Copilot. The old examples above describe historical releases.
