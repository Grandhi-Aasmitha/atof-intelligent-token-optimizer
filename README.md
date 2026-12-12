# ATOF Next Generation — Generic Platform Foundation

For the current managed Windows runtime and native Copilot setup, use [Phase 4](docs/UNIVERSAL_PHASE_4_VSCODE.md) and [the consolidation merge notes](docs/FOUNDATION_BRANCH_MERGE.md). The reorganized user guides are available in [docs/user_guides](docs/user_guides); older setup notes below describe developer paths.

ATOF provides **explicit IDE text optimization** and **controlled A/B provider benchmarks** on top of the Phase 1–6 foundation.

Existing features: 48 registered requirements, seven native optimization strategies, a capability-aware planner, fidelity checks, local dashboard, and explicit MCP tools for Codex/Copilot/Claude.

## Cloud candidate pilot and measurement verification

See [cloud candidate and verification guide](docs/UNIVERSAL_CLOUD_CANDIDATE.md). The source launcher now mounts the combined dashboard and MCP app. Cloud candidate service is separate and requires approved Azure provisioning and credentials; it does not intercept normal Copilot chat.

## Enterprise pilot (Universal Phase 12)

See [enterprise deployment and administration](docs/UNIVERSAL_PHASE_12_ENTERPRISE.md) for the opt-in separate HTTPS control plane, device policy and metadata-only reporting. The local runtime remains standalone by default. This is a single-tenant pilot, not enterprise production certification.

## Phase 15 – Azure deployment pilot

Use the manual Azure DevOps pipeline at `pipelines/azure-cloud-deploy.yml` to provision a private Azure Container Apps environment and deploy the existing API. See [Phase 15 deployment guide](docs/UNIVERSAL_PHASE_15_AZURE.md). The repository does not provision Azure resources automatically.

## Phase 14 – Secure reusable cloud API

The existing cloud candidate service now supports versioned contracts, scoped client credentials, detection, matched estimates, policy, readiness and optional ephemeral adapter receipts. See [Phase 14 guide](docs/UNIVERSAL_PHASE_14_CLOUD_API.md). Azure deployment is a separate phase.

## Phase 13 – Simple verification

Start the standard launcher and click **Verify ATOF** in the dashboard. Or run `python -m atof.phase13_verify` (no paid calls). See [Phase 13 guide](docs/UNIVERSAL_PHASE_13_VERIFICATION.md).

## Quick start (Windows)

~~~powershell
py -3.11 scripts/start_atof.py
~~~

For approved Copilot setup use py -3.11 scripts/start_atof.py --copilot. The launcher creates the virtual environment, installs dependencies and starts the single dashboard. Open http://127.0.0.1:8080/dashboard. Use --verify for local validation or --setup-only to skip launch.

Keep the launcher terminal open while using the dashboard; Ctrl+C stops the server. If startup reports `Wrong ATOF package`, no server has started. The source check expects the API package at `src/atof/api/__init__.py`; update an older launcher that still checks for `src/atof/api.py`, then rerun the command. Starting the server preserves your saved optimization ON/OFF setting.

The dashboard's recent request analytics summarize at most 200 stored records and refresh by polling every five seconds. An optional separately authorized live MCP activity stream also triggers dashboard refresh; see [the universal Phase 1–10 audit](docs/UNIVERSAL_PHASE_1_10_AUDIT.md). Counts include test requests; missing IDE attribution is shown as unknown. Candidate estimates are not proof of delivery, model consumption, or provider savings. See the [Phase 9 progress report](docs/UNIVERSAL_PHASE_9_NOTIFICATIONS.md) for what remains unimplemented.

See [new user guide](README_ATOF_CONFIGURATION.md) for cloning, use and troubleshooting. The dashboard includes all catalog features, applied-only reports, request history, local OFF/ON comparison, diagnostics and benchmark import.

## Phase 7 — IDE source integrations

- VS Code source extension under ide/vscode: open as extension project, press F5 (Extension Development Host). Select text and use **ATOF: Optimize Selection**, choose evidence type, and explicitly approve sending to local ATOF.
- IntelliJ IDEA source plugin under ide/intellij uses Maven, not Gradle. For 252.* use JDK 21 and `mvn -f ide/intellij/pom.xml -Didea.home=<SDK> test package`; for 263.* use JDK 25 and add `-Pidea263`. Prefer matching prebuilt packages. See [Universal Phase 5](docs/UNIVERSAL_PHASE_5_INTELLIJ.md).
- Neither extension intercepts internal LLM requests or automatically changes editor files. It returns an explicit optimization candidate.

## Phase 8 — Provider-measured ON/OFF benchmarking

**Free offline test:**

~~~powershell
& .\.venv\Scripts\python.exe -m atof.benchmark_cli --provider synthetic --require-term "Synthetic reply"
~~~

Expected: two synthetic arms; reported context reduction, but provider_usage_measured=false and provider_savings_verified=false.

**Optional real OpenAI (two potentially billed calls):**

~~~powershell
$env:OPENAI_API_KEY = "<secure key outside Git>"
& .\.venv\Scripts\python.exe -m atof.benchmark_cli --provider openai --model YOUR_SUPPORTED_MODEL --accept-paid-calls --require-term RuntimeError
~~~

**Optional real Gemini:**

~~~powershell
$env:GEMINI_API_KEY = "<secure key outside Git>"
& .\.venv\Scripts\python.exe -m atof.benchmark_cli --provider gemini --model YOUR_SUPPORTED_MODEL --accept-paid-calls --require-term RuntimeError
~~~

Never commit credentials. Test with synthetic/non-sensitive data. Model provider receipts are not equivalent to causal savings proven through repeated matched AB/BA studies. Paste benchmark JSON into the dashboard's provider comparison pane.

## Limitations

- The development API is unauthenticated: bind only to 127.0.0.1.
- VS Code and IntelliJ **do not** transparently intercept Copilot, Claude, Codex, or JetBrains AI requests. Explicit MCP tools remain separate.
- No actual provider calls were made during offline tests.
- The third-party Token Optimizer implementation has **not** been integrated; its license and compatibility must be resolved first.
- The original/optimized sizes are local estimates except for live provider API responses where usage receipts are returned.

## Generic platform upgrade

The planner now discovers plugin metadata from the engine registry. Generic context and tool output support reversible repeated-line encoding. The existing task prompt is not rewritten. Seven modules are executable; the other feature IDs remain a roadmap, not active optimizers. New plugins require a fidelity validator and authorized evidence.

Run `python -m atof.verify_platform` or use **Run feature verification** in the dashboard. Each synthetic fixture runs OFF and ON, with no model calls. Enable analytics before launch to see both arms in history. See [Generic platform onboarding and verification](docs/GENERIC_PLATFORM.md).

## New user setup

Start with the [ATOF Configuration and User Guide](README_ATOF_CONFIGURATION.md) for installation, agent setup, daily usage and end-to-end validation.

## Cross-platform roadmap — Phase 1

See [integration foundation and acceptance gates](docs/PHASE1_INTEGRATION_FOUNDATION.md). Start with `py -3.11 scripts/start_atof.py --verify`. The unified dashboard includes an offline controlled pre-model delivery verification. Live IDE integration remains subject to runtime validation.

## Cross-platform roadmap — Phase 2

[Report-first dashboard and feature-state contract](docs/PHASE2_REPORT_FIRST_UX.md). One dashboard, tests under Advanced, separate provenance for historical and agent-tool records. Native live delivery remains unverified.

## Revised roadmap — Phase 3

[Dynamic feature detection](docs/PHASE3_DYNAMIC_DETECTION.md): registered plugin applicability and relevance, read-only detection API, unforced OFF/ON fixture checks. No new dashboard or manual form. All 48 remain in scope.

## Revised roadmap — Phase 4

[Universal local service and Control Center](docs/PHASE4_UNIVERSAL_LOCAL_SERVICE.md). Persistent shared ON/OFF, IDE/agent preferences and one report-only dashboard. Native integration verification remains pending.

## Revised roadmap — Phase 5

[Universal agent adapters](docs/PHASE5_AGENT_ADAPTERS.md). Shared MCP adapters and explicit owned-input preparation for OpenAI/Gemini/custom applications. No native interception or provider savings claim.

## Revised roadmap — Phase 6

[VS Code integration](docs/PHASE6_VSCODE_INTEGRATION.md): status bar, global policy toggle, optional owned model request and opt-in MCP definition. Native agent interception remains unverified.

## Revised roadmap — Phase 7

[JetBrains integration](docs/PHASE7_JETBRAINS_INTEGRATION.md): shared controls, one dashboard, opt-in plugin-owned API request. Native AI assistant interception remains unverified.

## Revised roadmap — Phase 8

[Eclipse integration](docs/PHASE8_ECLIPSE_INTEGRATION.md): native control view, shared policy and optional owned API preparation, Tycho p2 build. Native assistant interception remains unverified.

## Revised roadmap — Phase 9

[Browser integration](docs/PHASE9_BROWSER_INTEGRATION.md): permission-free Chrome/Edge shortcut, optional explicitly authorized browser-owned API client, one dashboard. Native web chat interception is not implemented.

## Revised roadmap — Phase 10 (partial)

[Structured optimizers and all-48 readiness](docs/PHASE10_FEATURE_IMPLEMENTATION.md). Seven text engines, twelve structured candidate features, seven bounded controls, 22 runtime-required capabilities. Phase 10 acceptance remains open.

## Prebuilt packages (recommended for installation)

Use [the prebuilt package guide](docs/INSTALL_PREBUILT_PACKAGES.md) and the repository's ATOF installable packages workflow. Download the artifact only after its job succeeds. Local Gradle, Maven and VSCE are not necessary for installing the corresponding prebuilt plugin. The local engine still needs Python. The existing developer build commands are optional for contributors.


## Console-first SharePoint distribution

Download the **ATOF-SharePoint** artifact from a successful installable-packages workflow. It contains one folder with the offline Core Windows runtime, VS Code VSIX, IntelliJ 252/263 ZIPs, checksums and console-first instructions. The existing full Team Edition artifact remains available. See [SharePoint quick start](docs/SHAREPOINT_QUICK_START.md). Distribution approval and live AI usage validation are separate from CI success.
